import json, sys, math
from engine import Index, MODES, ROOT

if __name__ == "__main__":
    corpus = json.loads((ROOT / "sample.json").read_text())
    cases = [
        (
            "Where to configure request limit in Waitress MAX_CONTENT_LENGTH?",
            6165,
            True,
        ),
        (
            "My file is refused because it is too big. Where can I raise the maximum allowed upload?",
            6165,
            True,
        ),
        ("streaming response context client disconnect generator", 6123, True),
        ("jsonify emits invalid JSON NaN", 6114, False),
        ("pytest monkeypatch notset removed", 6071, False),
        ("test_bad_environ_raises_bad_request host validation fails", 6092, True),
        ("Werkzeug header parsing helpers DeprecationWarning", 6120, True),
        ("IPv6 parsing colon", 6093, False),
    ]
    queries = [dict(q=q, target=n, answer=a, date="2026-10-01") for q, n, a in cases]
    if len(sys.argv) > 1:
        corpus = json.load(open(sys.argv[1], encoding="utf8"))
        queries = json.load(open(sys.argv[2], encoding="utf8"))
    print(
        "method | R@1 | R@5 | MRR@5 | nDCG@5 | answer/abstain accuracy | expected issue citation hits / answers"
    )
    totals = {m: [0.0] * 7 for m in MODES}
    for case in queries:
        cutoff = case["date"]
        idx = Index(
            [
                r
                for r in corpus
                if r["closed"] < cutoff and r.get("updated", r["closed"]) < cutoff
            ]
        )
        target = case["target"]
        for m in MODES:
            out = idx.search(case["q"], m, cutoff)
            ids = [int(r["id"].split("#")[-1]) for r in out["matches"]]
            rank = ids.index(target) + 1 if target in ids else 0
            a = out["supported"]
            values = [
                rank == 1,
                rank > 0,
                1 / rank if rank else 0,
                1 / math.log2(rank + 1) if rank else 0,
                a == case["answer"],
                a and rank == 1 and case["answer"],
                a,
            ]
            totals[m] = [x + y for x, y in zip(totals[m], values)]
    for m, s in totals.items():
        print(
            m,
            *(round(x / len(queries), 3) for x in s[:5]),
            f"{int(s[5])}/{int(s[6])}",
            sep=" | ",
        )
