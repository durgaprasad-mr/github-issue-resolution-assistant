"""Realtime search: query GitHub's Search API now, rank with the local engine.

No pre-collected corpus is needed. For a repository and a bug description we
fetch the most relevant closed issues live, pull their comments for evidence
extraction, and run the same hybrid ranking used for the local index.
Results are cached briefly so repeated searches do not burn API quota.
"""

import re
import threading
import time
from datetime import datetime, timezone

from engine import Index, tokens
from github_api import GitHubClient

REPO_RE = re.compile(r"^[\w-]+/[\w.-]+$")
_cache = {}
_cache_lock = threading.Lock()
CACHE_TTL = 60  # seconds
CACHE_MAX = 128


def _keywords(query, limit=8):
    # Dedupe: repeating a term in a GitHub search query only narrows it.
    words = list(dict.fromkeys(w for w in tokens(query) if len(w) > 2))
    return " ".join(words[:limit])


def _row(repo, item, comments):
    return dict(
        repo=repo,
        number=item["number"],
        title=item["title"],
        body=(item.get("body") or "")[:6000],
        closed=item.get("closed_at") or item.get("updated_at") or "",
        updated=item.get("updated_at") or "",
        state=item.get("state", "closed"),
        comments=[
            dict(
                text=(c.get("body") or "")[:5000],
                id=c["id"],
                date=c.get("updated_at") or "",
            )
            for c in comments
        ],
        labels=[l["name"] for l in item.get("labels", [])],
    )


def live_search(repo, query, mode, client=None, limit=20):
    if not REPO_RE.fullmatch(repo or ""):
        raise ValueError("Use owner/repository")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    key = (repo.lower(), query.strip().lower(), mode, limit)
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return {**hit[1], "cached": True}

    client = client or GitHubClient()
    search_q = f"repo:{repo} is:issue is:closed {_keywords(query)}".strip()
    data = client.get(
        "search/issues", q=search_q, sort="updated", order="desc", per_page=limit
    )
    items = [it for it in data.get("items", []) if "pull_request" not in it]
    if len(items) < 3:
        # Broaden: most recently updated closed issues in the repo.
        items = [
            it
            for it in client.get(
                f"repos/{repo}/issues",
                state="closed",
                sort="updated",
                direction="desc",
                per_page=limit,
            )
            if "pull_request" not in it
        ]
    if len(items) < 3:
        raise ValueError("Not enough closed issues in that repository to search")

    rows = []
    for item in items:
        comments = []
        if item.get("comments"):
            # Resolution comments are usually last, so page through all
            # comments (capped) instead of only the first 100.
            path = f"repos/{repo}/issues/{item['number']}/comments"
            if hasattr(client, "paginate"):
                comments = list(client.paginate(path, max_pages=3))[:300]
            else:
                comments = client.get(path, per_page=100)
        rows.append(_row(repo, item, comments))

    result = Index(rows).search(query, mode)
    result.update(
        source="live",
        repo=repo,
        fetched=len(rows),
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        rate_remaining=client.rate_remaining,
        cached=False,
    )
    with _cache_lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))  # evict oldest insertion
        _cache[key] = (now, result)
    return result
