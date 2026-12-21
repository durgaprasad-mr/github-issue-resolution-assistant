"""Deterministic scale benchmark for IssueLens ranking.

Builds a synthetic corpus of look-alike issues (shared vocabulary across
topics, so keyword stuffing alone does not win) and paraphrased queries,
including identifier-split queries ("max content length" for
MAX_CONTENT_LENGTH) and queries whose key terms only appear in a resolution
comment. This measures ranking behaviour at a few hundred issues; it is not
a substitute for labelled real-world queries.

Run: .venv/bin/python benchmark.py
"""

import random
import statistics
import time

from engine import Index, MODES

TOPICS = [
    ("upload size limit", "MAX_CONTENT_LENGTH", "413 payload too large file refused"),
    ("database connection timeout", "pool_timeout", "connection pool exhausted wait"),
    ("auth token expired", "refresh_token", "401 unauthorized session invalid"),
    ("cors origin blocked", "Access-Control-Allow-Origin", "browser preflight header"),
    ("memory leak worker", "gc_collect", "rss grows oom killed process"),
    ("cache invalidation stale", "cache_ttl", "stale entries served after update"),
    ("websocket disconnect reconnect", "ping_interval", "socket closed heartbeat"),
    ("json serialization nan", "allow_nan", "invalid json infinity emitted"),
    ("rate limit throttle", "429 too many requests", "quota exceeded retry after"),
    ("ssl certificate verify", "CERTIFICATE_VERIFY_FAILED", "tls handshake trust store"),
    ("import module missing", "ModuleNotFoundError", "dependency not installed venv"),
    ("deadlock database locked", "lock_wait_timeout", "transaction blocked row lock"),
    ("template rendering context", "update_template_context", "subclass shim missing method"),
    ("ipv6 address parsing", "partition colon", "address split incorrectly bracket"),
    ("host validation header", "trusted_hosts", "bad environ host rejected"),
    ("deprecation warning helpers", "parse_cache_control_header", "removed in next version"),
    ("streaming response generator", "stream_with_context", "client disconnect teardown"),
    ("pytest fixture monkeypatch", "notset removed", "fixture attribute gone upgrade"),
    ("session cookie secure", "SESSION_COOKIE_SECURE", "cookie not sent https"),
    ("migration schema column", "alembic upgrade", "column missing after deploy"),
]
FILLER = (
    "application server request response handler config settings version "
    "upgrade error report issue discussion workaround behaviour expected actual"
).split()


def build_corpus(per_topic=15, seed=42):
    rng = random.Random(seed)
    items, queries = [], []
    number = 1000
    for topic, identifier, keywords in TOPICS:
        for variant in range(per_topic):
            number += 1
            filler = " ".join(rng.choices(FILLER, k=18))
            items.append(
                dict(
                    repo="example/project",
                    number=number,
                    title=f"{topic} problem report {variant}",
                    body=f"{keywords}. {filler}. identifier {identifier} mentioned.",
                    closed="2026-01-01T00:00:00Z",
                    updated="2026-01-01T00:00:00Z",
                    state="closed",
                    labels=["bug"],
                    comments=[
                        dict(
                            id=number * 10,
                            text=f"The fix is to configure {identifier} for {topic}.",
                            date="2026-01-01T01:00:00Z",
                        )
                    ],
                )
            )
        target = number - per_topic + 1
        words = identifier.replace("_", " ").replace("-", " ").lower()
        queries.append((f"{topic} keeps happening, what setting controls it?", target))
        queries.append((f"{words} not working as expected", target))
        queries.append((f"how do I configure the fix for {topic}?", target))
    return items, queries


def main():
    items, queries = build_corpus()
    start = time.perf_counter()
    index = Index(items)
    build_ms = (time.perf_counter() - start) * 1000
    print(f"corpus={len(items)} issues queries={len(queries)} index_build={build_ms:.0f}ms")
    print("method | R@1 | R@5 | MRR@5 | median_ms | p95_ms")
    for mode in MODES:
        r1 = r5 = mrr = 0.0
        times = []
        for query, target in queries:
            t = time.perf_counter()
            out = index.search(query, mode)
            times.append((time.perf_counter() - t) * 1000)
            ids = [int(m["id"].split("#")[-1]) for m in out["matches"]]
            # Any issue from the same topic block counts as relevant.
            block = range(target, target + 15)
            rank = next((i + 1 for i, n in enumerate(ids) if n in block), 0)
            r1 += rank == 1
            r5 += rank > 0
            mrr += 1 / rank if rank else 0
        times.sort()
        print(
            f"{mode} | {r1/len(queries):.3f} | {r5/len(queries):.3f} | "
            f"{mrr/len(queries):.3f} | {statistics.median(times):.2f} | "
            f"{times[int(0.95 * len(times)) - 1]:.2f}"
        )


if __name__ == "__main__":
    main()
