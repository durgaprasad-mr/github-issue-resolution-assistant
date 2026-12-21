import pytest
import requests

from engine import Index, evidence, load, split_identifier, tokens
from github_api import GitHubClient, GitHubError


def test_split_identifier():
    assert split_identifier("MAX_CONTENT_LENGTH") == ["max", "content", "length"]
    assert split_identifier("streamWithContext") == ["stream", "with", "context"]
    assert "content" in tokens("MAX_CONTENT_LENGTH")


def test_identifier_split_query_finds_issue():
    out = Index(load()).search("max content length ignored", "Reranked hybrid")
    assert out["matches"][0]["id"].endswith("#6165")


def test_empty_and_tiny_corpus_do_not_crash():
    assert Index([]).search("upload too large", "Hybrid")["matches"] == []
    out = Index(load()[:1]).search("quantum chromodynamics", "Hybrid")
    assert out["supported"] is False
    assert out["confidence"] <= 0.2 or not out["matches"]


def test_search_validates_input():
    idx = Index(load())
    with pytest.raises(ValueError):
        idx.search("", "Hybrid")
    with pytest.raises(ValueError):
        idx.search("upload", "Not a mode")
    with pytest.raises(ValueError):
        Index("not a list")


def test_evidence_rejects_negation_and_prefers_relevant():
    row = {
        "comments": [
            {"id": 1, "date": "2026-01-01", "text": "The fix is not fixed yet, still fails for uploads."},
            {"id": 2, "date": "2026-01-02", "text": "Workaround: restart the server every morning."},
            {"id": 3, "date": "2026-01-03", "text": "The fix is to configure MAX_CONTENT_LENGTH for uploads."},
        ]
    }
    proof = evidence(row, "9999", {"upload", "max_content_length"})
    assert proof["comment"] == 3


def test_evidence_respects_cutoff():
    row = {"comments": [{"id": 1, "date": "2027-06-01",
                         "text": "The fix is to configure the upload limit."}]}
    assert evidence(row, "2027-01-01", {"upload"}) is None


class _Response:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class _Session:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def get(self, url, **kwargs):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_github_client_404_is_clear_error():
    client = GitHubClient(token="", session=_Session([_Response(404)]))
    with pytest.raises(GitHubError, match="not found"):
        client.get("repos/nope/nope")


def test_github_client_retries_network_errors(monkeypatch):
    monkeypatch.setattr("github_api.time.sleep", lambda _: None)
    session = _Session([requests.ConnectionError("down"), _Response(200, {"ok": True})])
    client = GitHubClient(token="", session=session)
    assert client.get("rate_limit") == {"ok": True}


def test_github_client_invalid_json():
    client = GitHubClient(token="", session=_Session([_Response(200, None)]))
    with pytest.raises(GitHubError, match="invalid JSON"):
        client.get("rate_limit")


def test_app_returns_json_errors():
    import app as app_module

    client = app_module.app.test_client()
    response = client.post("/search", json={"q": "x", "mode": "Hybrid"})
    assert response.status_code == 400
    assert "error" in response.json
    response = client.post("/live-search", json={"q": "upload too large", "mode": "Hybrid", "repo": 42})
    assert response.status_code == 400
    assert client.get("/health").json["status"] == "ok"
