# DataFlow Agent — 数据处理全流程 Agent

> 上传 Excel/CSV + 自然语言指令 → 自动完成 **规划 → 探查 → 清洗 → 统计分析 → 建模预测 → 可视化出图 → 生成报告**，全程 SSE 实时推送执行进度，任务历史持久化可回看。

基于 LangGraph 多阶段工作流构建，结合 deep_search_pro 与 shopkeeper-agent 的工程经验重构，支持**多用户登录隔离**与 **Redis 任务队列**（可选，企业级）。

---

## 目录

- [功能特性](#功能特性)
- [工作流架构](#工作流架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [Docker 部署](#docker-部署)
- [API 概览](#api-概览)
- [项目结构](#项目结构)
- [测试](#测试)

---

## 功能特性

- **全流程自动化**：数据读取 → 探查 → 清洗 → 统计 → 建模 → 可视化 → 报告，一键完成
- **自然语言驱动**：LLM 解析分析指令，自动生成执行计划；无 API Key 时降级为默认全流程
- **SSE 实时进度**：10 个节点的执行状态实时推送到前端
- **多格式报告**：支持 Markdown / Word / PDF 三种格式，内嵌图表
- **多数据源**：Excel/CSV 文件上传 + MySQL 数据库 NL2SQL 直连
- **多文件对比**：支持多表 join 后联合分析（如年度对比）
- **多用户隔离**：JWT 认证 + PBKDF2 密码哈希，任务/历史/文件按用户隔离
- **任务队列**：Redis + ARQ Worker，支持异步任务调度；不可用时优雅降级
- **异常归因**：IQR 离群检测 + 时间突变检测，可选 RAGFlow 知识库检索辅助 LLM 归因
- **确定性分析 + LLM 增强**：统计/清洗全部程序计算，LLM 仅做可选解读，无 Key 也能完整跑通

---

## 工作流架构

基于 LangGraph 的 10 节点有向图：

```
START → load(数据读取) → profile(数据探查) → plan(指令驱动规划)
     → clean(数据清洗) →[条件边]→ analyze(统计分析) → model(趋势建模)
     → visualize(可视化出图) → attribution(异常归因) → insight(LLM解读, 可选)
     → report(报告生成) → END
```

| 节点 | 能力 | 关键实现 |
|---|---|---|
| **load** | 文件/数据库取数，编码探测 + 大文件随机采样 | `app/utils/file_reader.py`、`app/db/nl2sql.py` |
| **profile** | 字段类型识别、缺失/唯一值统计、describe | `app/analysis/profiling.py` |
| **plan** | LLM 解析指令+字段画像 → JSON 执行计划 | `app/agent/planner.py` |
| **clean** | 去重、缺失插补、IQR 异常值截断、日期转换 | `app/analysis/cleaning.py` |
| **analyze** | 相关性、正态性检验、分类 TopN、时间趋势聚合 | `app/analysis/statistics.py` |
| **model** | OLS 趋势回归、KMeans 聚类、ARIMA 预测 | `app/analysis/modeling.py` |
| **visualize** | matplotlib PNG + ECharts 交互图数据 | `app/viz/charting.py` |
| **attribution** | 异常检测 + LLM 业务归因（可选 RAGFlow） | `app/analysis/anomaly.py` |
| **insight** | LLM 对统计结果写业务解读（可选） | `app/agent/nodes.py` |
| **report** | Markdown / Word / PDF 报告生成 | `app/report/*` |

### 关键设计

- **LangGraph State 只存元数据**：DataFrame 存于会话级 `DataFrameStore`，避免大对象进图状态
- **ContextVar 协程级隔离**：session_id 经 ContextVar 传递，asyncio 并发不串台
- **路径安全**：所有产物落在 `output/{session_id}/`，下载接口校验路径穿越
- **事件总线**：session_id → asyncio.Queue，实时推送 `node_start/step/node_end/done/error` 五类事件

---

## 技术栈

| 类别 | 技术 |
|---|---|
| **Web 框架** | FastAPI + Uvicorn |
| **Agent 工作流** | LangGraph + LangChain |
| **数据处理** | Pandas + NumPy + SciPy + StatsModels |
| **机器学习** | scikit-learn + mlxtend |
| **可视化** | Matplotlib + ECharts |
| **报告生成** | python-docx + ReportLab |
| **数据库** | MySQL (asyncmy) + NL2SQL |
| **任务队列** | Redis + ARQ |
| **认证** | JWT (PyJWT) + PBKDF2 |
| **容器化** | Docker + Docker Compose |
| **日志** | Loguru |

---

## 快速开始

### 环境要求

- Python 3.11+
- （可选）MySQL 5.7+ / 8.0 — 用于 NL2SQL 数据库直连
- （可选）Redis 6+ — 用于任务队列
- （可选）LLM API Key — 用于智能规划与解读（OpenAI 兼容协议）

### 方式一：一键启动（推荐）

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务（绑定 127.0.0.1，3 秒后自动打开浏览器）
python main.py
```

或双击 `start.bat`（Windows），等价于 `python main.py`。

启动后访问 **http://127.0.0.1:8123**：

1. 注册/登录账号
2. 上传 Excel/CSV 文件（或填写 NL2SQL 查询）
3. 填写分析指令（如「分析各品类销量趋势与损耗情况」）
4. 点击「开始分析」，实时查看 10 个节点执行进度
5. 查看建模结果、图表预览，下载 Markdown / Word / PDF 报告

> MySQL 不可达时自动降级为「文件分析模式」（NL2SQL 不可用，其余功能正常）。
> Redis 不可用时任务直接进程内执行，不影响使用。

### 方式二：Uvicorn 命令行

```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8123
```

---

## 配置说明

复制 `.env.example` 为 `.env`，按需填写：

```bash
# ===== LLM 配置（OpenAI 兼容协议，可选）=====
# 不配置时：规划器/解读/归因/NL2SQL 全部降级为确定性分析
LLM_API_KEY=sk-xxxxxxxx
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat

# ===== 数据库（可选，用于 NL2SQL）=====
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_META_NAME=meta
DB_DW_NAME=dw

# ===== 企业知识库（可选，异常归因检索）=====
RAGFLOW_HOST=http://your-ragflow-host
RAGFLOW_API_KEY=ragflow-xxxx
RAGFLOW_DATASET_ID=

# ===== 任务队列（可选）=====
QUEUE_ENABLED=false
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
```

### LLM 配置说明

支持任意 OpenAI 兼容协议的 LLM 服务（DeepSeek、OpenAI、通义千问、Ollama 等）。未配置时系统自动降级为确定性分析模式，仍可完整运行全流程。

### NL2SQL 安全机制

数据库查询仅放行只读 SELECT：
- 白名单校验（拒写操作/多语句/注释绕过）
- EXPLAIN 真实解析验证
- 失败带错误重试一次
- 详见 `tests/test_read_only.py`（11 项用例）

---

## Docker 部署

### 一键启动

```bash
# 构建并启动（app + worker 两个服务）
docker compose up -d --build

# 查看日志
docker compose logs -f

# 访问
# http://127.0.0.1:8123
```

### 部署说明

- **镜像**：基于 `python:3.14-slim`，多阶段构建，含 HEALTHCHECK 健康检查
- **服务**：`dataflow-agent`（Web 服务）+ `dataflow-worker`（任务队列 Worker）
- **网络**：容器内 `DB_HOST` / `REDIS_HOST` 自动指向 `host.docker.internal`（访问宿主机服务）
- **持久化**：`./output` 和 `./upload` 目录挂载到容器，任务产物和上传文件持久保存
- **自动重启**：`restart: unless-stopped`

### 独立 MySQL + Redis（推荐生产环境）

如需容器化运行 MySQL 和 Redis，可在 `docker-compose.yml` 中添加对应服务，并将 `DB_HOST` / `REDIS_HOST` 改为服务名。

---

## API 概览

### 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` | 注册，返回 JWT |
| POST | `/api/auth/login` | 登录，返回 JWT |
| GET | `/api/auth/me` | 当前用户信息 |

### 任务

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/task` | 创建分析任务（上传文件或 NL2SQL + 指令） |
| POST | `/api/task/db/test` | 数据库连通性测试 |
| GET | `/api/task/{sid}/stream` | SSE 实时进度 |
| GET | `/api/task/{sid}/result` | 分析结果 |
| GET | `/api/task/{sid}/files/{rel}` | 下载报告/图表 |

### 历史

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/sessions` | 历史任务列表 |
| GET | `/api/sessions/{sid}` | 历史任务详情 |

### 示例

```bash
# 单文件分析
curl -X POST http://127.0.0.1:8123/api/task \
  -F "files=@data.csv" \
  -F "instruction=分析各品类销量趋势" \
  -F "needs_modeling=true"

# NL2SQL 数据库直连
curl -X POST http://127.0.0.1:8123/api/task \
  -F "db_question=统计华北地区的销售总额按月分组"

# 多文件对比分析
curl -X POST http://127.0.0.1:8123/api/task \
  -F "files=@sales_2023.csv" -F "files=@sales_2024.csv" \
  -F 'join_config={"main_index":0,"joins":[{"file_index":1,"left_key":"品类","right_key":"品类","how":"inner"}]}'

# SSE 实时进度
curl -N "http://127.0.0.1:8123/api/task/{session_id}/stream?token=xxx"
```

---

## 项目结构

```
dataflow-agent/
├── main.py                 # FastAPI 入口（CORS + 路由 + 前端静态托管 + lifespan）
├── requirements.txt        # Python 依赖
├── Dockerfile              # 容器镜像构建
├── docker-compose.yml      # 一键部署（app + worker）
├── start.bat               # Windows 一键启动脚本
├── .env.example            # 环境变量模板
├── .gitignore
├── CHANGELOG.md            # 版本更新日志
├── frontend/
│   └── index.html          # Web 前端（零构建单页：上传 + SSE 进度 + 结果展示）
├── app/
│   ├── core/               # 配置、日志、ContextVar 上下文
│   ├── utils/              # 文件解析、路径安全
│   ├── data/               # DataFrame 会话存储
│   ├── analysis/           # 探查/清洗/统计/建模（确定性分析）
│   ├── viz/                # matplotlib 出图 + ECharts 数据
│   ├── report/             # Markdown/Word/PDF 报告生成
│   ├── agent/              # LangGraph State + 节点 + 图 + 规划器
│   ├── services/           # 任务编排 + SSE 事件总线
│   ├── api/                # lifespan + 路由（auth/task/stream/session）
│   ├── auth/               # JWT 认证 + 密码哈希
│   ├── db/                 # MySQL 连接 + NL2SQL
│   ├── queue/              # ARQ 任务队列 Worker
│   └── ragflow/            # RAGFlow 知识库客户端
├── scripts/                # 工具脚本（RAGFlow 知识库管理等）
├── docs/                   # 项目文档（进化历史、问题记录、升级计划）
└── tests/                  # 单元测试 + 冒烟测试 + 样例数据
```

---

## 测试

```bash
# 运行全部测试（41+ 项）
python -m pytest tests/ -v

# 端到端冒烟测试（脏数据 CSV → 全流程 → 校验产物）
python tests/smoke_test.py

# 真实链路验证
python tests/verify_llm.py        # LLM 链路
python tests/verify_db.py         # MySQL 链路
python tests/verify_nl2sql.py     # NL2SQL 链路
python tests/verify_attribution_api.py   # 归因 HTTP 全链路
python tests/verify_multifile_api.py     # 多文件 HTTP 全链路
```

测试覆盖：端到端流程、持久化、Sessions API、认证/隔离、规划器、只读 SQL 校验、异常检测、多文件 join、RAGFlow 客户端等。

---

## 文档

- `CHANGELOG.md` — 版本更新日志
- `docs/EVOLUTION.md` — 项目完整进化历史
- `docs/ISSUES.md` — 开发全周期问题与解决记录（含运维速查）
- `docs/UPGRADE_PLAN.md` — P2 升级规划

---

## License

MIT
