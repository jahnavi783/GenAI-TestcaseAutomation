import os
import env_loader  # noqa: F401 — loads .env with absolute path
import base64

import requests

from github.auth import get_installation_token


# ── Generic config/doc files (existing behaviour) ─────────────────────────────
KEY_FILES = [
    "README.md", "readme.md", "README.rst",
    "requirements.txt", "package.json", "pyproject.toml",
    "setup.py", "setup.cfg", "Pipfile",
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    ".env.example", "config.yaml", "config.yml",
]

# ── Flutter/mobile source patterns to deeply read ─────────────────────────────
# These extensions and path keywords tell us where screens, services,
# validations, routes, and state logic live in a Flutter repo.
MOBILE_SOURCE_EXTENSIONS = {".dart", ".kt", ".swift", ".java"}

MOBILE_HIGH_VALUE_KEYWORDS = [
    # Screen/page files — each is a testable UI flow
    "screen", "page", "view",
    # Services — contain API calls, business logic, validations
    "service", "repository", "repo", "api", "client",
    # State/bloc — contain conditions, transitions, validations
    "bloc", "cubit", "provider", "notifier", "controller", "viewmodel",
    # Auth, routing, config
    "auth", "login", "route", "router", "navigation", "config",
    # Domain models — tell us what fields/validations exist
    "model", "entity", "dto",
    # Common feature-specific names in FSM-type apps
    "job", "work_order", "ticket", "service_request", "fse",
    "location", "upload", "camera", "document", "pause", "resume",
    "complete", "checklist", "parts", "material",
]

MAX_FILE_CHARS = 3000
# How many mobile source files to deeply read (keeps prompt under token limit)
MAX_MOBILE_FILES = 40


def _get_base_and_headers():
    """Returns (base_url, headers_json, headers_diff) with a fresh token."""
    token = get_installation_token()
    owner = os.getenv("GITHUB_OWNER", "").strip()
    repo  = os.getenv("GITHUB_REPO", "").strip()

    if not owner or not repo:
        raise ValueError(
            "GITHUB_OWNER and GITHUB_REPO must be set in .env\n"
            f"  → Current values: OWNER='{owner}' REPO='{repo}'"
        )

    base = f"https://api.github.com/repos/{owner}/{repo}"
    headers_json = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
    }
    headers_diff = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3.diff",
    }
    return base, headers_json, headers_diff


def fetch_commit_diff(commit_sha: str) -> dict:
    base, headers_json, headers_diff = _get_base_and_headers()

    owner = os.getenv("GITHUB_OWNER", "").strip()
    repo  = os.getenv("GITHUB_REPO", "").strip()

    url = f"{base}/commits/{commit_sha}"
    print(f"  [fetch_diff] GET {url}")

    commit_response = requests.get(url, headers=headers_json, timeout=20)
    print(f"  [fetch_diff] Status: {commit_response.status_code}")

    if commit_response.status_code == 422:
        body = commit_response.text[:500]
        raise RuntimeError(
            f"GitHub returned 422 (Unprocessable) for commit {commit_sha[:7]}.\n"
            f"  → Full SHA received: {commit_sha}\n"
            f"  → Owner: {owner}  Repo: {repo}\n"
            f"  → GitHub response: {body}"
        )

    if commit_response.status_code == 404:
        body = commit_response.text[:500]
        raise RuntimeError(
            f"Commit {commit_sha[:7]} not found (404).\n"
            f"  → Owner: {owner}  Repo: {repo}\n"
            f"  → GitHub response: {body}"
        )

    if commit_response.status_code == 401:
        raise RuntimeError(
            "401 Unauthorized fetching commit.\n"
            "  → Check GITHUB_APP_ID, GITHUB_INSTALLATION_ID, and private key."
        )

    try:
        commit_response.raise_for_status()
    except requests.HTTPError as error:
        raise RuntimeError(
            f"Failed to fetch commit JSON for {commit_sha}: "
            f"HTTP {commit_response.status_code}\n"
            f"  → {commit_response.text[:300]}"
        ) from error

    diff_response = requests.get(url, headers=headers_diff, timeout=20)
    try:
        diff_response.raise_for_status()
    except requests.HTTPError as error:
        raise RuntimeError(
            f"Failed to fetch commit diff for {commit_sha}: "
            f"HTTP {diff_response.status_code}\n"
            f"  → {diff_response.text[:300]}"
        ) from error

    commit_payload = commit_response.json()
    commit_block   = commit_payload.get("commit", {})
    author_block   = commit_block.get("author", {})

    return {
        "sha":           commit_sha,
        "author":        author_block.get("name", "Unknown"),
        "message":       commit_block.get("message", ""),
        "timestamp":     author_block.get("date", ""),
        "files_changed": [
            f["filename"] for f in commit_payload.get("files", [])
            if isinstance(f, dict) and f.get("filename")
        ],
        "diff": diff_response.text,
    }


def _is_high_value_mobile_file(filepath: str) -> bool:
    """
    Returns True if this file is likely to contain screens, services,
    routes, validations, or business logic worth sending to the LLM.
    """
    path_lower = filepath.lower()
    _, ext = os.path.splitext(path_lower)

    if ext not in MOBILE_SOURCE_EXTENSIONS:
        return False

    # Skip generated/build files — they add noise without insight
    skip_dirs = [
        ".dart_tool", "build/", ".gradle", "Pods/", ".symlinks",
        "generated_plugin", ".g.dart", ".freezed.dart",
        "node_modules", "__pycache__",
    ]
    if any(skip in filepath for skip in skip_dirs):
        return False

    filename = os.path.basename(path_lower)
    # Always include main entry point and route definitions
    if filename in {"main.dart", "app.dart", "routes.dart", "router.dart"}:
        return True

    return any(kw in path_lower for kw in MOBILE_HIGH_VALUE_KEYWORDS)


def _score_mobile_file(filepath: str) -> int:
    """
    Higher score = more likely to contain testable logic.
    Used to prioritise which files we read when there are many.
    """
    path_lower = filepath.lower()
    score = 0

    # Screens and pages are the highest value — each is a test scenario
    if any(kw in path_lower for kw in ("screen", "page", "view")):
        score += 10
    # Services and repos contain API calls and validations
    if any(kw in path_lower for kw in ("service", "repository", "repo", "api")):
        score += 8
    # State management contains conditions and transitions
    if any(kw in path_lower for kw in ("bloc", "cubit", "provider", "controller")):
        score += 7
    # Feature-specific keywords for FSM/field service apps
    if any(kw in path_lower for kw in (
        "job", "work_order", "fse", "location", "upload",
        "pause", "resume", "complete", "parts", "document"
    )):
        score += 5
    # Auth and routing
    if any(kw in path_lower for kw in ("auth", "login", "route", "router")):
        score += 4

    return score


def fetch_repo_context() -> dict:
    base, headers_json, _ = _get_base_and_headers()

    # ── Full recursive file tree ──────────────────────────────────────────────
    tree_response = requests.get(
        f"{base}/git/trees/HEAD",
        headers=headers_json,
        params={"recursive": "1"},
        timeout=20,
    )
    tree_response.raise_for_status()
    tree_data = tree_response.json()

    file_tree = [
        item["path"]
        for item in tree_data.get("tree", [])
        if item.get("type") == "blob"
    ]

    key_file_contents: dict[str, str] = {}

    # ── Step 1: Read generic config/doc files (original behaviour) ────────────
    for filepath in file_tree:
        filename = os.path.basename(filepath)
        if filename in KEY_FILES and filepath not in key_file_contents:
            content = _fetch_file_content(base, filepath, headers_json)
            if content:
                key_file_contents[filepath] = content[:MAX_FILE_CHARS]

    # ── Step 2: Find and rank mobile source files ─────────────────────────────
    mobile_candidates = [
        fp for fp in file_tree if _is_high_value_mobile_file(fp)
    ]

    # Sort by score descending so the most valuable files are read first
    mobile_candidates.sort(key=_score_mobile_file, reverse=True)

    print(f"  [fetcher] Found {len(mobile_candidates)} high-value mobile source files")

    files_read = 0
    for filepath in mobile_candidates:
        if files_read >= MAX_MOBILE_FILES:
            break
        if filepath in key_file_contents:
            continue
        content = _fetch_file_content(base, filepath, headers_json)
        if content:
            key_file_contents[filepath] = content[:MAX_FILE_CHARS]
            files_read += 1

    print(f"  [fetcher] Total files sent to LLM: {len(key_file_contents)}")

    return {
        "file_tree":         file_tree,
        "key_file_contents": key_file_contents,
    }


def _fetch_file_content(base_url: str, filepath: str, headers: dict) -> str:
    """Fetches raw content of a single file from the repo."""
    try:
        response = requests.get(
            f"{base_url}/contents/{filepath}",
            headers=headers,
            timeout=15,
        )
        if response.status_code != 200:
            return ""
        data = response.json()
        if data.get("encoding") == "base64":
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return data.get("content", "")
    except Exception:
        return ""
