# 🏥 GitHub 仓库体检工具

多 Agent 协作的 GitHub 仓库分析工具 — 输入一个公开仓库 URL，系统通过 3 个 AI Agent 协作，输出一份结构化的"体检报告"。

## 🏗 架构

```
用户输入 URL → 后端获取 GitHub 数据 → Agent A (代码审计)  ─┐
                                  → Agent B (产品价值)  ─┤ 并行
                                                        ↓
                                          Agent C (总分裁判) → 最终报告
```

- **Agent A — 代码审计**：评估目录结构、构建配置、代码质量信号、工程化程度
- **Agent B — 产品价值**：评估 README 质量、实用价值、开源活跃度、社区健康度
- **Agent C — 总分裁判**：综合 A/B 报告，输出 0-100 评分 + 雷达图 + 优化建议

## 📁 项目结构

```
repo-health-checker/
├── backend/
│   ├── main.py              # FastAPI 入口，SSE 端点
│   ├── github_client.py     # GitHub REST API 封装
│   ├── orchestrator.py      # Agent 编排器（并行调度）
│   ├── requirements.txt
│   ├── .env.example
│   └── agents/
│       ├── __init__.py
│       ├── base.py          # Agent 基类（Anthropic SDK 流式调用）
│       ├── code_auditor.py  # Agent A
│       ├── product_evaluator.py # Agent B
│       └── score_judge.py   # Agent C
└── frontend/
    ├── index.html           # 主页面
    ├── style.css            # 样式（GitHub 暗色主题）
    └── app.js               # SSE 流式接收 & 报告渲染
```

## 🚀 快速启动

### 1. 配置环境变量

```bash
cd backend
cp .env.example .env
# 编辑 .env，填入你的 API Key
```

需要的环境变量：
- `ANTHROPIC_API_KEY` — 必需，用于调用 Claude API
- `GITHUB_TOKEN` — 可选，提高 GitHub API 限速（未认证 60次/小时，认证后 5000次/小时）

### 2. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 3. 启动后端

```bash
cd backend
python main.py
# 服务运行在 http://localhost:8000
```

### 4. 打开前端

直接用浏览器打开 `frontend/index.html`，或使用任意静态文件服务器：

```bash
cd frontend
python -m http.server 3000
# 访问 http://localhost:3000
```

## 📊 报告示例

最终报告包含：
- **总分**（0-100）及等级（S/A/B/C/D）
- **雷达图**：代码质量、工程化、文档清晰度、实用价值、社区活跃度、持续维护
- **核心优势**（2-3 条）
- **关键风险**（2-3 条）
- **优化建议**（3-5 条，含预期收益和实施难度）

## 🛠 技术栈

| 层 | 技术 |
|---|---|
| 前端 | HTML5 + CSS3 + Vanilla JS (SSE) |
| 后端 | Python FastAPI + SSE |
| AI | Anthropic Claude API（流式调用） |
| 数据 | GitHub REST API |
