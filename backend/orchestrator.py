"""
多 Agent 编排器 — 并行或串行调度 Agent A / B / C，并流式输出结果。
"""
import asyncio
import json
from typing import AsyncGenerator

from github_client import GitHubClient, RepoData
from agents import CodeAuditor, ProductEvaluator, ScoreJudge


class Orchestrator:
    """编排 Agent A + B 并行 → Agent C 汇总"""

    def __init__(self, anthropic_api_key: str, github_token: str | None = None, anthropic_base_url: str | None = None):
        self.github = GitHubClient(token=github_token)
        self.agent_a = CodeAuditor(api_key=anthropic_api_key, base_url=anthropic_base_url)
        self.agent_b = ProductEvaluator(api_key=anthropic_api_key, base_url=anthropic_base_url)
        self.agent_c = ScoreJudge(api_key=anthropic_api_key, base_url=anthropic_base_url)

    async def run(self, owner: str, repo: str) -> AsyncGenerator[dict, None]:
        """
        主流程：获取数据 → Agent A+B 并行 → Agent C 汇总。
        每个步骤都通过 yield 推送 SSE 事件。
        """
        # ---------- 阶段 0：数据获取 ----------
        yield {"type": "phase", "phase": "fetch", "content": "📡 正在从 GitHub 获取仓库数据…"}
        try:
            repo_data: RepoData = await self.github.fetch_all(owner, repo)
        except Exception as e:
            yield {"type": "error", "content": f"获取仓库数据失败: {str(e)}"}
            return

        yield {
            "type": "fetch_done",
            "content": {
                "full_name": repo_data.meta.full_name,
                "description": repo_data.meta.description,
                "stars": repo_data.meta.stars,
                "forks": repo_data.meta.forks,
                "language": repo_data.meta.language,
                "languages": repo_data.meta.languages,
                "topics": repo_data.meta.topics,
                "file_count": len(repo_data.file_tree),
            },
        }

        # ---------- 构造 Agent 输入 ----------
        prompt_a = self._build_code_audit_prompt(repo_data)
        prompt_b = self._build_product_prompt(repo_data)

        # ---------- 阶段 1：Agent A + B 并行 ----------
        yield {"type": "phase", "phase": "analysis", "content": "🤖 Agent A (代码审计) 和 Agent B (产品价值) 并行分析中…"}

        errors = []

        # 用一个队列来合并两个 agent 的事件流。
        queue: asyncio.Queue = asyncio.Queue()
        # 存放 agent 完整结果
        agent_results: dict = {}

        async def agent_runner(agent, prompt, label):
            """运行单个 agent，将所有事件放入 queue，完成后放入结果。"""
            full = ""
            try:
                async for event in agent.run(prompt):
                    await queue.put(event)
                    if event["type"] == "token":
                        full += event["content"]
                    elif event["type"] == "agent_done":
                        full = event["content"]
            except Exception as e:
                errors.append(f"{label}: {e}")
            finally:
                agent_results[label] = full
                await queue.put(None)  # 标记完成

        task_a = asyncio.create_task(
            agent_runner(self.agent_a, prompt_a, "代码审计 Agent")
        )
        task_b = asyncio.create_task(
            agent_runner(self.agent_b, prompt_b, "产品价值 Agent")
        )

        # 收集两个 agent 的完整结果文本
        done_count = 0
        while done_count < 2:
            event = await queue.get()
            if event is None:
                done_count += 1
                continue
            yield event

        await task_a
        await task_b

        text_a = agent_results.get("代码审计 Agent", "")
        text_b = agent_results.get("产品价值 Agent", "")

        if errors:
            error_text = "; ".join(errors)
            yield {"type": "error", "content": error_text}

        if not text_a.strip() and not text_b.strip():
            yield {
                "type": "error",
                "content": "代码审计和产品价值分析均失败，无法继续汇总最终报告。",
            }
            return

        if errors:
            yield {
                "type": "phase",
                "phase": "judge",
                "content": "⚠️ 部分分析失败，仍继续进入 Agent C 汇总阶段…",
            }
        else:
            yield {"type": "phase", "phase": "judge", "content": "⚖️ Agent C (总分裁判) 正在综合评判…"}

        prompt_c = self._build_judge_prompt(
            repo_data,
            text_a or "代码审计失败，未生成详细报告。",
            text_b or "产品价值评估失败，未生成详细报告。",
        )
        text_c = ""
        async for event in self.agent_c.run(prompt_c):
            if event["type"] == "agent_done":
                text_c = event["content"]
            yield event

        # ---------- 阶段 3：输出最终报告 ----------
        yield {"type": "phase", "phase": "done", "content": "✅ 分析完成！"}

        # 尝试解析 JSON
        parsed = None
        try:
            # Agent C 输出可能包含额外文本，提取 JSON 对象
            json_match = _extract_json(text_c)
            if json_match:
                parsed = json.loads(json_match)
        except (json.JSONDecodeError, Exception):
            pass

        yield {"type": "result", "content": parsed or {"raw": text_c}}

    # ------------------------------------------------------------------
    # Prompt 构造
    # ------------------------------------------------------------------

    def _build_code_audit_prompt(self, data: RepoData) -> str:
        meta = data.meta
        tree_summary = _summarize_tree(data.file_tree)
        key_files_summary = "\n".join(
            f"### {path}\n```\n{content[:1500]}\n```"
            for path, content in list(data.key_files.items())[:8]
        )

        return f"""请审计以下 GitHub 仓库的技术质量。

## 仓库基本信息
- 名称: {meta.full_name}
- 主语言: {meta.language}
- 语言分布: {json.dumps(meta.languages, ensure_ascii=False)}
- Star: {meta.stars} | Fork: {meta.forks}
- 创建: {meta.created_at} | 更新: {meta.updated_at}

## 目录结构（前 200 条）
{tree_summary}

## 关键文件内容
{key_files_summary or "（无关键文件或获取失败）"}
"""

    def _build_product_prompt(self, data: RepoData) -> str:
        meta = data.meta
        readme_excerpt = data.readme[:5000] if data.readme else "（未找到 README.md）"

        return f"""请评估以下 GitHub 项目的产品价值和社区健康度。

## 仓库基本信息
- 名称: {meta.full_name}
- 描述: {meta.description}
- 主语言: {meta.language}
- 语言分布: {json.dumps(meta.languages, ensure_ascii=False)}
- Star: {meta.stars} | Fork: {meta.forks} | Open Issues: {meta.open_issues}
- 创建: {meta.created_at} | 更新: {meta.updated_at}
- License: {meta.license_name}
- Topics: {", ".join(meta.topics)}

## README.md
{readme_excerpt}
"""

    def _build_judge_prompt(self, data: RepoData, report_a: str, report_b: str) -> str:
        return f"""请综合以下两份报告，给出最终评分和优化建议。

## 仓库: {data.meta.full_name}

## 代码审计报告（Agent A）
{report_a}

## 产品价值报告（Agent B）
{report_b}

请直接输出 JSON 格式的最终报告。
"""


# ------------------------------------------------------------------
# 工具函数
# ------------------------------------------------------------------

def _summarize_tree(tree: list) -> str:
    """将文件树转为可读的缩进结构。"""
    lines = []
    for entry in tree:
        prefix = "  " * entry["path"].count("/")
        icon = "📁" if entry["type"] == "tree" else "📄"
        lines.append(f"{prefix}{icon} {entry['path']}")
    return "\n".join(lines)


def _extract_json(text: str) -> str | None:
    """从文本中提取第一个完整的 JSON 对象。"""
    import re
    # 尝试匹配 { ... } 的最外层
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i, ch in enumerate(text[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None
