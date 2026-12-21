# IssueLens — GitHub Issue Resolution Assistant

**Paste a bug description or error message. IssueLens finds the related closed GitHub issues — and shows the exact comment that solved it, with a link to the original discussion.**

![GitHub live search](https://img.shields.io/badge/GitHub-live%20search-black?style=flat)
![BM25 + TF-IDF ranking](https://img.shields.io/badge/BM25%20%2B%20TF--IDF-ranking-2f6f5e?style=flat)
![RAG evidence](https://img.shields.io/badge/RAG-evidence-444444?style=flat)
![Python 3.11-3.13](https://img.shields.io/badge/python-3.11--3.13-0078D4?style=flat)
![License MIT](https://img.shields.io/badge/license-MIT-green?style=flat)

## What is this project, in simple words?

When you hit a bug, someone has probably hit the same bug before and discussed it in a GitHub issue. The problem is finding that discussion among hundreds of closed issues.

IssueLens does that search for you:

1. You paste your error message, bug description, or stack trace.
2. IssueLens searches closed issues — either **live from GitHub right now** for any public repository, or from a local collection you downloaded earlier.
3. It ranks the closest matches and, when a discussion contains a clear fix or workaround, it **quotes the exact comment** and links to it so you can verify it yourself.
4. If the evidence is weak, it honestly says **"not enough evidence"** instead of inventing an answer.

No more scrolling through hundreds of closed issues hoping someone hit your bug before.

![IssueLens realtime live search against psf/requests, showing a suggested next step with a quoted comment](live-search.png)

*Realtime live search: querying `psf/requests` on GitHub right now, with a cited comment and a confidence score.*

## Why IssueLens

- **Evidence, not guesses** — every recommendation quotes an exact excerpt and links to the original GitHub comment.
- **Abstains when unsure** — if no discussion has enough evidence, it tells you instead of inventing a fix.
- **Five retrieval methods** — TF-IDF, BM25, dense LSA, hybrid search, and hybrid reranking; compare rankings side by side.
- **Realtime live search** — type any public `owner/repository` in the UI and IssueLens queries GitHub's Search API *now*, pulls the matching closed issues and their comments, and ranks them on the spot. No pre-collection needed.
- **Any public repository** — or collect closed issues from one or more repositories into a local corpus; the running server reloads it automatically when it changes.
- **Stack-trace aware** — paths, line numbers and addresses are stripped; exception names, error codes (401/403/413/429…) and dotted identifiers are boosted.
- **Runs fully local** — the built-in demo needs no GitHub API credentials and no API keys.

## Quick start

```bash
git clone https://github.com/durgaprasad-mr/github-issue-resolution-assistant.git
cd github-issue-resolution-assistant
```

## Run IssueLens

Install **Python 3.12** (3.11–3.13 are supported), then open a terminal in the folder containing `app.py` and `requirements.txt`.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Once the terminal says **Running on http://127.0.0.1:5051**, open [the local app](http://127.0.0.1:5051/) in a browser on that same computer. Keep the terminal open while you search. Press **Ctrl+C** to stop the server.

If the browser says the connection was refused, check whether the server started and read the first error in the terminal. If port 5051 is already in use, check whether another IssueLens instance is running. For a server running remotely, use that environment’s forwarded or hosted preview URL. The GitHub repository page contains the source files. Search runs in the Python server.

## Try a search

| Example | What you should see |
| --- | --- |
| **Large file rejected** | A matching Flask discussion and a citation to the original comment about configuring Waitress |
| **Invalid JSON** | Related discussions and a message that there is insufficient evidence for a fix |

Expand a result to see its matched terms and GitHub issue link. Change the retrieval method and run the query again to compare rankings.

## Realtime live search

In the web UI, fill in **Live repo** with any public `owner/repository` (for example `pallets/flask`) and search as usual. IssueLens queries GitHub in realtime, fetches the most relevant closed issues plus their comments, and ranks them with the same hybrid engine — including cited evidence and an honest abstention when the evidence is weak.

Set `GITHUB_TOKEN` in the environment for a much higher GitHub API rate limit:

```bash
export GITHUB_TOKEN=ghp_your_token_here
.venv/bin/python app.py
```

## Docker

```bash
docker build -t issuelens .
docker run -p 5051:5051 -e GITHUB_TOKEN=$GITHUB_TOKEN issuelens
```

## Search a different repository

This example downloads up to 15 closed issues from Flask. Use the command for your platform from the app folder.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe collect.py pallets/flask --limit 15
```

**macOS or Linux**

```bash
.venv/bin/python collect.py pallets/flask --limit 15
```

Replace `pallets/flask` with the public `owner/repository` you want to search. You can pass several repositories at once, choose `--state closed|open|all`, and limit to recently updated issues with `--since 2026-01-01T00:00:00Z`. Re-running is incremental: unchanged issues reuse their cached comments. The collector skips pull requests and writes `corpus.json`; the running server reloads it automatically, no restart needed. Remove `corpus.json` to return to the eight curated Flask issues in `sample.json`. The built-in demo works without GitHub API credentials; set `GITHUB_TOKEN` for higher rate limits.

## How it works

![How IssueLens works: normalize, expand, retrieve, rerank, evidence](how-it-works.gif)

In **live mode** the issues and comments are fetched from GitHub's Search API at query time (cached for 60 seconds). In **local mode** they come from `corpus.json` collected earlier, and the server reloads that file automatically whenever it changes — no restart needed.

IssueLens offers TF-IDF, BM25, dense LSA retrieval, hybrid search (reciprocal-rank fusion of BM25, TF-IDF and dense scores), and hybrid reranking with title, label and error-code boosts. Indexing is field-weighted (title > labels > body > resolution comments), and identifiers are split so a natural-language query like "max content length" matches `MAX_CONTENT_LENGTH` and "stream with context" matches `stream_with_context`. Queries are normalized (stack-trace noise stripped) and expanded for common failure modes: upload limits, timeouts, disconnects, auth/permission errors, OOM, CORS, rate limits, import errors, SSL and database locks. A relevance gate drops candidates with no real term overlap, so an unrelated query returns few or no matches instead of a confident-looking ranking of irrelevant issues. Evidence quotes are scored by resolution-pattern strength plus query-term overlap, and negated or speculative comments ("still fails", "maybe") are never quoted as a fix. A recommendation requires a strong match, a clear margin over the runner-up, and an eligible excerpt from the discussion. The confidence value is a heuristic score, not a calibrated probability. Check the cited comment and version details before applying a suggestion.

The dense mode uses local LSA by default. To try MiniLM, install `sentence-transformers` into the same virtual environment and set `MINILM=1` before starting the server. The optional model downloads on first use.

## Evaluate

```bash
.venv/bin/python evaluate.py    # curated paraphrase + abstention cases
.venv/bin/python benchmark.py   # 300-issue synthetic scale benchmark
```

Curated cases (23 queries over the 8 bundled Flask issues, including identifier-split queries, comment-only terms, and 4 unrelated queries that must abstain), measured locally:

| method | R@1 | R@5 | MRR@5 | answer/abstain accuracy | citation hits/answers | median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reranked hybrid | 1.000 | 1.000 | 1.000 | 1.000 | 11/11 | ~1.4 ms |
| Hybrid / Dense / BM25 / TF-IDF | 1.000 | 1.000 | 1.000 | 1.000 | 11/11 | ~1.2 ms |

Scale benchmark (300 synthetic look-alike issues across 20 topics, 60 paraphrased queries): every method reaches R@1 1.000 with median query latency under 2 ms and index build around 0.5 s. Before identifier splitting and field-weighted comment indexing, the same benchmark scored R@1 0.917 — the misses were exactly the identifier-split queries. Full output is in [demo_results.txt](demo_results.txt).

For independent evaluation, run `evaluate.py corpus.json queries.json` with a JSON array of cases (`q`, `target` issue number or `null` for "should abstain", `date` cutoff, `answer`). Issues and comments at or after the cutoff are excluded from the index, so a later resolution comment cannot leak into the ranking.

## Tests

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests -q   # 16 tests
```

## Limitations

- The bundled metrics are a small curated snapshot plus a synthetic benchmark. They prove ranking behaviour on those cases, not accuracy on arbitrary repositories; bring your own labelled queries for that.
- Live search ranks only the issues GitHub's Search API returns first (20 by default), so a relevant issue outside that candidate set cannot be found. A collected local corpus avoids that limit.
- Evidence extraction is pattern-based: a fix phrased unusually will be missed (the issue still ranks, but IssueLens abstains from recommending it), and a quoted comment can be wrong for your version — always open the linked discussion.
- Dense mode is local LSA by default, which is weaker than a neural embedder on true paraphrases with no shared vocabulary. MiniLM is available optionally (above).

## Contributing

Contributions are welcome — code, evaluation cases, documentation, and bug reports all help. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, how to run the tests and evaluation, and what a good pull request looks like.

Good places to start:

- Add a retrieval method or improve the reranking boosts in `engine.py`
- Add evaluation cases in `evaluate.py` format so ranking quality is measurable
- Improve live search (more sources, better caching, pagination)
- Fix a bug — please include the query and repository that reproduce it

If IssueLens saved you a long scroll through closed issues, a star helps other developers find it.

## License

MIT — see [LICENSE](LICENSE).
