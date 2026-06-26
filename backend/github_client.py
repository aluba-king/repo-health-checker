"""
GitHub API 客户端 — 获取仓库元数据、README、目录结构等。
"""
import httpx
import base64
import re
from dataclasses import dataclass, field


GITHUB_API_BASE = "https://api.github.com"


@dataclass
class RepoMeta:
    """仓库元数据"""
    full_name: str
    description: str = ""
    stars: int = 0
    forks: int = 0
    open_issues: int = 0
    language: str = ""
    languages: dict = field(default_factory=dict)
    topics: list = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    license_name: str = ""


@dataclass
class RepoData:
    """仓库完整数据"""
    meta: RepoMeta
    readme: str = ""           # README.md 原始内容
    readme_html: str = ""      # README 渲染后的 HTML（如果 API 提供）
    file_tree: list = field(default_factory=list)  # 目录结构
    key_files: dict = field(default_factory=dict)   # 关键文件内容


class GitHubClient:
    """GitHub REST API 客户端"""

    def __init__(self, token: str | None = None):
        self.headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoHealthChecker/1.0",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def fetch_all(self, owner: str, repo: str) -> RepoData:
        """一站式获取仓库的所有分析所需数据。"""
        async with httpx.AsyncClient(headers=self.headers, timeout=30) as client:
            meta = await self._fetch_meta(client, owner, repo)
            readme = await self._fetch_readme(client, owner, repo)
            file_tree = await self._fetch_file_tree(client, owner, repo)
            key_files = await self._fetch_key_files(client, owner, repo, file_tree)

        return RepoData(
            meta=meta,
            readme=readme,
            file_tree=file_tree,
            key_files=key_files,
        )

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    async def _fetch_meta(self, client: httpx.AsyncClient, owner: str, repo: str) -> RepoMeta:
        resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
        self._check_response(resp)
        data = resp.json()

        # 语言分布需要额外请求
        languages = {}
        try:
            lang_resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/languages")
            if lang_resp.status_code == 200:
                languages = lang_resp.json()
            else:
                self._check_response(lang_resp)
        except Exception:
            pass

        return RepoMeta(
            full_name=data.get("full_name", f"{owner}/{repo}"),
            description=data.get("description") or "",
            stars=data.get("stargazers_count", 0),
            forks=data.get("forks_count", 0),
            open_issues=data.get("open_issues_count", 0),
            language=data.get("language") or "",
            languages=languages,
            topics=data.get("topics") or [],
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            license_name=(data.get("license") or {}).get("spdx_id", "Unknown"),
        )

    async def _fetch_readme(self, client: httpx.AsyncClient, owner: str, repo: str) -> str:
        resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/readme")
        if resp.status_code == 404:
            return ""
        resp.raise_for_status()
        data = resp.json()
        content = data.get("content", "")
        try:
            return base64.b64decode(content).decode("utf-8", errors="replace")
        except Exception:
            return ""

    async def _fetch_file_tree(self, client: httpx.AsyncClient, owner: str, repo: str) -> list:
        """获取顶层目录树（递归，限制深度 3 层，最多 200 条）。"""
        # 使用 Git Trees API 获取递归树
        # 先获取默认分支
        repo_resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
        self._check_response(repo_resp)
        default_branch = repo_resp.json().get("default_branch", "main")

        # 获取该分支最新的 commit SHA
        branch_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/branches/{default_branch}"
        )
        branch_resp.raise_for_status()
        sha = branch_resp.json()["commit"]["commit"]["tree"]["sha"]

        # 递归获取 tree
        tree_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{sha}",
            params={"recursive": "1"},
        )
        tree_resp.raise_for_status()
        tree = tree_resp.json().get("tree", [])

        # 限制深度和数量
        entries = []
        for item in tree:
            depth = item["path"].count("/")
            if depth > 2:          # 最多 3 层
                continue
            entries.append({
                "path": item["path"],
                "type": item["type"],  # "blob" or "tree"
                "size": item.get("size", 0),
            })
            if len(entries) >= 200:
                break

        return entries

    async def _fetch_key_files(
        self, client: httpx.AsyncClient, owner: str, repo: str, file_tree: list
    ) -> dict:
        """下载关键文件内容用于代码审计。"""
        # 确定要获取的关键文件
        interesting = [
            "package.json", "requirements.txt", "pyproject.toml", "Cargo.toml",
            "go.mod", "pom.xml", "build.gradle", "CMakeLists.txt",
            "tsconfig.json", "eslint.config.js", ".eslintrc.js",
            "Dockerfile", "docker-compose.yml", ".github/workflows/",
        ]
        key_files = {}
        tree_paths = {e["path"] for e in file_tree if e["type"] == "blob"}

        for pattern in interesting:
            for path in tree_paths:
                if path == pattern or path.endswith(f"/{pattern}") or path.startswith(pattern):
                    content = await self._fetch_file_content(client, owner, repo, path)
                    if content:
                        key_files[path] = content[:8000]  # 截断，避免过长

        return key_files

    async def _fetch_file_content(
        self, client: httpx.AsyncClient, owner: str, repo: str, path: str
    ) -> str | None:
        try:
            resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            content = data.get("content", "")
            return base64.b64decode(content).decode("utf-8", errors="replace")
        except Exception:
            return None

    def _check_response(self, response: httpx.Response) -> None:
        if response.status_code == 403:
            message = response.text
            if "rate limit" in message.lower():
                raise httpx.HTTPStatusError(
                    "GitHub API 403: rate limit exceeded. 请检查 GITHUB_TOKEN 或等待一段时间后重试。",
                    request=response.request,
                    response=response,
                )
        response.raise_for_status()
