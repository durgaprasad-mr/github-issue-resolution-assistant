import json, os, re
from pathlib import Path
from functools import lru_cache
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).parent
MODES = ["Reranked hybrid", "Hybrid", "Dense", "BM25", "TF-IDF"]
SEARCH_CONCEPTS = (
    (r"\b(?:uploads?|uploading|request body|payload|file size)\b", "upload"),
    (r"\b(?:too (?:big|large)|size (?:cap|limit)|maximum (?:upload|allowed|file)|max_content_length|413)\b", "size limit"),
    (r"\b(?:hangs?|stalls?|times? out|timed out|timeouts?)\b", "timeout"),
    (r"\b(?:disconnect(?:s|ed|ion)?|connection (?:closed|dropped)|client went away)\b", "disconnect"),
)


def load():
    path = ROOT / "corpus.json"
    return json.loads(
        (path if path.exists() else ROOT / "sample.json").read_text(encoding="utf8")
    )


def tokens(text):
    return [
        w
        for w in re.findall(r"[a-z0-9_]+", text.lower())
        if len(w) > 1 and w not in ENGLISH_STOP_WORDS
    ]


def search_text(text):
    concepts = [
        terms for pattern, terms in SEARCH_CONCEPTS
        if re.search(pattern, text, re.IGNORECASE)
    ]
    return " ".join([text, *concepts])


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")


def evidence(row, cutoff):
    for c in reversed(row["comments"]):
        if c["date"] >= cutoff:
            continue
        for sentence in c["text"].splitlines():
            if (
                not 16 <= len(sentence) <= 420
                or sentence.startswith(">")
                or "?" in sentence
            ):
                continue
            if re.search(
                r"(?i)\b(not fixed|never fixed|isn.t fixed|still fails|did not|doesn.t work|maybe|might|could|not resolved|unfixed)\b",
                sentence,
            ):
                continue
            if re.search(
                r"(?i)\b(fixed (in|by|on)|resolved (in|by)|workaround|need to configure|the fix is|it works fine|upgrading to .+ worked|solved (by|this))\b",
                sentence,
            ):
                assert sentence in c["text"]
                return dict(quote=sentence, comment=int(c["id"]))


class Index:
    def __init__(self, items):
        self.items = items
        raw_texts = [
            " ".join([item["title"], item["body"], *item.get("labels", [])])
            for item in items
        ]
        texts = [search_text(text) for text in raw_texts]
        self.words = [tokens(t) for t in texts]
        self.bm = BM25Okapi(self.words)
        self.tf = TfidfVectorizer(
            sublinear_tf=True, ngram_range=(1, 2), stop_words="english"
        )
        self.X = self.tf.fit_transform(texts)
        self.neural = os.getenv("MINILM") == "1"
        if self.neural:
            self.name = "MiniLM"
            self.D = encoder().encode(raw_texts, normalize_embeddings=True)
        else:
            self.name = "Local LSA"
            self.svd = TruncatedSVD(
                n_components=max(1, min(100, len(items) - 1, self.X.shape[1] - 1)),
                random_state=42,
            )
            self.D = normalize(self.svd.fit_transform(self.X))

    def search(self, q, mode=MODES[0], cutoff="9999"):
        expanded = search_text(q)
        words = set(tokens(expanded))
        vector = self.tf.transform([expanded])
        tf = (self.X @ vector.T).toarray().ravel()
        dense = (
            self.D
            @ (
                encoder().encode([q], normalize_embeddings=True)
                if self.neural
                else normalize(self.svd.transform(vector))
            )[0]
        )
        bm = self.bm.get_scores(sorted(words)).clip(0)
        bm /= max(bm.max(), 1e-8)
        scores = {
            "TF-IDF": tf,
            "BM25": bm,
            "Dense": dense,
            "Hybrid": 0.52 * bm + 0.48 * dense,
        }
        weight = scores.get(mode, scores["Hybrid"]).copy()
        candidates = np.argsort(-weight)[:20]
        if mode == MODES[0]:
            for i in candidates:
                title = set(tokens(self.items[i]["title"]))
                weight[i] = (
                    0.55 * weight[i]
                    + 0.25 * tf[i]
                    + 0.2 * len(title & words) / max(1, len(words))
                )
        matches = []
        for i in sorted(candidates, key=lambda i: -weight[i]):
            if weight[i] < 0.025:
                continue
            row = self.items[i]
            url = f"https://github.com/{row['repo']}/issues/{int(row['number'])}"
            overlap = sorted(words.intersection(self.words[i]))
            proof = evidence(row, cutoff)
            if proof:
                proof["url"] = url + "#issuecomment-" + str(proof["comment"])
            matches.append(
                dict(
                    id=f"{row['repo']}#{row['number']}",
                    title=row["title"],
                    url=url,
                    score=round(float(weight[i]), 3),
                    words=overlap,
                    proof=proof,
                    closed=row["closed"][:10],
                    excerpt=row["body"][:320],
                )
            )
            if len(matches) == 5:
                break
        best = matches[0] if matches else None
        supported = bool(
            best
            and best["proof"]
            and len(best["words"]) >= 2
            and len(best["words"]) >= 0.25 * len(words)
            and best["score"] >= 0.28
            and (len(matches) == 1 or best["score"] - matches[1]["score"] >= 0.04)
        )
        return dict(matches=matches, supported=supported)
