"""Evaluate IssueLens ranking and answer/abstain behaviour.

Default run: curated paraphrase queries over the eight bundled Flask issues
in sample.json, including identifier-split queries ("max content length"),
comment-only terms, and unrelated queries that must abstain. This is a
small curated snapshot, not a production accuracy claim; use
benchmark.py for scale behaviour and pass your own corpus/queries for
independent evaluation:

    evaluate.py corpus.json queries.json

Each query case has q, target (relevant issue number, or null for
"should abstain"), date (ISO cutoff; issues/comments at or after it are
excluded so the answer cannot leak), and answer (whether a supported
resolution is expected).
"""

import json
import math
import statistics
import sys
import time

from engine import MODES, ROOT, Index

CASES = [
    ("Where to configure request limit in Waitress MAX_CONTENT_LENGTH?", 6165, True),
    ("My file is refused because it is too big. Where can I raise the maximum allowed upload?", 6165, True),
    ("max content length setting ignored for uploads", 6165, True),
    ("413 payload too large when posting a big file", 6165, True),
    ("streaming response context client disconnect generator", 6123, True),
    ("stream with context abandoned generator app context teardown", 6123, True),
    ("body close worker thread after client disconnects", 6123, True),
    ("jsonify emits invalid JSON NaN", 6114, False),
    ("allow nan infinity json serialization invalid numbers", 6114, False),
    ("pytest monkeypatch notset removed", 6071, False),
    ("monkeypatch fixture attribute removed in pytest upgrade", 6071, False),
    ("test_bad_environ_raises_bad_request host validation fails", 6092, True),
    ("host validation bad environ werkzeug trusted hosts", 6092, True),
    ("Werkzeug header parsing helpers DeprecationWarning", 6120, True),
    ("parse cache control header deprecated helper removed", 6120, True),
    ("IPv6 parsing colon", 6093, False),
    ("ipv6 address partition colon bracket parsing wrong", 6093, False),
    ("update template context missing subclass shim", 6172, False),
    ("update_template_context subclass method missing", 6172, False),
    # Unrelated queries: the correct behaviour is to abstain.
    ("quantum chromodynamics lattice gauge simulation", None, False),
    ("best sourdough starter feeding schedule", None, False),
    ("kubernetes ingress tls termination setup", None, False),
    ("css grid centering div vertically", None, False),
]


def main():
    corpus = json.loads((ROOT / "sample.json").read_text())
    queries = [
        dict(q=q, target=n, answer=a, date="2027-01-01") for q, n, a in CASES
    ]
    if len(sys.argv) > 2:
        corpus = json.load(open(sys.argv[1], encoding="utf8"))
        queries = json.load(open(sys.argv[2], encoding="utf8"))
    print(f"corpus={len(corpus)} issues queries={len(queries)}")
    print(
        "method | R@1 | R@5 | MRR@5 | nDCG@5 | answer/abstain accuracy | "
        "citation hits/answers | median_ms"
    )
    totals = {m: [0.0] * 7 for m in MODES}
    times = {m: [] for m in MODES}
    targeted = [c for c in queries if c.get("target") is not None]
    for case in queries:
        cutoff = case["date"]
        idx = Index(
            [
                r for r in corpus
                if r["closed"] < cutoff and r.get("updated", r["closed"]) < cutoff
            ],
            cutoff=cutoff,
        )
        for mode in MODES:
            start = time.perf_counter()
            out = idx.search(case["q"], mode, cutoff)
            times[mode].append((time.perf_counter() - start) * 1000)
            ids = [int(r["id"].split("#")[-1]) for r in out["matches"]]
            target = case.get("target")
            rank = ids.index(target) + 1 if target in ids else 0
            supported = out["supported"]
            values = [
                rank == 1,
                rank > 0,
                1 / rank if rank else 0,
                1 / math.log2(rank + 1) if rank else 0,
                supported == case["answer"],
                supported and rank == 1 and case["answer"],
                supported,
            ]
            totals[mode] = [x + y for x, y in zip(totals[mode], values)]
    for mode, s in totals.items():
        print(
            mode,
            *(round(x / max(len(targeted), 1), 3) for x in s[:4]),
            round(s[4] / len(queries), 3),
            f"{int(s[5])}/{int(s[6])}",
            round(statistics.median(times[mode]), 2),
            sep=" | ",
        )


if __name__ == "__main__":
    main()
