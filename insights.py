"""Resolution Trust Report: is a quoted fix actually trustworthy?

Ranking finds the closest discussion; this module answers the next
questions a careful reader would ask before applying its fix:

- Consensus: do several independent comments describe a resolution, or
  is the quote a lone voice?
- Contested: did anyone report the problem persisting *after* the quoted
  fix? A contested fix is downgraded, never presented as settled.
- Fix versions: which release does the fix land in / require, extracted
  verbatim from the discussion ("fixed in 3.1.0", "upgrade to >=2.4")?
- Staleness: how old is the discussion? Old fixes may not apply to a
  current version, so age is reported instead of hidden.
- Duplicate clusters: near-identical issues in the corpus are grouped,
  so five copies of one report do not look like five confirmations.

Everything here is deterministic pattern matching over text the caller
already fetched. No network, no model, no invented facts: every field
is either extracted verbatim or a count of what is present.
"""

import re
from datetime import date, datetime, timezone

_RESOLUTION = re.compile(
    r"(?i)\b(fixed (in|by|on)|resolved (in|by)|the fix is|solved (by|this)|"
    r"workaround is|need to configure|you (?:need|have) to|"
    r"use .{1,40} instead|that fixed|this fixed|works (?:fine|now|for me))\b"
)
_STILL_BROKEN = re.compile(
    r"(?i)\b(still (?:fails|failing|broken|happens|occurs|seeing|getting)|"
    r"not fixed|never fixed|isn'?t fixed|doesn'?t work|did not work|"
    r"regress(?:ion|ed)|broke again|same (?:error|issue|problem) (?:on|with|in))\b"
)
_VERSION = r"v?\d+\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.]+)?"
_FIX_VERSION_PATTERNS = (
    re.compile(rf"(?i)\b(?:fixed|resolved|landed|released|shipped) in ({_VERSION})\b"),
    re.compile(rf"(?i)\b(?:upgrade|upgrading|update|updating) to ({_VERSION})\b"),
    re.compile(rf"(?i)\b(?:fixed|works|working) (?:on|with|since) ({_VERSION})\b"),
    re.compile(rf"(?i)\b(?:requires?|needs?) (?:version )?({_VERSION})\+?\b"),
)
_EXCEPTION_RE = re.compile(
    r"\b[A-Z][A-Za-z0-9]*(?:Error|Exception|Warning|Timeout|Failure)\b"
)
_CODE_RE = re.compile(r"\b[1-5]\d\d\b")
_VERSION_MENTION_RE = re.compile(rf"\b({_VERSION})\b")


def _sentences(text):
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith((">", "```", "#")):
            continue
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", line):
            part = part.strip()
            if part:
                yield part


def extract_fix_versions(texts):
    """Release versions a fix is tied to, in first-seen order, verbatim."""
    seen, out = set(), []
    for text in texts:
        for sentence in _sentences(text):
            if _STILL_BROKEN.search(sentence):
                continue
            for pattern in _FIX_VERSION_PATTERNS:
                for match in pattern.finditer(sentence):
                    version = match.group(1).lstrip("vV")
                    if version not in seen:
                        seen.add(version)
                        out.append(version)
    return out


def _comment_dates(row, cutoff):
    return [
        c for c in row.get("comments", [])
        if str(c.get("date", "")) < cutoff
    ]


def consensus(row, cutoff="9999"):
    """Count independent resolution vs still-broken comments.

    One comment counts once per side even if it repeats a phrase, so a
    single long comment cannot manufacture consensus.
    """
    supporting = opposing = 0
    for comment in _comment_dates(row, cutoff):
        text = str(comment.get("text", ""))
        if _RESOLUTION.search(text) and not _STILL_BROKEN.search(text):
            supporting += 1
        elif _STILL_BROKEN.search(text):
            opposing += 1
    return dict(supporting=supporting, opposing=opposing)


def contested_after(row, proof_comment_id, cutoff="9999"):
    """True when a later comment says the problem persisted.

    Only comments after the quoted evidence count: complaints before the
    fix are the bug report itself, not evidence against the fix.
    """
    comments = _comment_dates(row, cutoff)
    proof_date = next(
        (str(c.get("date", "")) for c in comments
         if int(c.get("id", -1)) == int(proof_comment_id)),
        None,
    )
    if proof_date is None:
        return False
    return any(
        str(c.get("date", "")) > proof_date
        and _STILL_BROKEN.search(str(c.get("text", "")))
        for c in comments
    )


def staleness(closed, today=None):
    """Age of a discussion in days, with a plain-language band."""
    raw = str(closed or "")[:10]
    try:
        closed_date = date.fromisoformat(raw)
    except ValueError:
        return dict(age_days=None, band="unknown")
    today = today or datetime.now(timezone.utc).date()
    age = max(0, (today - closed_date).days)
    band = "recent" if age <= 365 else "aging" if age <= 730 else "stale"
    return dict(age_days=age, band=band)


def trust_report(row, proof, cutoff="9999", today=None):
    """Assemble the per-match trust fields shown next to a quote."""
    counts = consensus(row, cutoff)
    contested = bool(
        proof and contested_after(row, proof["comment"], cutoff)
    )
    texts = [str(c.get("text", "")) for c in _comment_dates(row, cutoff)]
    if proof:
        texts.insert(0, proof.get("quote", ""))
    age = staleness(row.get("closed") or row.get("updated"), today)
    if contested:
        verdict = "contested"
    elif counts["supporting"] >= 2 and counts["opposing"] == 0:
        verdict = "corroborated"
    elif proof:
        verdict = "single-source"
    else:
        verdict = "no-evidence"
    return dict(
        verdict=verdict,
        supporting_comments=counts["supporting"],
        opposing_comments=counts["opposing"],
        contested=contested,
        fix_versions=extract_fix_versions(texts),
        age_days=age["age_days"],
        staleness=age["band"],
    )


def query_intent(query):
    """Structured signals in the pasted bug report, extracted verbatim."""
    text = str(query or "")
    exceptions = list(dict.fromkeys(_EXCEPTION_RE.findall(text)))
    codes = list(dict.fromkeys(_CODE_RE.findall(text)))
    versions = list(dict.fromkeys(
        v.lstrip("vV") for v in _VERSION_MENTION_RE.findall(text)
    ))
    return dict(exceptions=exceptions, error_codes=codes, versions=versions)


def duplicate_clusters(word_sets, threshold=0.72):
    """Group near-duplicate documents by token-set Jaccard similarity.

    Returns a list, parallel to ``word_sets``, of cluster ids. Documents
    in the same cluster are near-copies of one report; callers use the
    cluster size so duplicates do not inflate apparent consensus.
    Union-find keeps this O(n^2) only in pairwise comparisons, which is
    fine for the corpus sizes IssueLens indexes locally.
    """
    if len(word_sets) > 2000:
        return list(range(len(word_sets)))  # pairwise cost not worth it
    parent = list(range(len(word_sets)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(word_sets)):
        if not word_sets[i]:
            continue
        for j in range(i + 1, len(word_sets)):
            if not word_sets[j]:
                continue
            union = len(word_sets[i] | word_sets[j])
            if union and len(word_sets[i] & word_sets[j]) / union >= threshold:
                parent[find(j)] = find(i)
    roots = {}
    clusters = []
    for i in range(len(word_sets)):
        root = find(i)
        clusters.append(roots.setdefault(root, len(roots)))
    return clusters
