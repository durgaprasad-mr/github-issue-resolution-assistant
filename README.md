# IssueLens — GitHub Issue Resolution Assistant

Paste a bug description or error message. IssueLens searches closed GitHub issues for the same problem and shows the exact comment that solved it, linked to the original discussion. When the evidence is weak, it says so instead of inventing a fix.

[![CI](https://github.com/durgaprasad-mr/github-issue-resolution-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/durgaprasad-mr/github-issue-resolution-assistant/actions/workflows/ci.yml)
![Python 3.11–3.13](https://img.shields.io/badge/python-3.11--3.13-0078D4?style=flat)
![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat)

## See it work

![IssueLens real-time live search against psf/requests, showing a suggested next step with a quoted comment](live-search.png)

*Real-time live search: querying `psf/requests` on GitHub, with a cited comment and a confidence score.*

Two searches against the bundled Flask demo corpus:

| You paste | What comes back |
| --- | --- |
| **Large file rejected** | A matching Flask discussion and a citation to the original comment about configuring Waitress |
| **Invalid JSON** | Related discussions, but no recommendation — the evidence for a fix is too thin |

That second row is the point. Every recommendation quotes an exact excerpt and links to the GitHub comment it came from, and a recommendation is only made when there is a strong match, a clear margin over the runner-up, and an eligible excerpt. Otherwise IssueLens abstains. Negated or speculative comments ("still fails", "maybe") are never quoted as a fix.

## Results

Curated cases — 23 queries over the 8 bundled Flask issues, including identifier-split queries, comment-only terms, and 4 unrelated queries that must abstain — measured locally with `evaluate.py`:

| method | R@1 | R@5 | MRR@5 | answer/abstain accuracy | citation hits/answers | median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reranked hybrid | 1.000 | 1.000 | 1.000 | 1.000 | 11/11 | ~1.4 ms |
| Hybrid / Dense / BM25 / TF-IDF | 1.000 | 1.000 | 1.000 | 1.000 | 11/11 | ~1.2 ms |

Scale benchmark (`benchmark.py`, 300 synthetic look-alike issues across 20 topics, 60 paraphrased queries): every method reaches R@1 1.000 with median query latency under 2 ms and index build around 0.5 s. Before identifier splitting and field-weighted comment indexing, the same benchmark scored R@1 0.917 — the misses were exactly the identifier-split queries. Full output is in [demo_results.txt](demo_results.txt).

These are a small curated snapshot plus a synthetic benchmark. They show the ranking behaves on those cases, not accuracy on arbitrary repositories — bring your own labelled queries for that (see [Evaluate](#evaluate)).

## Why I built this

IssueLens is my final-year individual project (synopsis due 7 January 2027): a GitHub issue
resolution assistant using retrieval-augmented generation.

The hardest part was not finding similar issues, it was knowing when *not* to answer. A
confident wrong fix is worse than no fix, so a recommendation needs a strong match, a clear
margin over the runner-up, and a comment that actually reads like a resolution — otherwise
IssueLens abstains. The tradeoff: it will sometimes stay silent on a fix a human would have
spotted, because the comment was phrased unusually.

One result I can point to: on the 300-issue scale benchmark, R@1 went from 0.917 to 1.000
after I added identifier splitting and field-weighted comment indexing — the misses were
exactly the queries like "max content length" that needed to match `MAX_CONTENT_LENGTH`.
The 85%/95% figures in my synopsis are research targets, not measured results; the measured
numbers are in the Results section above.

## Quick start

Needs **Python 3.12** (3.11–3.13 supported). The built-in demo runs fully local: no GitHub credentials, no API keys.

```bash
git clone https://github.com/durgaprasad-mr/github-issue-resolution-assistant.git
cd github-issue-resolution-assistant
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

On Windows (PowerShell), swap the last three lines for:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Once the terminal says **Running on http://127.0.0.1:5051**, open [the local app](http://127.0.0.1:5051/) in a browser on that same computer. Keep the terminal open while you search; press **Ctrl+C** to stop. If the connection is refused, read the first error in the terminal; if port 5051 is taken, another IssueLens instance is probably already running.

Docker instead:

```bash
docker build -t issuelens .
docker run -p 5051:5051 issuelens
```

## Searching a repository

**Live, any public repo.** In the web UI, fill in **Live repo** with an `owner/repository` (for example `pallets/flask`) and search as usual. IssueLens queries GitHub's Search API at query time, fetches the most relevant closed issues plus their comments, ranks them with the same engine, and caches results for 60 seconds. Set `GITHUB_TOKEN` in the environment for a much higher API rate limit:

```bash
export GITHUB_TOKEN=<your-token>
.venv/bin/python app.py
```

**Or collect a local corpus.** This downloads up to 15 closed issues from Flask into `corpus.json`; the running server reloads it automatically, no restart needed:

```bash
.venv/bin/python collect.py pallets/flask --limit 15
```

You can pass several repositories at once, choose `--state closed|open|all`, and limit to recently updated issues with `--since 2026-01-01T00:00:00Z`. Re-running is incremental — unchanged issues reuse their cached comments — and pull requests are skipped. Delete `corpus.json` to return to the eight curated Flask issues in `sample.json`.

## How the ranking works

![How IssueLens works: normalize, expand, retrieve, rerank, evidence](how-it-works.gif)

Five retrieval methods are available in the UI, so you can run the same query through each and compare: TF-IDF, BM25, dense LSA, hybrid search (reciprocal-rank fusion of BM25, TF-IDF and dense scores), and hybrid reranking with title, label and error-code boosts.

Indexing is field-weighted (title > labels > body > resolution comments), and identifiers are split so a natural-language query like "max content length" matches `MAX_CONTENT_LENGTH` and "stream with context" matches `stream_with_context`. Queries are normalized first — stack-trace paths, line numbers and addresses are stripped, while exception names, error codes (401/403/413/429…) and dotted identifiers are boosted — and expanded for common failure modes: upload limits, timeouts, disconnects, auth/permission errors, OOM, CORS, rate limits, import errors, SSL and database locks. A relevance gate drops candidates with no real term overlap, so an unrelated query returns few or no matches instead of a confident-looking ranking of irrelevant issues.

Evidence quotes are scored by resolution-pattern strength plus query-term overlap. The confidence value is a heuristic score, not a calibrated probability — check the cited comment and version details before applying a suggestion.

Dense mode uses local LSA by default. To try MiniLM, install `sentence-transformers` into the same virtual environment and set `MINILM=1` before starting the server; the optional model downloads on first use.

## Evaluate

```bash
.venv/bin/python evaluate.py    # curated paraphrase + abstention cases
.venv/bin/python benchmark.py   # 300-issue synthetic scale benchmark
```

For independent evaluation, run `evaluate.py corpus.json queries.json` with a JSON array of cases (`q`, `target` issue number or `null` for "should abstain", `date` cutoff, `answer`). Issues and comments at or after the cutoff are excluded from the index, so a later resolution comment cannot leak into the ranking.

Tests (27):

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests -q
```

## Resolution Trust Report

Finding the closest discussion is only half the job; the other half is
knowing whether its fix can be trusted. Every match now carries a trust
report (`insights.py`, deterministic pattern matching, no model):

- **Verdict** — `corroborated` (several independent comments describe a
  resolution, none oppose), `single-source`, `contested`, or
  `no-evidence`. A contested fix — someone reported the problem
  persisting *after* the quoted comment — is never presented as a
  supported recommendation.
- **Fix versions** — releases the fix is tied to, extracted verbatim
  ("fixed in 3.1.0", "upgrade to 2.4.1").
- **Staleness** — discussion age banded recent / aging / stale, so an
  old fix is labelled instead of silently trusted.
- **Duplicate clusters** — near-identical reports are grouped, so five
  copies of one issue do not look like five confirmations.
- **Query intent + score breakdown** — exception names, HTTP codes and
  versions detected in your paste, and the per-signal scores behind
  each ranking, are shown instead of one opaque number.

## Known limits

- Live search ranks only the issues GitHub's Search API returns first (20 by default), so a relevant issue outside that candidate set cannot be found. A collected local corpus avoids that limit.
- Evidence extraction is pattern-based: a fix phrased unusually will be missed (the issue still ranks, but IssueLens abstains from recommending it), and a quoted comment can be wrong for your version — always open the linked discussion.
- Dense mode is local LSA by default, which is weaker than a neural embedder on true paraphrases with no shared vocabulary. MiniLM is available optionally (above).

## Contributing

Code, evaluation cases, documentation, and bug reports all help. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, how to run the tests and evaluation, and what a good pull request looks like. Good places to start: a new retrieval method or better reranking boosts in `engine.py`, evaluation cases in `evaluate.py` format, live-search pagination, or a bug report with the query and repository that reproduce it.

## License

MIT — see [LICENSE](LICENSE).
