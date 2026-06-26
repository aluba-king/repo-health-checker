"""
Agent 基类 — 封装 Anthropic API 调用与 SSE 输出。
"""
import asyncio
from anthropic import Anthropic
from typing import AsyncGenerator


class BaseAgent:
    """所有 Agent 的基类，提供 LLM 调用与流式输出能力。"""

    def __init__(self, name: str, system_prompt: str, api_key: str, model: str = "deepseek-chat", base_url: str | None = None):
        self.name = name
        self.system_prompt = system_prompt
        self.model = model
        client_kwargs = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url
        self.client = Anthropic(**client_kwargs)

    async def run(self, user_message: str) -> AsyncGenerator[dict, None]:
        """
        流式执行 Agent，yield 每个 SSE 事件 dict。
        事件格式: {"type": "agent_start"|"token"|"agent_done", "agent": str, "content": str}
        """
        yield {"type": "agent_start", "agent": self.name, "content": f"🔍 {self.name} 开始分析…"}

        response_text = ""
        max_retry = 2
        attempt = 0
        last_error: Exception | None = None

        while attempt <= max_retry:
            try:
                # anthropic SDK 0.112.0+ uses event-based streaming
                with self.client.messages.stream(
                    model=self.model,
                    max_tokens=4096,
                    system=self.system_prompt,
                    messages=[{"role": "user", "content": user_message}],
                ) as stream:
                    for event in stream:
                        if event.type == "content_block_delta":
                            text = event.delta.text
                            response_text += text
                            yield {"type": "token", "agent": self.name, "content": text}
                last_error = None
                break

            except Exception as e:
                last_error = e
                attempt += 1
                if attempt <= max_retry:
                    delay = 2 ** attempt
                    yield {
                        "type": "token",
                        "agent": self.name,
                        "content": f"\n⚠️ 调用失败，正在重试 {attempt}/{max_retry}，{delay}s 后继续: {str(e)}",
                    }
                    await asyncio.sleep(delay)
                else:
                    yield {
                        "type": "token",
                        "agent": self.name,
                        "content": f"\n❌ 调用失败，已重试 {max_retry} 次: {str(e)}",
                    }
                    raise

        yield {"type": "agent_done", "agent": self.name, "content": response_text}
