# DataFlow Agent v2.0 升级计划

> 目标：把固定 8 节点流水线升级为「**规划 - 执行**」双阶段 Agent，并补齐平台化能力。
> 分期：P0（v2.0 核心）→ P1（分析能力扩展）→ P2（平台化）。每期独立可验证。
> 环境前提（已确认）：LLM API Key 可用、MySQL 可用、Docker 可用、RAGFlow 可用。

---

## 一、目标架构（v2.0）

```
用户输入：文件（单/多）/ 数据库连接 + 自然语言指令
    │
    ▼
① 数据接入   file loader（多文件） / db connector（NL2SQL）      [P1]
    │
    ▼
② 数据探查   profile（确定性）→ 输出字段画像
    │
    ▼
③ 规划器     LLM 解析指令 + 字段画像 → 结构化 Plan                [P0]
    │            {analysis_steps[], focus_columns[], modeling, insight}
    │            └ 无 Key / 解析失败 → 降级为默认计划（现有全流程）
    ▼
④ 执行器     LangGraph 按 Plan 动态路由（参数化节点）
    │          clean → analyze → model → visualize
    │          └ 归因子 Agent：异常/突变 → RAGFlow 知识库 / Tavily 检索归因  [P2]
    ▼
⑤ 报告       md / docx / pdf + 交互图表（现有管线，按 Plan 裁剪）
    │
    ▼
⑥ 持久化     SQLite：任务表 + checkpoint，历史可回看/复现          [P0]
    │
    ▼
⑦ 平台化     任务队列 + 多用户 + 容器化                          [P2]
```

**关键设计原则**（沿用本项目已有约定）：
- 确定性分析（统计/清洗/出图）全程序化，LLM 只负责「理解指令、编排计划、解读结论」
- LangGraph State 只存元数据，DataFrame 走会话级 store
- LLM 输出必须 JSON 解析 + 校验 + 降级，绝不因模型输出异常阻塞主流程

---

## 二、三期任务分解与验收

### P0 — v2.0 核心（指令驱动 + 持久化 + 大文件）

| # | 任务 | 实现要点 | 验收标准 |
|---|---|---|---|
| P0.1 | **会话持久化** | SQLite 任务表（session_id/instruction/plan/status/时间/产物路径）+ result.json 落盘；`GET /api/sessions` 历史列表。~~LangGraph checkpointer~~（AsyncSqliteSaver 在 Windows+aiosqlite 下实测死锁，当前一次性流程用不到断点续跑，故以任务表方案承载历史回看；如需断点续跑后续换 Postgres checkpointer） | 重启服务后历史任务可回看、结果可复现 |
| P0.2 | **指令驱动规划** | `prompts/planner.prompt`：LLM 基于字段画像+指令输出 JSON Plan；`planner.py` 解析+校验+降级；graph 增加 plan 节点，analyze/model/visualize 按 Plan 参数化（选列、选步骤） | 指令「分析销量最高的 3 个品类并预测下周」自动生成对应计划与报告；无 Key 时退回现有全流程 |
| P0.3 | **大文件处理** | 采样策略（head/random/分块统计）+ 大文件探查（chunksize 读 shape/类型） | 10M 行 CSV 可完成分析（采样模式），前端标注采样信息 |

### P1 — 分析能力扩展

| # | 任务 | 实现要点 | 验收标准 |
|---|---|---|---|
| P1.1 | **数据库直连 + NL2SQL** | asyncmy 连接池（借鉴 shopkeeper）+ 表结构元数据 → LLM 生成 SQL → **只读校验（SELECT 白名单 + EXPLAIN）** → 执行 → 结果进流水线；`.env` 数据库配置 + `POST /api/db/test` | 连接 MySQL 后用自然语言取数 → 全流程分析出报告；非 SELECT 语句被拒绝 |
| P1.2 | **多文件对比分析** | 多文件上传 + 指定主表/join 键 → 跨表 merge 后进入流水线；前端文件列表与 join 设置 | 两个文件（如 2023 vs 2024 销量）join 后对比分析 |

### P2 — 平台化

| # | 任务 | 实现要点 | 验收标准 |
|---|---|---|---|
| P2.1 | **多智能体 + 企业知识库** | 拆子 Agent（声明式注册，借鉴 deep_search_pro）：归因检索 Agent（RAGFlow）/ 联网检索 Agent（Tavily） | 异常/趋势突变自动触发归因，报告含业务归因段落 |
| P2.2 | **异常自动归因** | analyze/model 节点检测异常值/突变 → 归因 Agent 检索 → 报告引用 | 输入含异常数据时自动给出归因解释 |
| P2.3 | **任务队列 + 多用户** | ARQ + Redis 异步任务与重试；登录认证；session 归属 user_id，目录级数据隔离 | 多用户并发任务互不可见；长任务可靠执行 |
| P2.4 | **容器化部署** | Dockerfile + docker-compose（app + MySQL + Redis，RAGFlow 可选） | `docker compose up` 一键启动 |

---

## 三、安全设计（随各期落地，强制项）

| 风险 | 缓解措施 | 期 |
|---|---|---|
| NL2SQL 写库/删库 | **只读限制**：仅允许 SELECT；EXPLAIN 校验 + 语句前缀白名单；建议连接只读账号 | P1 |
| 路径穿越（多用户后放大） | 现有 `is_relative_to` 校验 + 会话目录归属 user_id，跨用户访问返回 404 | P0/P2 |
| LLM 注入（指令/知识库内容） | LLM 输出仅作「计划/文案」，不直接进文件系统/数据库路径；提示词强约束 JSON 格式 | P0 |
| API 越权 | 登录 + JWT/会话 token；sessions 接口按用户过滤 | P2 |
| 密钥泄露 | `.env` 不入库；容器化后经环境变量注入；RAGFlow/DB 密码最小权限 | 全期 |
| 大文件内存 OOM | 采样 + 分块读取 + 行数上限提示 | P0 |

---

## 四、依赖关系与风险

```
P0.1 持久化 ──┐
P0.2 指令规划 ─┼─→ P1.1 NL2SQL（依赖 LLM+MySQL）
P0.3 大文件 ──┤     P1.2 多文件（依赖前端上传改造）
              └─→ P2.1/2.2 多智能体+归因（依赖 LLM+Tavily+RAGFlow）
                    P2.3 队列多用户（依赖 Redis）
                    P2.4 容器化（依赖 Docker）
```

**主要风险**：
1. **LLM 输出不稳定** → planner 三重防线：JSON 解析重试 → schema 校验 → 默认计划降级
2. **NL2SQL 语义复杂** → 复用 shopkeeper 的「表结构元数据 → 三阶段」经验，但补上它缺失的只读校验
3. **RAGFlow 检索质量** → 归因结果仅作参考段落，不覆盖确定性统计结论
4. **多用户改造牵动 ContextVar** → 在 session 维度之上加 user_id 维度，接口层注入

---

## 五、每期交付物

- P0：SQLite 持久化 + 规划器 + 大文件采样，前端历史回看 + 计划可视化；冒烟测试 + HTTP 实测
- P1：MySQL 连接配置 + NL2SQL 模块（含只读校验单测）+ 多文件 join；前端数据源选择
- P2：子 Agent 注册 + 归因链路 + 认证与队列 + docker-compose；全链路安全审查

> 计划按此执行，每期完成即验证并同步更新 README 与《项目经历》。
