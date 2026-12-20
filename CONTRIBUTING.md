# Contributing to IssueLens

Thanks for helping make IssueLens better. This guide explains how to set up
the project, run the checks, and submit a change that is easy to review.

## Setup

You need Python 3.11–3.13 (3.12 recommended).

```bash
git clone https://github.com/durgaprasad-mr/github-issue-resolution-assistant.git
cd github-issue-resolution-assistant
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python app.py
```

Open http://127.0.0.1:5051 in your browser. The built-in demo works
offline; set `GITHUB_TOKEN` in your environment if you want to use realtime
live search against GitHub without hitting the unauthenticated rate limit.

On Windows, replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

## How the code is organized

| File | What it does |
| --- | --- |
| `app.py` | Flask server: local search, realtime live search, health/info endpoints, automatic corpus reload |
| `engine.py` | Ranking engine: query normalization, concept expansion, BM25 / TF-IDF / dense retrieval, reciprocal-rank fusion, reranking, evidence extraction, confidence |
| `live.py` | Realtime search against GitHub's Search API, with a short-lived cache |
| `github_api.py` | Shared GitHub REST client: token auth, rate-limit aware retries, pagination |
| `collect.py` | Downloads issues from one or more repositories into `corpus.json` (incremental) |
| `evaluate.py` | Ranking and answer/abstain evaluation on the curated demo queries |
| `static/` | The web UI (HTML, CSS, vanilla JS) |
| `tests/` | Pytest suite for the engine and live search |

## Run the checks before submitting

```bash
.venv/bin/python -m pytest tests -q
.venv/bin/python evaluate.py
```

Both should pass. If your change affects ranking, include the before/after
`evaluate.py` output in your pull request description so the improvement
(or trade-off) is measurable.

## Making a change

1. Fork the repository and create a branch from `main`
   (for example `feat/better-reranking` or `fix/live-cache`).
2. Make one focused change. Small pull requests get reviewed faster.
3. Add or update tests for behavior you changed.
4. Run the checks above.
5. Open a pull request explaining **what** changed, **why**, and how you
   verified it. Screenshots help for UI changes.

## Reporting bugs

Please include:

- the query you searched and the repository (live mode) or corpus (local mode)
- the retrieval method selected
- what you expected and what IssueLens returned instead
- your Python version and operating system

Do not paste secrets, tokens, or private issue content into a bug report.

## Ideas that would help

- New retrieval methods or better reranking signals
- More evaluation cases, especially hard negatives where abstaining is correct
- Better evidence extraction (recognizing fix comments reliably)
- Live search improvements: more sources, smarter caching, pagination
- Documentation and examples

## License

By contributing, you agree that your contributions are licensed under the
MIT License that covers this project.
