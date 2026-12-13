# GitHub Issue Resolution Assistant

IssueLens is a local, single-repository research prototype. Download or clone the repository and run the Flask server to use the app. Use Python 3.11–3.13. Run these commands from this folder:

```sh
python -m venv .venv
# Activate on Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Activate on macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5051. Choose Large file rejected for a plain-language query with a cited excerpt, or Invalid JSON to see what happens when the corpus lacks resolution evidence. Expand a result to see shared terms and the issue link. Select another retrieval method and search again. Stop with Ctrl+C.

## Corpus and methods

The included sample.json contains eight public [Flask issues](https://github.com/pallets/flask/issues), with short curated search descriptions, titles and selected comment excerpts. For example [#6165](https://github.com/pallets/flask/issues/6165#issuecomment-5823580011) and [#6123](https://github.com/pallets/flask/issues/6123#issuecomment-5248665763). Missing evidence in this sample does not mean the full discussion lacks a solution. No keys or external inference required.

`python collect.py pallets/flask --limit 15` fetches recent public closed issues from GitHub, excludes PRs, reuses unchanged records, and replaces corpus.json on success. Use another owner/repository if desired. Restart the app. Delete corpus.json to restore the curated demo. The script scans up to 20 pages and the first 500 comments per issue. Public API rate limits apply; if limited, wait before retrying. Do not redistribute collected data without checking rights. Treat issue content as untrusted; do not paste sensitive material or run suggested commands blindly.

`engine.py` compares TF-IDF, BM25, dense vectors, weighted hybrid and top-20 reranking by title overlap and TF-IDF. Retrieval uses issue titles, descriptions and available labels. Common wording for upload limits, timeouts and disconnects is expanded into shared search terms. The default dense model is latent semantic analysis, not a pretrained encoder. Optional neural embeddings: install `python -m pip install sentence-transformers`, then set `MINILM=1` in the environment before launching or evaluating (PowerShell: `$env:MINILM='1'`; bash: `export MINILM=1`). First use downloads all-MiniLM-L6-v2. This optional path requires additional memory and was not tested here.

Responses are extractive, not LLM-generated. The app searches candidate comments for resolution language, checks that the excerpt is present and links its exact comment ID. Only the top hit may yield a recommendation, subject to overlap, score and margin checks. These heuristics cannot verify truth, author expertise, version compatibility or completeness. Scores are not calibrated. POST /search takes JSON with q and mode (GET /info lists modes).

## Experiments

`python evaluate.py` runs eight hand-written smoke queries against the included snapshot, with a date cutoff. demo_results.txt contains the observed results. These examples reuse issue vocabulary and are too small and easy to support accuracy claims. For independent evaluation use `python evaluate.py corpus.json queries.json` with a JSON list of objects like `{"q":"...", "target":6165, "date":"2026-11-01", "answer":true}`. Target is the single relevant issue number; answer means a proposed resolution is supported. Supply ISO UTC cutoff dates, at least three earlier issues per query and independently labeled queries. Indexing excludes later closures and later updates when available. An up-to-date snapshot cannot fully reconstruct historical edits; archive dated snapshots for rigorous experiments. Citation hits measure target ID agreement, not factual correctness. Have reviewers independently assess excerpt relevance and solution quality before using results in a dissertation.
