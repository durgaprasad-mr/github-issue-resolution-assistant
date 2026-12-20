import pytest

from live import live_search


class FakeClient:
    rate_remaining = "59"

    def get(self, path, **params):
        if path == "search/issues":
            return {
                "items": [
                    {
                        "number": n,
                        "title": f"Upload size limit issue {n}",
                        "body": "Large file upload rejected with 413 payload too large",
                        "closed_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-02T00:00:00Z",
                        "state": "closed",
                        "comments": 1,
                        "labels": [{"name": "bug"}],
                    }
                    for n in (1, 2, 3)
                ]
            }
        return [
            {
                "id": 99,
                "body": "The fix is to configure MAX_CONTENT_LENGTH for uploads.",
                "updated_at": "2026-01-01T12:00:00Z",
            }
        ]


def test_live_search_ranks_and_cites():
    out = live_search(
        "owner/repo", "upload file too large 413", "Reranked hybrid",
        client=FakeClient(),
    )
    assert out["source"] == "live"
    assert out["fetched"] == 3
    assert out["matches"]


def test_live_search_rejects_bad_repo():
    with pytest.raises(ValueError):
        live_search("not a repo", "upload", "Hybrid", client=FakeClient())
