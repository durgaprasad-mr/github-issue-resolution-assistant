from datetime import date

from engine import Index, evidence
from insights import (
    consensus,
    contested_after,
    duplicate_clusters,
    extract_fix_versions,
    query_intent,
    staleness,
    trust_report,
)


def _row(comments, closed="2026-01-01T00:00:00Z"):
    return {"repo": "o/r", "number": 1, "title": "Upload fails",
            "body": "large file upload rejected 413", "labels": ["bug"],
            "comments": comments, "closed": closed, "state": "closed"}


def test_fix_versions_extracted_verbatim():
    texts = ["This was fixed in 3.1.0 last week.",
             "Upgrade to v2.4.1 and it works.",
             "Still fails on 9.9.9 for me."]
    assert extract_fix_versions(texts) == ["3.1.0", "2.4.1"]


def test_consensus_counts_comments_once():
    row = _row([
        {"id": 1, "date": "2026-01-01", "text": "The fix is to configure the limit. That fixed it."},
        {"id": 2, "date": "2026-01-02", "text": "Works fine now after the change."},
        {"id": 3, "date": "2026-01-03", "text": "Still fails for me on large uploads."},
    ])
    assert consensus(row) == {"supporting": 2, "opposing": 1}


def test_contested_only_after_proof():
    row = _row([
        {"id": 1, "date": "2026-01-01", "text": "Still fails before any fix."},
        {"id": 2, "date": "2026-01-02", "text": "The fix is to configure the limit."},
        {"id": 3, "date": "2026-01-03", "text": "Still fails after that change."},
    ])
    assert contested_after(row, 2) is True
    assert contested_after(row, 3) is False


def test_trust_report_verdicts():
    proof = {"quote": "The fix is to configure the limit.", "comment": 2}
    corroborated = _row([
        {"id": 2, "date": "2026-01-02", "text": proof["quote"]},
        {"id": 3, "date": "2026-01-03", "text": "Works fine now, fixed in 3.1.0."},
    ])
    report = trust_report(corroborated, proof, today=date(2026, 2, 1))
    assert report["verdict"] == "corroborated"
    assert report["fix_versions"] == ["3.1.0"]
    contested = _row(corroborated["comments"] + [
        {"id": 4, "date": "2026-01-04", "text": "Still broken on my server."}])
    assert trust_report(contested, proof)["verdict"] == "contested"


def test_staleness_bands():
    assert staleness("2026-01-01", today=date(2026, 6, 1))["band"] == "recent"
    assert staleness("2020-01-01", today=date(2026, 6, 1))["band"] == "stale"
    assert staleness("")["age_days"] is None


def test_query_intent():
    intent = query_intent("HTTPException 413 on Flask 3.0.2 upload")
    assert intent["exceptions"] == ["HTTPException"]
    assert intent["error_codes"] == ["413"]
    assert intent["versions"] == ["3.0.2"]


def test_duplicate_clusters_group_copies():
    sets = [{"upload", "large", "file", "limit"},
            {"upload", "large", "file", "limit"},
            {"ssl", "certificate", "verify"}]
    clusters = duplicate_clusters(sets)
    assert clusters[0] == clusters[1] != clusters[2]


def test_evidence_found_inside_long_paragraph():
    long_line = ("We looked at this for a long time and tried many things "
                 "on several different servers in production. "
                 "The fix is to configure MAX_CONTENT_LENGTH for uploads. "
                 "After that everything worked for every user we tested.")
    row = {"comments": [{"id": 7, "date": "2026-01-01", "text": long_line}]}
    proof = evidence(row, "9999", {"upload"})
    assert proof["comment"] == 7
    assert proof["quote"] in long_line


def test_duplicate_corpus_rows_deduped():
    row = _row([{"id": 1, "date": "2026-01-01",
                 "text": "The fix is to configure the upload limit."}])
    idx = Index([row, dict(row), dict(row)])
    assert len(idx.items) == 1


def test_search_returns_trust_intent_and_breakdown():
    rows = [_row([{"id": 1, "date": "2026-01-01",
                   "text": "The fix is to configure the upload limit, fixed in 3.1.0."}]),
            {**_row([]), "number": 2, "title": "SSL certificate verify fails",
             "body": "tls handshake certificate error"}]
    out = Index(rows).search("large file upload rejected 413", "Reranked hybrid")
    top = out["matches"][0]
    assert top["trust"]["fix_versions"] == ["3.1.0"]
    assert top["score_breakdown"]["tfidf"] >= 0
    assert out["intent"]["error_codes"] == ["413"]


def test_contested_top_match_is_not_supported():
    rows = [_row([
        {"id": 1, "date": "2026-01-01",
         "text": "The fix is to configure the upload limit for large files."},
        {"id": 2, "date": "2026-01-05",
         "text": "Still fails for large file uploads after that."},
    ])]
    out = Index(rows).search("large file upload limit configure", "Reranked hybrid")
    assert out["matches"][0]["trust"]["contested"] is True
    assert out["supported"] is False
