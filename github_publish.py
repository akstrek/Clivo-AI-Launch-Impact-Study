"""
github_publish.py
------------------
Real commit mechanism for Launchpad (see launchpad.py) publishes. Pushes a
batch of files to a GitHub repo as ONE atomic commit via GitHub's Git Data
API (blob -> tree -> commit -> ref update) -- not sequential Contents-API
writes, which could leave the repo in a half-updated state if a request
failed partway through the sequence.

Uses `requests` + a GitHub Personal Access Token; no git binary, no
GitPython.
"""
from __future__ import annotations

import base64
import os

import requests

_API_BASE = "https://api.github.com"
_DEFAULT_BRANCH = "main"


class GitHubPublishError(RuntimeError):
    """Raised when a GitHub Git Data API call fails, with the API's actual
    error body included in the message so a publish failure surfaces a real
    reason (auth failure, branch protection, etc.), not a generic
    requests.HTTPError."""


def _check(resp: requests.Response, step: str) -> dict:
    if not (200 <= resp.status_code < 300):
        try:
            body = resp.json()
        except ValueError:
            body = resp.text
        raise GitHubPublishError(
            f"GitHub API call failed at step {step!r} "
            f"({resp.request.method} {resp.request.url}): "
            f"HTTP {resp.status_code} -- {body}"
        )
    return resp.json() if resp.content else {}


def commit_files(
    files: dict[str, bytes],
    message: str,
    repo: str | None = None,
    branch: str | None = None,
    token: str | None = None,
) -> str:
    """Create ONE atomic commit updating/adding all `files` (repo-relative
    path -> raw bytes) on `branch` of `repo`, via GitHub's Git Data API
    (blob -> tree -> commit -> ref update) -- not sequential Contents-API
    writes, which could race a Railway rebuild triggered by the first file
    landing before the rest do. Uses `requests` + a PAT; no git binary, no
    GitPython. Returns the new commit sha.

    Credentials/target default to the env vars GITHUB_PUBLISH_TOKEN,
    GITHUB_PUBLISH_REPO (e.g. "owner/repo"), and GITHUB_PUBLISH_BRANCH
    (default "main"), but each can be overridden by passing it explicitly
    (env var is the default source, params let a caller/test override).

    Raises RuntimeError immediately (before any network call) if no token is
    configured -- Launchpad publishing being unconfigured should surface as
    a clear message, not a confusing auth error deep inside `requests`.
    Raises GitHubPublishError with the GitHub API's actual error body on any
    non-2xx response at any step.
    """
    token = token if token is not None else os.environ.get("GITHUB_PUBLISH_TOKEN")
    if not token:
        raise RuntimeError(
            "Launchpad publishing isn't configured: the GITHUB_PUBLISH_TOKEN "
            "environment variable is unset. Set it to a GitHub Personal "
            "Access Token with repo write access (and set GITHUB_PUBLISH_REPO "
            "to 'owner/repo') before calling commit_files()."
        )

    repo = repo if repo is not None else os.environ.get("GITHUB_PUBLISH_REPO")
    if not repo:
        raise RuntimeError(
            "Launchpad publishing isn't configured: the GITHUB_PUBLISH_REPO "
            "environment variable is unset (expected 'owner/repo')."
        )

    branch = branch if branch is not None else os.environ.get("GITHUB_PUBLISH_BRANCH", _DEFAULT_BRANCH)

    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })

    # 1. GET the branch ref -> base commit sha
    resp = session.get(f"{_API_BASE}/repos/{repo}/git/ref/heads/{branch}", timeout=30)
    ref_data = _check(resp, "get ref")
    base_commit_sha = ref_data["object"]["sha"]

    # 2. GET the base commit -> base tree sha
    resp = session.get(f"{_API_BASE}/repos/{repo}/git/commits/{base_commit_sha}", timeout=30)
    base_commit_data = _check(resp, "get base commit")
    base_tree_sha = base_commit_data["tree"]["sha"]

    # 3. POST a blob per file (base64-encoded content)
    tree_entries = []
    for path, content in files.items():
        b64_content = base64.b64encode(content).decode("ascii")
        resp = session.post(
            f"{_API_BASE}/repos/{repo}/git/blobs",
            json={"content": b64_content, "encoding": "base64"},
            timeout=30,
        )
        blob_data = _check(resp, f"create blob for {path!r}")
        tree_entries.append({
            "path": path,
            "mode": "100644",
            "type": "blob",
            "sha": blob_data["sha"],
        })

    # 4. POST a tree (base_tree + the blob shas/paths)
    resp = session.post(
        f"{_API_BASE}/repos/{repo}/git/trees",
        json={"base_tree": base_tree_sha, "tree": tree_entries},
        timeout=30,
    )
    tree_data = _check(resp, "create tree")
    new_tree_sha = tree_data["sha"]

    # 5. POST a commit (tree + parent)
    resp = session.post(
        f"{_API_BASE}/repos/{repo}/git/commits",
        json={"message": message, "tree": new_tree_sha, "parents": [base_commit_sha]},
        timeout=30,
    )
    commit_data = _check(resp, "create commit")
    new_commit_sha = commit_data["sha"]

    # 6. PATCH the ref to point at the new commit (fast-forward, not forced)
    resp = session.patch(
        f"{_API_BASE}/repos/{repo}/git/refs/heads/{branch}",
        json={"sha": new_commit_sha, "force": False},
        timeout=30,
    )
    _check(resp, "update ref")

    return new_commit_sha
