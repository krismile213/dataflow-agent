# 更新日志（Changelog）

> DataFlow Agent —— 数据处理全流程 Agent 的完整版本演进记录。
> 格式基于 Keep a Changelog；版本号语义化（SemVer）。
> 配套文档：`README.md`（使用）、`docs/UPGRADE_PLAN.md`（规划）、`docs/EVOLUTION.md`（进化史）、`docs/ISSUES.md`（问题与解决）。

---

## [2.0.1] - 2026-08-15 · 修复

### Fixed
- **修复登录按钮无反应**（前端 JS TDZ 崩溃）：`if (token) showApp()` 在 `const $` 定义之前执行，已登录用户 localStorage 有 token 时脚本抛 `ReferenceError` 整体中断，导致后续所有 `$` 调用（含登录 fetch）失效。修复：`$` 提至脚本顶部
- **修复静态资源缓存旧 JS**：为 `/`、`.js/.html/.css` 增加 `Cache-Control: no-cache` 中间件，避免浏览器拿到旧版前端

---

## [2.0.0] - 2026-08-15 · 企业级（P2）

### Added
- **异常自动归因**：工作流新增 attribution 节点（10 节点）——原始数据 IQR 离群 + 末段突变检测 → LLM 业务归因 → 写入 Markdown/Word/PDF 报告与前端归因卡片
- **企业知识库检索（RAGFlow）**：正式客户端（datasets 列表 / retrieval 检索 / `DATASET_ID` 留空自动取第一个库）+ 知识库构建 CLI（`scripts/ragflow_kb.py` list/create/upload），服务不可达自动降级纯 LLM
- **多用户认证**：`/api/auth/register|login|me`（JWT 24h + PBKDF2 密码哈希）、`get_current_user` 依赖注入
- **用户级数据隔离**：任务表 `user_id`（自动迁移）、目录 `output/{user_id}/{session_id}/`、历史/结果/文件接口按用户过滤、越权统一 404
- **Redis 任务队列**：ARQ Worker（并发 4 / 失败重试 3 / 超时 900s）+ 任务入队；Redis 不可用自动降级进程内直跑
- **前端登录页**：登录/注册卡片、token 存 localStorage、所有请求带 Authorization、SSE 经 `?token=` 鉴权、401 自动登出

### Changed
- 文件/历史目录结构从 `output/{session_id}/` 迁移为 `output/{user_id}/{session_id}/`
- `start.bat` 自动后台启动任务队列 Worker；docker-compose 增加 `dataflow-worker` 服务
- 依赖新增 `arq`、`redis`、`PyJWT`

### Fixed
- 修复 requirements.txt 遗漏 `asyncmy` 导致容器运行时缺包
- 修复 README 旧 `file=` 接口示例（接口已升级为 `files`）

### Security
- SSE 端点增加 token 鉴权（`?token=`）

---

## [1.0.0] - 2026-08-15 · 分析能力扩展（P1）

### Added
- **数据库直连 + NL2SQL**：meta 库表结构元数据 → LLM 生成 SELECT（约束 prompt + 失败带错误重试一次）→ **只读白名单校验 + EXPLAIN 真实解析** → dw 库执行 → 结果直接进入分析流水线；`/api/task` 支持 `db_question`、新增 `/api/task/db/test` 连通测试
- **多文件对比分析**：`/api/task` 支持多文件 + `join_config`（主文件 + 关联键 + join 方式），pandas merge 合并进流水线，merge 日志可追溯；前端多文件选择 + 关联键输入

### Changed
- `load` 节点支持三种数据源：文件 / 数据库（db）/ 多文件合并（multi）
- 依赖新增 `asyncmy`；`.env` 增加数据库配置（`DB_*`）

### Security
- **NL2SQL 只读强制校验**：`app/db/read_only.py` 拒绝写操作词、多语句、注释/换行绕过（11 项单测覆盖）——补上了 shopkeeper 源项目缺失的安全项

---

## [0.2.0] - 2026-08-14 · 智能核心（P0）

### Added
- **指令驱动规划**：工作流新增 plan 节点（9 节点）——LLM 解析「指令 + 字段画像」→ JSON 分析计划（goal / focus_columns / analysis_steps / modeling / insight），三重防线（JSON 提取 → schema 校验 → 降级默认全流程）
- **SQLite 任务持久化**：任务表（instruction/plan/status/产物路径）+ `output/{session_id}/result.json`；`GET /api/sessions` 历史列表与详情，**重启后历史可回看**
- **大文件随机采样**：超限自动随机采样（保留分布代表性）并标记 `sampled/original_rows`，报告与前端展示采样说明
- **PDF 报告导出**：reportlab 生成 `report.pdf`（自动注册中文字体，结构同 Markdown）
- **ECharts 交互图表**：后端产出 `chart_data` JSON（分布/相关性/趋势/分类），前端 4 类交互图（热力图/折线/条形可悬停缩放），保留 PNG 静态图
- **建模能力扩展**：KMeans 聚类（StandardScaler + 轮廓系数）+ ARIMA(1,1,1) 短期预测，自动纳入建模与三种格式报告

### Changed
- 工作流 8 → 9 节点；`.env` 增加 LLM 配置（OpenAI 兼容）；依赖新增 `reportlab`、`scikit-learn`、`mlxtend`、`pytest`

### Fixed
- 修复 `finish_task` SQL 绑定参数缺失 session_id
- 修复 pandas 3.0 字符串 `str` dtype 导致日期列转换静默失败（改用 `is_string_dtype`）
- 修复测试用户名残留冲突（改随机用户名幂等）
- 修复 IQR 测试断言过严（正态数据 0.7% 尾部误报）

---

## [0.1.0] - 2026-08-14 · 初始版本

### Added
- **8 节点 LangGraph 工作流**：load（Excel/CSV 解析，utf-8/gbk 编码探测）→ profile（字段类型识别/缺失统计）→ clean（去重/缺失插补/IQR 异常截断/日期转换）→ analyze（Spearman 相关/正态性检验/分类频数/时间聚合）→ model（OLS 趋势回归 + 3 期预测，条件边按需）→ visualize（matplotlib 中文出图）→ insight（LLM 解读，可选）→ report（Markdown/Word）
- **异步高并发服务端**：FastAPI + asyncio 后台任务 + astream 流式，SSE 实时推送（node_start/step/node_end/done/error）
- **ContextVar 协程级会话隔离**：session_id/session_dir 深层零传参，asyncio 并发不串台（借鉴 deep_search_pro）
- **路径安全**：下载/列表接口 `is_relative_to` 越界校验 + LLM 幻觉路径清洗（借鉴 deep_search_pro）
- **分层架构**：Client Manager → Repository → Service → 节点；request_id 全链路日志（借鉴 shopkeeper-agent）
- **零构建前端**：FastAPI 托管单页（上传/进度可视化/结果展示/图表预览），本地 echarts.min.js

### Changed
- 无（初始版本）

### Fixed
- 修复 `list += str` 把图表路径拆成单字符（chart_forecast 返回类型错误）
- 修复 LangGraph 节点返回值未包含 `steps` 导致步骤记录丢失
- 修复 `len(df.shape[1])` 类型错误
- 弃用 LangGraph SQLite checkpointer（Windows + aiosqlite 实测死锁），持久化改由任务表承载

---

## 版本关系速览

| 版本 | 主题 | 工作流节点 | 测试 |
|---|---|---|---|
| 0.1.0 | 基础流水线 | 8 | 3 |
| 0.2.0 | 指令驱动 + 持久化 + 大文件 + PDF/ECharts | 9 | 22 |
| 1.0.0 | NL2SQL + 多文件 | 10（含 attribution 前置） | 26 |
| 2.0.0 | 归因 + 知识库 + 容器化 + 多用户 + 队列 | 10 | 41 |
| 2.0.1 | 登录修复 | 10 | 41 |
