"""Shared GitHub REST client: token auth, rate-limit aware retries, pagination."""

import os
import time

import requests

API = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self, token=None, session=None, timeout=25):
        self.token = token if token is not None else os.getenv("GITHUB_TOKEN", "")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.rate_remaining = None
        self.rate_reset = None

    def headers(self):
        h = {"Accept": "application/vnd.github+json", "User-Agent": "IssueLens"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def get(self, path, **params):
        """GET an API path (or absolute URL), retrying transient failures.

        Honours Retry-After / X-RateLimit-Reset on 403/429 instead of
        hammering the API, and records the remaining quota for callers.
        """
        url = path if path.startswith("http") else f"{API}/{path.lstrip('/')}"
        last = None
        for attempt in range(5):
            r = self.session.get(
                url, params=params or None, headers=self.headers(), timeout=self.timeout
            )
            self.rate_remaining = r.headers.get("X-RateLimit-Remaining")
            self.rate_reset = r.headers.get("X-RateLimit-Reset")
            if r.status_code == 200:
                return r.json()
            last = r
            if r.status_code in (403, 429):
                retry_after = r.headers.get("Retry-After")
                if retry_after and attempt < 4:
                    time.sleep(min(int(retry_after), 60))
                    continue
                raise GitHubError(
                    "GitHub API rate limit reached. Set GITHUB_TOKEN for a "
                    "higher quota, or retry after the reset time."
                )
            if r.status_code in (502, 503, 504) and attempt < 4:
                time.sleep(2**attempt)
                continue
            break
        raise GitHubError(f"GitHub API error {last.status_code} for {url}")

    def paginate(self, path, max_pages=20, **params):
        params.setdefault("per_page", 100)
        for page in range(1, max_pages + 1):
            batch = self.get(path, page=page, **params)
            if not batch:
                return
            yield from batch
            if len(batch) < params["per_page"]:
                return
