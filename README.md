# GitHub Issue Resolution Assistant

![Python 3.11–3.13](https://img.shields.io/badge/Python-3.11%E2%80%933.13-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Backend-20252B?style=flat-square&logo=flask&logoColor=white)
![GitHub REST API](https://img.shields.io/badge/GitHub-REST%20API-333D4B?style=flat-square&logo=github&logoColor=white)
![Hybrid retrieval](https://img.shields.io/badge/Search-Hybrid%20retrieval-6842C2?style=flat-square)
![Source comment citations](https://img.shields.io/badge/Evidence-Comment%20citations-007F73?style=flat-square)

**IssueLens** finds related closed GitHub issues from a bug description or error message. When a matching discussion contains enough evidence, it shows an exact excerpt and links to the original comment.

[Quick start](#run-issuelens) · [Try a search](#try-a-search) · [Load your own corpus](#search-a-different-repository) · [Evaluation](#evaluate)

<a href="preview.png"><img src="preview.png" alt="IssueLens results with a quoted GitHub comment and links to related issues" width="840"></a>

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

Replace `pallets/flask` with the public `owner/repository` you want to search. The collector skips pull requests and writes `corpus.json`. Restart the server to load it. Remove `corpus.json` to return to the eight curated Flask issues in `sample.json`. The built-in demo works without GitHub API credentials. Live collection is subject to GitHub’s rate limits.

## How it works

IssueLens offers TF-IDF, BM25, dense LSA retrieval, hybrid search, and hybrid reranking. It expands common wording for upload limits, timeouts, and disconnects. A recommendation requires a strong match and an eligible excerpt from the discussion. Check the cited comment and version details before applying a suggestion.

The dense mode uses local LSA by default. To try MiniLM, install `sentence-transformers` into the same virtual environment and set `MINILM=1` before starting the server. The optional model downloads on first use.

## Evaluate

Run `evaluate.py` with the virtual environment’s Python to reproduce the eight curated demo queries in [demo_results.txt](demo_results.txt). For independent evaluation, run `evaluate.py corpus.json queries.json` with a JSON array of cases. Each case has `q` (query), `target` (relevant issue number), `date` (ISO UTC cutoff), and `answer` (whether a proposed resolution is supported). Include at least three eligible earlier issues per case. The demo metrics measure ranking and answer-or-abstain behavior on a small curated snapshot.
