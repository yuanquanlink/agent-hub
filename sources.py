"""Bounded read-only sensors. Source data never defines executable commands."""
import json
import re
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 512 * 1024
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def github_release(repo):
    if not REPOSITORY.fullmatch(repo):
        raise ValueError("Invalid GitHub owner/repository")
    request = Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "local-agent-hub"},
    )
    with urlopen(request, timeout=12) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("GitHub response too large")
    release = json.loads(data)
    url = f"https://github.com/{repo}/releases/tag/{release['tag_name']}"
    return {
        "key": f"{repo}/release/{release['id']}",
        "title": f"评估 {repo} 发布版本 {release['tag_name']}",
        "body": f"上游发布于 {release['published_at']}\n来源：{url}\n\n{(release.get('body') or '')[:3000]}",
        "url": url,
        "payload": {"repository": repo, "tag": release["tag_name"], "url": url,
                    "notes": (release.get("body") or "")[:3000], "published_at": release["published_at"]},
    }


def local_repository(path):
    path = Path(path).resolve(strict=True)
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(path), "status", "--porcelain=v1",
         "--untracked-files=no"],
        capture_output=True, check=True, timeout=10, encoding="utf-8", errors="replace",
    )
    if result.stdout.strip():
        yield {
            "key": str(path),
            "title": f"复核 {path.name} 的未提交改动",
            "body": result.stdout[:3000],
        }


def inbox_file(path):
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() not in {".md", ".txt"} or path.stat().st_size > MAX_BYTES:
        raise ValueError("Only bounded Markdown/text inbox files are supported")
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        match = re.match(r"^\s*[-*]\s+\[ \]\s+(.{1,300})$", line)
        if match:
            title = match.group(1)
            yield {"key": f"{path}:{title}", "title": title, "body": f"来源：{path}:{number}"}


def poll(config):
    sources = {
        "github_release": lambda value: [github_release(value)],
        "local_repository": local_repository,
        "inbox_file": inbox_file,
    }
    for kind, read in sources.items():
        for value in config.get(kind, []):
            try:
                yield kind, list(read(value)), None
            except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
                yield kind, [], f"{type(error).__name__}: {error}"[:240]

