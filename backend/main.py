"""
FastAPI 主入口 — SSE 端点，接收 GitHub URL，返回多 Agent 分析流。
"""
import os
import re
import json
import asyncio
from urllib.parse import urlparse

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv

from orchestrator import Orchestrator

load_dotenv()

app = FastAPI(title="Repo Health Checker", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")


def parse_github_url(url: str) -> tuple[str, str] | None:
    """从 GitHub URL 中提取 owner 和 repo。"""
    # 支持格式:
    # https://github.com/owner/repo
    # https://github.com/owner/repo.git
    # github.com/owner/repo
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    # 去掉协议
    if "://" in url:
        url = url.split("://", 1)[1]
    # 去掉 www.
    url = url.replace("www.", "")
    # 匹配 github.com/owner/repo
    m = re.match(r"github\.com/([^/]+)/([^/]+)", url)
    if not m:
        return None
    return m.group(1), m.group(2)


async def sse_event_stream(owner: str, repo: str):
    """生成 SSE 事件流。"""
    orch = Orchestrator(
        anthropic_api_key=ANTHROPIC_API_KEY,
        github_token=GITHUB_TOKEN or None,
        anthropic_base_url=ANTHROPIC_BASE_URL or None,
    )

    try:
        async for event in orch.run(owner, repo):
            data = json.dumps(event, ensure_ascii=False)
            yield f"data: {data}\n\n"
            # 让出控制权，给前端缓冲时间
            await asyncio.sleep(0.01)
    except Exception as e:
        error_data = json.dumps({"type": "error", "content": str(e)}, ensure_ascii=False)
        yield f"data: {error_data}\n\n"

    # SSE 结束标记
    yield "data: [DONE]\n\n"


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/analyze")
async def analyze(url: str = Query(..., description="GitHub 仓库 URL")):
    """
    SSE 端点：接收 GitHub URL，返回多 Agent 分析流。
    前端使用 EventSource 连接此端点。
    """
    parsed = parse_github_url(url)
    if not parsed:
        return StreamingResponse(
            content=iter([
                f"data: {json.dumps({'type': 'error', 'content': '无效的 GitHub URL，请检查输入'}, ensure_ascii=False)}\n\n",
                "data: [DONE]\n\n",
            ]),
            media_type="text/event-stream",
        )

    owner, repo = parsed
    return StreamingResponse(
        content=sse_event_stream(owner, repo),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 nginx 缓冲
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
