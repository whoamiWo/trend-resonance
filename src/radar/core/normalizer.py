"""统一条目归一化与 owner/repo 抽取（含负例回收，用于 Day 0 抗噪评估）。"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from urllib.parse import urlparse

GITHUB_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9][A-Za-z0-9_.-]{0,38})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})"
)
BARE_REPO_RE = re.compile(r"(?<![A-Za-z0-9_./-])([A-Za-z0-9][A-Za-z0-9_.-]{1,38})/([A-Za-z0-9][A-Za-z0-9_.-]{1,99})(?![A-Za-z0-9_./-])")

# 明显不是 GitHub 仓库的路径前缀 / 常见误命中
BAD_OWNERS = {
    "usr", "home", "etc", "var", "tmp", "opt", "bin", "lib", "src", "dist", "build",
    "node_modules", "assets", "static", "public", "api", "v1", "v2", "v3",
    "www", "http", "https", "com", "cn", "org", "io", "dev",
    "yaml", "json", "xml", "csv", "sql", "html", "css", "js", "ts", "py",
}
BAD_REPOS = {"index.html", "index.js", "main.py", "README.md", "package.json", "robots.txt"}
CANDIDATE_HINT_RE = re.compile(r"[/@]")


def strip_html(text: str) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", plain).strip()


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def normalize_repo(owner: str, repo: str) -> str | None:
    owner, repo = owner.strip(".,;:!?)'\"`"), repo.strip(".,;:!?)'\"`")
    repo = repo.removesuffix(".git").removesuffix("/")
    if owner.lower() in BAD_OWNERS or repo.lower() in BAD_REPOS:
        return None
    if "." in owner and owner.lower().endswith((".com", ".cn", ".org", ".io", ".net", ".co")):
        return None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", owner) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]*", repo
    ):
        return None
    if repo.endswith((".xml", ".json", ".html", ".js", ".css", ".py", ".md", ".png", ".jpg")):
        return None
    return f"{owner}/{repo}"


def extract_repo(text: str, url: str = "") -> tuple[str | None, list[str]]:
    """返回 (命中仓库, 疑似但未确认的候选串)；候选串用于构建负例回归集。"""
    candidates: list[str] = []
    for src in (url, text or ""):
        for match in GITHUB_URL_RE.finditer(src or ""):
            norm = normalize_repo(match.group(1), match.group(2))
            if norm:
                return norm.lower(), candidates
        for match in BARE_REPO_RE.finditer(src or ""):
            raw = f"{match.group(1)}/{match.group(2)}"
            if CANDIDATE_HINT_RE.search(src) and not any(c in raw for c in ("/",)):
                continue
            norm = normalize_repo(match.group(1), match.group(2))
            if norm or any(tok in raw.lower() for tok in (".", "/")):
                candidates.append(raw)
    # 裸 owner/repo 命中只在文本含明确开源语境时才采信，避免误抽路径
    context = (text or "").lower()
    strong = any(k in context for k in ("github.com", "开源", "仓库", "repo", "github", "star", "项目"))
    if strong:
        for raw in candidates:
            norm = normalize_repo(*raw.split("/", 1))
            if norm:
                return norm.lower(), candidates
    return None, candidates


def canonical_url(url: str) -> str:
    parsed = urlparse(url or "")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
