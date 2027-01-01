import os
import threading
import time

from flask import Flask, abort, jsonify, request

from engine import MODES, ROOT, Index, load
from github_api import GitHubError
from live import live_search

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=32768, TRUSTED_HOSTS=["localhost", "127.0.0.1"])

_lock = threading.Lock()
_state = {"index": None, "mtime": None, "path": None, "loaded_at": None}


def corpus_path():
    path = ROOT / "corpus.json"
    return path if path.exists() else ROOT / "sample.json"


def current_index():
    """Realtime corpus: rebuild automatically when corpus.json changes."""
    path = corpus_path()
    mtime = path.stat().st_mtime
    with _lock:
        # Key on path too: corpus.json appearing with the same mtime as
        # sample.json must still trigger a rebuild.
        if _state["index"] is None or _state["mtime"] != mtime or _state["path"] != path:
            _state["index"] = Index(load())
            _state["mtime"] = mtime
            _state["path"] = path
            _state["loaded_at"] = time.time()
        return _state["index"]


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/health")
def health():
    index = current_index()
    return dict(
        status="ok",
        issues=len(index.items),
        model=index.name,
        corpus=corpus_path().name,
        token_configured=bool(os.getenv("GITHUB_TOKEN")),
    )


@app.get("/info")
def info():
    index = current_index()
    repos = sorted({item["repo"] for item in index.items})
    return dict(
        count=len(index.items),
        repo=repos[0] if len(repos) == 1 else f"{len(repos)} repositories",
        repos=repos,
        model=index.name,
        modes=MODES,
    )


def _payload():
    d = request.get_json(silent=True)
    if (
        not isinstance(d, dict)
        or not isinstance(d.get("q"), str)
        or not 2 <= len(d["q"].strip()) <= 6000
        or d.get("mode") not in MODES
    ):
        abort(400, description="Expected JSON with q (2-6000 chars) and a valid mode")
    return d


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
def json_error(error):
    return jsonify(error=error.description or error.name), error.code


@app.post("/search")
def search():
    d = _payload()
    return current_index().search(d["q"], d["mode"])


@app.post("/live-search")
def live():
    """Search any public repository in realtime via the GitHub API."""
    d = _payload()
    repo = d.get("repo", "")
    if not isinstance(repo, str):
        abort(400, description="repo must be an owner/repository string")
    try:
        return jsonify(live_search(repo.strip(), d["q"], d["mode"]))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except GitHubError as e:
        return jsonify(error=str(e)), 502


if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", "5051")), host=os.getenv("HOST", "127.0.0.1"))
