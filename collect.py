"""Collect closed (or open) issues from one or more public repositories.

Set GITHUB_TOKEN for a much higher API rate limit. Re-running is incremental:
issues whose `updated_at` has not changed reuse their cached comments.
"""

import argparse
import json
import re

from engine import ROOT
from github_api import GitHubClient


def collect(repos, limit, state="closed", since=None, client=None):
    client = client or GitHubClient()
    dest = ROOT / "corpus.json"
    existing = json.loads(dest.read_text(encoding="utf8")) if dest.exists() else []
    cache = {(x["repo"], x["number"]): x for x in existing}
    out = []
    for repo in repos:
        count = 0
        params = dict(state=state, sort="updated", direction="desc")
        if since:
            params["since"] = since
        for item in client.paginate(f"repos/{repo}/issues", max_pages=50, **params):
            if "pull_request" in item:
                continue
            n = item["number"]
            row = cache.get((repo, n))
            if not row or row.get("updated") != item["updated_at"]:
                comments = []
                if item.get("comments"):
                    for c in client.paginate(
                        f"repos/{repo}/issues/{n}/comments", max_pages=20
                    ):
                        comments.append(
                            dict(
                                text=(c.get("body") or "")[:5000],
                                id=c["id"],
                                date=c.get("updated_at") or "",
                            )
                        )
                row = dict(
                    repo=repo,
                    number=n,
                    title=item["title"],
                    body=(item.get("body") or "")[:6000],
                    closed=item.get("closed_at") or item.get("updated_at") or "",
                    updated=item.get("updated_at") or "",
                    state=item.get("state", state),
                    comments=comments,
                    labels=[l["name"] for l in item.get("labels", [])],
                )
            out.append(row)
            count += 1
            if count >= limit:
                break
    if len(out) < 3:
        raise ValueError("Need at least three issues; old index retained")
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=2), encoding="utf8")
    tmp.replace(dest)
    print(f"Saved {len(out)} issues from {len(repos)} repo(s). "
          "The running server reloads the corpus automatically.")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repository", nargs="+", help="owner/project [owner/project ...]")
    p.add_argument("--limit", type=int, default=100, help="issues per repository")
    p.add_argument("--state", choices=["closed", "open", "all"], default="closed")
    p.add_argument("--since", help="only issues updated at/after this ISO timestamp")
    a = p.parse_args()
    if any(not re.fullmatch(r"[\w-]+/[\w.-]+", r) for r in a.repository) or a.limit < 3:
        p.error("Use owner/project and --limit >= 3")
    collect(a.repository, a.limit, state=a.state, since=a.since)
