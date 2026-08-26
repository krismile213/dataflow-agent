# DataFlow Agent · 项目详细教程

> 面向面试官/读者的完整项目说明书：技术选型 → 技术实现 → 可实现功能 → 可扩展方向。
> 配套：`CHANGELOG.md`（版本日志）、`docs/EVOLUTION.md`（进化史）、`docs/ISSUES.md`（问题与解决）。

---

## 一、项目定位

**一句话**：上传 Excel/CSV 或数据库自然语言取数，自动完成"规划 → 探查 → 清洗 → 统计 → 建模 → 可视化 → 异常归因 → 报告生成"全流程的**多用户数据处理 Agent**。

**解决什么问题**：业务人员做一份数据分析报告，要跨 Excel、数据库、Python、画图、写文档多个工具反复切换。本项目把这条链路产品化成一个 Agent：用户只做"上传数据 + 一句话指令"，其余全部自动完成，且过程可追溯、可下载、可回看。

---

## 二、技术选型（为什么这么选）

| 组件 | 选型 | 理由 |
|---|---|---|
| **工作流编排** | LangGraph 1.x（StateGraph） | 多阶段有状态流水线，条件边/并行扇出；节点可单独调试替换；State 只存元数据 |
| **Agent 智能** | LLM 分角色接入（DeepSeek，OpenAI 兼容） | 规划/解读/归因/NL2SQL 四类任务；统一 `init_chat_model` + `temperature=0` 求稳 |
| **Web 服务** | FastAPI + SSE | 异步原生；SSE 比 WebSocket 更适合"服务端单向推送进度"，实现简单、自动重连、可过代理 |
| **数据存储** | SQLite（tasks.db） | 任务/用户/历史持久化，单文件零部署；MySQL 作为 NL2SQL 的数据源 |
| **向量检索** | RAGFlow（企业知识库） | 异常归因检索业务文档；`DATASET_ID` 留空自动取库 |
| **任务队列** | ARQ + Redis（可选） | 长任务可靠执行（重试 3 次/超时 900s/并发 4）；默认关闭走进程内直跑 |
| **可视化** | matplotlib（PNG）+ ECharts（交互） | 后端出图供下载，前端交互图供浏览，双通道 |
| **报告** | Markdown + python-docx + reportlab | 三种格式覆盖"可读/可编辑/可打印" |
| **安全** | JWT + PBKDF2、路径穿越校验、只读 SQL 白名单 | 多用户隔离、文件越界防护、NL2SQL 防写操作 |
| **部署** | Dockerfile + docker-compose（app + worker） | 一键部署，健康检查，卷持久化 |

**核心设计原则**：
1. **确定性分析 + LLM 增强**——统计/清洗/出图全程序化，LLM 只做"规划、解读、归因、SQL 生成"，无 Key 全流程可降级运行
2. **LLM 输出三重防线**——JSON 提取 → schema 校验 → 降级默认
3. **优雅降级**——RAGFlow 502、Redis 不可用、LLM 无 Key，全部降级不阻塞主流程

---

## 三、技术实现（分模块）

### 3.1 工作流（LangGraph 10 节点）

```
START → load → profile → plan(LLM) → clean → analyze
      →[条件边]→ model(OLS/KMeans/ARIMA) → visualize
      → attribution(异常归因) → insight(LLM) → report → END
```

- `load`：文件（xlsx/csv，大文件流式+采样）/ NL2SQL 数据库 / 多文件 join 三种数据源
- `plan`：LLM 读字段画像+指令 → JSON 计划（goal/focus_columns/steps/modeling/insight），动态决定后续节点行为
- `analyze`：Spearman 相关、D'Agostino 正态性检验、分类 TopN、时间趋势聚合
- `model`：OLS 趋势回归+3 期预测、KMeans 聚类（大数据轮廓系数采样）、ARIMA(1,1,1)（限 120 点/25 迭代防卡）
- `attribution`：原始数据 IQR 离群+末段突变检测 → RAGFlow 知识库检索 → LLM 业务归因

**关键工程细节**：
- DataFrame 不塞 State（存会话级 store + ContextVar 隔离），State 只存元数据
- 节点返回值必须包含变更字段（LangGraph 状态合并以返回值+reducer 为准）
- request_id ContextVar 全链路日志

### 3.2 多用户认证与隔离

- JWT（PyJWT，24h 过期）+ PBKDF2 密码哈希（标准库实现，无编译依赖）
- 任务表 `user_id` 归属；目录 `output/{user_id}/{YYYYMMDD}/{session_id}`
- 历史/结果/文件接口按用户过滤，越权统一 404（不泄露存在性）
- 浏览器原生请求（img/a/EventSource）无 Header → 认证依赖支持 `?token=` 二选一

### 3.3 NL2SQL（数据库直连）

- meta 库元数据（表/字段/指标口径）→ LLM 生成 SELECT → **只读白名单 + EXPLAIN 真实解析** → 失败带错误重试一次 → dw 库执行
- 安全：拒写操作词、多语句、注释/换行注入绕过（11 项单测）

### 3.4 大数据处理

- xlsx >15MB 用 openpyxl `read_only` 流式解析（内存友好）
- CSV 超限先数行再随机采样行号读取
- 分析行数上限 300,000，超限自动采样并标注原始行数
- silhouette_score O(n²) → >2 万行自动 `sample_size=5000`
- **实测**：87.85 万行 xlsx 全链路 ~60s

### 3.5 任务队列（可选）

- `QUEUE_ENABLED=true` 时任务入 Redis（ARQ），worker 独立进程消费
- 默认关闭：进程内直跑（SSE 事件同进程实时）
- 前端轮询兜底（每 3s 查结果），解决跨进程事件丢失

---

## 四、可实现功能（已验证）

| 功能 | 说明 | 实测 |
|---|---|---|
| 文件分析 | 上传 xlsx/csv 全流程出报告 | ✅ 87 万行 60s |
| NL2SQL 取数 | "统计华北销售总额"→SQL→报告 | ✅ 返回 41099.5 |
| 多文件对比 | 2023 vs 2024 按品类 join 分析 | ✅ 双文件合并出报告 |
| 指令驱动规划 | LLM 按指令裁剪分析步骤 | ✅ 计划写入报告 |
| 异常自动归因 | 突变检测+知识库/LLM 归因 | ✅ 末值 +62.6% 归因 |
| 多用户隔离 | 注册/登录/数据隔离 | ✅ 越权 404 |
| 报告三格式 | md/docx/pdf + ECharts 交互图 | ✅ |
| 历史回看 | SQLite 持久化，重启可查 | ✅ |
| 容器部署 | docker compose 一键起 | ✅ healthy |
| 大数据 | 流式读取+采样+防 O(n²) | ✅ ~60s |

---

## 五、可扩展方向

1. **队列实时进度**：Worker 进度事件经 Redis 广播（pub/sub）到 uvicorn 再推 SSE（当前轮询兜底）
2. **账号进 MySQL**：多实例共享用户表（当前 SQLite 单机）
3. **指令驱动的动态构图**：从"计划参数化固定图"升级为"按计划动态组装节点子图"
4. **更多数据源**：PostgreSQL/ClickHouse、对象存储、API 定时拉取
5. **多智能体拆分**：清洗/建模/报告拆子 Agent（DeepAgents），归因接入联网搜索（Tavily）
6. **监控看板**：任务队列长度、节点耗时分布、失败率统计
7. **前端增强**：数据预览表格、清洗前后对比、图表拖拽编排
8. **自动归因增强**：异常触发联网搜索（Tavily API Key 配置后即用）

---

## 六、快速上手

```bash
cd dataflow-agent
pip install -r requirements.txt
# 配置 .env（LLM_API_KEY / DB_* / RAGFLOW_* 可选）
双击 start.bat  # 或 uvicorn main:app --port 8123
# 浏览器 http://127.0.0.1:8123 注册登录 → 上传数据 → 开始分析

python -m pytest tests/ -v   # 41 项测试
docker compose up -d --build # 容器化部署
```
