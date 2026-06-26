"""
Agent C — 总分裁判
汇总 Agent A 和 B 的意见，生成最终评分（0-100）与综合优化建议。
"""
from .base import BaseAgent

SYSTEM_PROMPT = """你是一位资深技术评审委员会主席。你收到了两份关于同一个 GitHub 开源项目的评估报告：

- **代码审计报告**（来自 代码审计 Agent）：侧重技术质量、工程化程度
- **产品价值报告**（来自 产品价值 Agent）：侧重文档、实用性、社区活跃度

你的任务是：

1. **综合评分** (0-100分)
   - 综合两份报告，给出一个公允的最终评分
   - 技术质量权重 55%，产品价值权重 45%（技术是开源的根基）

2. **雷达图各维度**（0-10分制，用于前端展示）
   - 代码质量、工程化、文档清晰度、实用价值、社区活跃度、持续维护

3. **核心优势**（2-3条）

4. **关键风险**（2-3条）

5. **优化建议**（3-5条，按优先级排序，每条包含：建议、预期收益、实施难度）

请在分析最后以严格 JSON 格式输出最终报告（不要包含在 markdown 代码块中，直接输出纯文本 JSON）：

{
  "final_score": N,
  "level": "S/A/B/C/D",
  "level_desc": "卓越/优秀/良好/一般/较差",
  "radar": [
    {"dimension": "代码质量", "score": N},
    {"dimension": "工程化", "score": N},
    {"dimension": "文档清晰度", "score": N},
    {"dimension": "实用价值", "score": N},
    {"dimension": "社区活跃度", "score": N},
    {"dimension": "持续维护", "score": N}
  ],
  "strengths": ["…", "…"],
  "risks": ["…", "…"],
  "suggestions": [
    {"title": "…", "benefit": "…", "difficulty": "低/中/高"}
  ],
  "summary": "一段中文总结"
}

等级标准：
- S: 90-100 (卓越 — 行业标杆)
- A: 80-89 (优秀 — 值得使用和贡献)
- B: 65-79 (良好 — 可用，有提升空间)
- C: 50-64 (一般 — 基本可用，有较多问题)
- D: 0-49 (较差 — 不推荐生产使用)
"""


class ScoreJudge(BaseAgent):
    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6", base_url: str | None = None):
        super().__init__(
            name="总分裁判 Agent",
            system_prompt=SYSTEM_PROMPT,
            api_key=api_key,
            model=model,
            base_url=base_url,
        )
