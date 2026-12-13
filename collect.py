"""Fetch public issues only. No credentials required."""

import re, time, argparse, json, requests
from engine import ROOT


def get(path, **params):
    for attempt in range(4):
        r = requests.get(
            "https://api.github.com/repos/" + path, params=params, timeout=25
        )
        if r.status_code not in (429, 502, 503, 504):
            break
        time.sleep(2**attempt)
    r.raise_for_status()
    return r.json()


def collect(repo, limit):
    dest = ROOT / "corpus.json"
    existing = json.loads(dest.read_text(encoding="utf8")) if dest.exists() else []
    cache = {x["number"]: x for x in existing if x["repo"] == repo}
    out = []
    for page in range(1, 21):
        batch = get(
            repo + "/issues",
            state="closed",
            sort="updated",
            direction="desc",
            per_page=50,
            page=page,
        )
        if not batch:
            break
        for item in batch:
            if "pull_request" in item:
                continue
            n = item["number"]
            row = cache.get(n)
            if not row or row["updated"] != item["updated_at"]:
                comments = []
                for p in range(1, min(5, (item["comments"] + 99) // 100) + 1):
                    chunk = get(f"{repo}/issues/{n}/comments", per_page=100, page=p)
                    comments.extend(
                        dict(
                            text=(x["body"] or "")[:5000],
                            id=x["id"],
                            date=x["updated_at"],
                        )
                        for x in chunk
                    )
                row = dict(
                    repo=repo,
                    number=n,
                    title=item["title"],
                    body=(item["body"] or "")[:6000],
                    closed=item["closed_at"],
                    updated=item["updated_at"],
                    comments=comments,
                    labels=[l["name"] for l in item["labels"]],
                )
            out.append(row)
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    if len(out) < 3:
        raise ValueError("Need at least three issues; old index retained")
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=2), encoding="utf8")
    tmp.replace(dest)
    print("Saved", len(out), "issues. Restart app.py.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("repository")
    p.add_argument("--limit", type=int, default=15)
    a = p.parse_args()
    if not re.fullmatch(r"[\w-]+/[\w.-]+", a.repository) or a.limit < 3:
        p.error("Use owner/project and --limit >= 3")
    collect(a.repository, a.limit)
