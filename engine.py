"""Hybrid retrieval over closed GitHub issues, with cited evidence.

Ranking combines BM25, TF-IDF cosine and dense LSA (or MiniLM when enabled)
through reciprocal-rank fusion, then reranks the top candidates with
field-weighted signals: title/label overlap, exact error-code match, and
identifier matches. Text is normalised first so stack-trace noise (paths,
line numbers, addresses) does not drown the signal, and identifiers are
split (MAX_CONTENT_LENGTH -> max content length, streamWithContext ->
stream with context) so natural-language queries match code names.

A result is only "supported" when the top match is strong, clearly ahead of
the runner-up, and a resolution comment can be quoted verbatim. Otherwise
the caller should present the matches as leads, not as an answer.
"""

import json
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.preprocessing import normalize

from insights import duplicate_clusters, query_intent, trust_report

ROOT = Path(__file__).parent
MODES = ["Reranked hybrid", "Hybrid", "Dense", "BM25", "TF-IDF"]
SEARCH_CONCEPTS = (
    (r"\b(?:uploads?|uploading|request body|payload|file size)\b", "upload"),
    (r"\b(?:too (?:big|large)|size (?:cap|limit)|maximum (?:upload|allowed|file)|max_content_length|413)\b", "size limit"),
    (r"\b(?:hangs?|stalls?|times? out|timed out|timeouts?)\b", "timeout"),
    (r"\b(?:disconnect(?:s|ed|ion)?|connection (?:closed|dropped)|client went away)\b", "disconnect"),
    (r"\b(?:out of memory|oom|memoryerror|killed)\b", "memory limit oom"),
    (r"\b(?:401|unauthorized|authentication failed|invalid token)\b", "auth unauthorized token"),
    (r"\b(?:403|forbidden|permission denied|access denied)\b", "permission forbidden access"),
    (r"\b(?:404|not found)\b", "not found missing"),
    (r"\b(?:500|internal server error|traceback|exception)\b", "server error exception traceback"),
    (r"\b(?:cors|cross[- ]origin)\b", "cors origin header"),
    (r"\b(?:connection refused|econnrefused|errno 111)\b", "connection refused port"),
    (r"\b(?:module ?not ?found|no module named|importerror)\b", "import module missing dependency"),
    (r"\b(?:deadlock|database is locked|lock wait)\b", "database lock deadlock"),
    (r"\b(?:ssl|tls|certificate verify)\b", "ssl tls certificate"),
    (r"\b(?:rate limit|too many requests|429)\b", "rate limit throttle quota"),
    (r"\b(?:deprecat\w*|removed in|will be removed)\b", "deprecated removed upgrade"),
)
_CODE_RE = re.compile(r"\b[1-5]\d\d\b")
_IDENT_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[_-][A-Za-z0-9]+)+|[a-z]+(?:[A-Z][a-z0-9]*)+")


def split_identifier(word):
    """MAX_CONTENT_LENGTH -> [max, content, length]; streamWithContext -> parts."""
    parts = re.split(r"[_-]+", word)
    out = []
    for part in parts:
        out.extend(re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", part))
    return [p.lower() for p in out if len(p) > 1]


def normalize_text(text):
    """Strip stack-trace noise so the signal (exception, code, symbols) ranks.

    File paths, line numbers, memory addresses and timestamps differ between
    two reports of the same bug; exception names, error codes and dotted
    identifiers are what actually match. Identifiers also contribute their
    split parts so "max content length" matches MAX_CONTENT_LENGTH.
    """
    text = re.sub(r"0x[0-9a-fA-F]+", " ", text)
    text = re.sub(r"(?:[A-Za-z]:)?(?:[\w.-]+/)+[\w.-]+", " ", text)
    text = re.sub(r"\bline \d+\b", " ", text, flags=re.I)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?\b", " ", text)
    extra = []
    for dotted in re.findall(r"\b[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)+\b", text):
        extra.extend(dotted.replace(".", " ").split())
        extra.extend(split_identifier(dotted.replace(".", "_")))
    for ident in _IDENT_RE.findall(text):
        extra.extend(split_identifier(ident))
    return " ".join([text, *extra]).strip()


def load():
    path = ROOT / "corpus.json"
    return json.loads(
        (path if path.exists() else ROOT / "sample.json").read_text(encoding="utf8")
    )


def _stem(word):
    """Very light suffix stripping; applied identically to docs and queries."""
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokens(text):
    words = []
    for word in re.findall(r"[a-z0-9_]+", text.lower()):
        if len(word) <= 1 or word in ENGLISH_STOP_WORDS:
            continue
        words.append(_stem(word))
        if "_" in word:
            words.extend(_stem(p) for p in word.split("_") if len(p) > 1)
    return words


def search_text(text):
    text = normalize_text(text)
    concepts = [
        terms for pattern, terms in SEARCH_CONCEPTS
        if re.search(pattern, text, re.IGNORECASE)
    ]
    return " ".join([text, *concepts])


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")


_NEGATION = re.compile(
    r"(?i)\b(not fixed|never fixed|isn'?t fixed|still fails|did not|doesn'?t work|"
    r"maybe|might|could|not resolved|unfixed|no workaround)\b"
)
# (pattern, strength) — explicit resolution statements beat vague ones.
_EVIDENCE_PATTERNS = (
    (re.compile(r"(?i)\b(fixed (in|by|on)|resolved (in|by)|the fix is|solved (by|this)|workaround is)\b"), 3),
    (re.compile(r"(?i)\b(need to configure|you (?:need|have) to|set .{1,40} to|use .{1,40} instead|downgrad\w+ to|upgrad\w+ to .{1,30} (?:fixed|worked|works))\b"), 2),
    (re.compile(r"(?i)\b(workaround|it works fine|works (?:fine|now|for me)|that fixed|this fixed)\b"), 1),
)


def evidence(row, cutoff, query_words=()):
    """Best verbatim resolution sentence from comments before the cutoff.

    Candidates are scored by pattern strength plus query-term overlap, so a
    comment about the user's actual error beats a later generic remark.
    Negated or speculative sentences are never quoted as a fix.
    """
    best, best_score = None, 0
    for c in row.get("comments", []):
        if c.get("date", "") >= cutoff:
            continue
        for line in c.get("text", "").splitlines():
            # A fix buried in a long paragraph is still evidence: split
            # lines into sentences instead of rejecting the whole line.
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", line.strip()):
                sentence = sentence.strip()
                if not 16 <= len(sentence) <= 420 or sentence.startswith((">", "```", "#")):
                    continue
                if "?" in sentence or _NEGATION.search(sentence):
                    continue
                strength = max(
                    (s for pattern, s in _EVIDENCE_PATTERNS if pattern.search(sentence)),
                    default=0,
                )
                if not strength:
                    continue
                overlap = len(set(tokens(sentence)) & set(query_words))
                score = strength * 10 + min(overlap, 5)
                if score > best_score:
                    assert sentence in c["text"]
                    best = dict(quote=sentence, comment=int(c["id"]))
                    best_score = score
    return best


def _clean(item):
    return dict(
        repo=str(item.get("repo", "unknown/unknown")),
        number=int(item.get("number", 0)),
        title=str(item.get("title") or ""),
        body=str(item.get("body") or ""),
        labels=[str(x) for x in item.get("labels", [])],
        comments=item.get("comments", []) or [],
        closed=item.get("closed") or "",
        updated=item.get("updated") or "",
        state=item.get("state", "closed"),
    )


class Index:
    """Field-weighted hybrid index. Title counts most, then labels, body,
    and resolution comments (only those before `cutoff`, so temporal
    evaluation cannot leak the answer from a later comment)."""

    def __init__(self, items, cutoff="9999"):
        if not isinstance(items, list):
            raise ValueError("corpus must be a list of issues")
        seen, cleaned = set(), []
        for item in items:
            row = _clean(item)
            key = (row["repo"], row["number"])
            if key in seen:
                continue  # duplicate corpus rows inflate consensus
            seen.add(key)
            cleaned.append(row)
        self.items = cleaned
        texts = []
        for item in self.items:
            comments = " ".join(
                str(c.get("text", ""))[:2000]
                for c in item["comments"]
                if c.get("date", "") < cutoff
            )
            weighted = " ".join(
                [item["title"]] * 3
                + item["labels"] * 2
                + [item["body"], comments[:6000]]
            )
            texts.append(search_text(weighted))
        self.words = [tokens(t) for t in texts]
        self.word_sets = [set(w) for w in self.words]
        self.clusters = duplicate_clusters(self.word_sets)
        self.cluster_sizes = Counter(self.clusters)
        self.title_sets = [set(tokens(i["title"])) for i in self.items]
        self.label_sets = [set(tokens(" ".join(i["labels"]))) for i in self.items]
        self.code_sets = [
            set(_CODE_RE.findall(i["title"] + " " + i["body"])) for i in self.items
        ]
        self.neural = os.getenv("MINILM") == "1" and bool(self.items)
        self.name = "MiniLM" if self.neural else "Local LSA"
        self.bm = self.tf = self.X = self.D = self.svd = None
        if not self.items or not any(self.words):
            return
        self.bm = BM25Okapi(self.words)
        self.tf = TfidfVectorizer(
            sublinear_tf=True, ngram_range=(1, 2), stop_words="english",
            token_pattern=r"[a-z0-9_]+",
        )
        try:
            self.X = self.tf.fit_transform(texts)
        except ValueError:  # empty vocabulary after stop-word removal
            self.tf = None
            return
        if self.neural:
            raw = [f"{i['title']}. {i['body']}" for i in self.items]
            self.D = encoder().encode(raw, normalize_embeddings=True)
        elif min(len(self.items), self.X.shape[1]) > 2:
            self.svd = TruncatedSVD(
                n_components=max(1, min(100, len(self.items) - 1, self.X.shape[1] - 1)),
                random_state=42,
            )
            self.D = normalize(self.svd.fit_transform(self.X))
        else:
            # Too small for SVD: dense score falls back to TF-IDF cosine.
            self.D = normalize(self.X).toarray()

    def search(self, q, mode=MODES[0], cutoff="9999", limit=5):
        if not isinstance(q, str) or not q.strip():
            raise ValueError("query must be a non-empty string")
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not self.items or self.tf is None:
            return dict(matches=[], supported=False, confidence=0.0, intent=query_intent(q))
        expanded = search_text(q)
        query_tokens = tokens(expanded)
        words = set(query_tokens)
        vector = self.tf.transform([expanded])
        tf = (self.X @ vector.T).toarray().ravel()
        if self.neural:
            dense_vec = encoder().encode([q], normalize_embeddings=True)[0]
        elif self.svd is not None:
            dense_vec = normalize(self.svd.transform(vector))[0]
        else:
            dense_vec = normalize(vector).toarray()[0]
        dense = np.asarray(self.D @ dense_vec).ravel()
        # Preserve query term frequency (capped) instead of a sorted set:
        # a term the user repeats is a term that matters.
        capped = [w for w, n in Counter(query_tokens).items() for _ in range(min(n, 3))]
        bm = self.bm.get_scores(capped).clip(0) if capped else np.zeros(len(self.items))
        bm = bm / max(bm.max(), 1e-8)

        def rrf(*rankings):
            k = max(5, min(60, len(self.items) // 10))
            fused = np.zeros(len(self.items))
            for scores_ in rankings:
                order = np.argsort(-scores_, kind="stable")
                ranks = np.empty(len(order))
                ranks[order] = np.arange(1, len(order) + 1)
                fused += 1.0 / (k + ranks)
            return fused / max(fused.max(), 1e-8)

        scores = {
            "TF-IDF": tf, "BM25": bm, "Dense": dense, "Hybrid": rrf(bm, dense, tf),
        }
        weight = scores.get(mode, scores["Hybrid"]).astype(float).copy()
        candidates = list(np.argsort(-weight, kind="stable")[:20])
        if mode == MODES[0]:
            codes = set(_CODE_RE.findall(q))
            for i in candidates:
                overlap_ratio = len(self.word_sets[i] & words) / max(1, len(words))
                code_bonus = 0.08 if codes & self.code_sets[i] else 0.0
                code_penalty = 0.06 if codes and self.code_sets[i] and not codes & self.code_sets[i] else 0.0
                weight[i] = (
                    0.45 * weight[i]
                    + 0.25 * float(tf[i])
                    + 0.15 * len(self.title_sets[i] & words) / max(1, len(words))
                    + 0.10 * overlap_ratio
                    + 0.05 * len(self.label_sets[i] & words) / max(1, len(words))
                    + code_bonus - code_penalty
                )
        matches = []
        for i in sorted(candidates, key=lambda i: (-weight[i], self.items[i]["number"])):
            overlap = sorted(words & self.word_sets[i])
            # Relevance gate: RRF normalises the best candidate to ~1 even
            # when nothing matches, so require real term overlap or a
            # genuinely high TF-IDF cosine before showing a result.
            if not overlap and tf[i] < 0.08:
                continue
            if weight[i] < 0.03:
                continue
            row = self.items[i]
            url = f"https://github.com/{row['repo']}/issues/{row['number']}"
            proof = evidence(row, cutoff, words)
            if proof:
                proof["url"] = url + "#issuecomment-" + str(proof["comment"])
            trust = trust_report(row, proof, cutoff)
            matches.append(
                dict(
                    id=f"{row['repo']}#{row['number']}",
                    title=row["title"],
                    url=url,
                    score=round(float(weight[i]), 3),
                    words=overlap,
                    proof=proof,
                    closed=(row["closed"] or row["updated"] or "")[:10],
                    state=row["state"],
                    excerpt=row["body"][:320],
                    trust=trust,
                    duplicate_cluster_size=self.cluster_sizes[self.clusters[i]],
                    score_breakdown=dict(
                        fused=round(float(scores["Hybrid"][i]), 3),
                        tfidf=round(float(tf[i]), 3),
                        bm25=round(float(bm[i]), 3),
                        dense=round(float(dense[i]), 3),
                        title_overlap=len(self.title_sets[i] & words),
                        label_overlap=len(self.label_sets[i] & words),
                    ),
                )
            )
            if len(matches) == limit:
                break
        best = matches[0] if matches else None
        supported = bool(
            best
            and best["proof"]
            and not best["trust"]["contested"]
            and len(best["words"]) >= 2
            and len(best["words"]) >= 0.25 * len(words)
            and best["score"] >= 0.28
            and (len(matches) == 1 or best["score"] - matches[1]["score"] >= 0.04 * max(best["score"], 1e-8))
        )
        confidence = 0.0
        if best:
            margin = best["score"] - (matches[1]["score"] if len(matches) > 1 else 0.0)
            overlap_ratio = len(best["words"]) / max(1, len(words))
            confidence = round(
                min(
                    1.0,
                    0.45 * min(best["score"], 1.0)
                    + 0.25 * overlap_ratio
                    + 0.2 * min(margin * 4, 1.0)
                    + (0.1 if best["proof"] else 0.0),
                ),
                3,
            )
            if not best["words"]:
                confidence = min(confidence, 0.2)
        return dict(matches=matches, supported=supported, confidence=confidence,
                    intent=query_intent(q))
