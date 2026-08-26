# DataFlow Agent · 项目进化历史

> 从两个源项目中提炼工程经验，进化为一个「数据处理全流程 Agent」平台。
> 本文记录每个阶段的动机、借鉴来源、关键决策与踩过的坑。

---

## 一、起源：两个源项目

### deep_search_pro —— 多智能体搜索与报告生成系统

- **定位**：企业业务场景（空调/商品数据）的深度搜索 Agent——主 Agent 调度网络搜索、MySQL 问数、RAGFlow 知识库 3 个子 Agent 多源检索，聚合后生成 Markdown/PDF 报告
- **核心实现**：DeepAgents 层级 Agent（子 Agent 声明式 dict 注册）、asyncio 后台任务 + astream 流式、WebSocket 事件总线（`run_coroutine_threadsafe` 跨循环投递）、ContextVar 协程级隔离、路径穿越校验、RAGFlow 临时会话、Word COM 转 PDF
- **规模**：约 1,800 行 / 21 文件

### shopkeeper-agent —— 电商问数 Agent（NL2SQL）

- **定位**：电商数仓自然语言问数——12 节点 LangGraph 工作流（关键词抽取 → 三路并行混合召回 → SQL 生成 → EXPLAIN 校验 → 反思修正 → 执行），SSE 流式
- **核心实现**：LangGraph StateGraph + 条件边、Qdrant/ES/MySQL 三源混合检索、jieba 词性过滤、五层分层架构（Client Manager→Repository→Mapper→Service→节点）、依赖注入 + lifespan 统一启停、request_id 全链路日志
- **规模**：后端约 2,900 行 + 前端约 950 行

### 两个项目的互补性

| 维度 | deep_search_pro | shopkeeper-agent |
|---|---|---|
| 编排 | 多智能体自由调度 | 状态机强流程控制 |
| 数据源 | 网络/知识库/数据库 | 数据库（NL2SQL） |
| 异步 | ContextVar 隔离、跨循环投递 | 全异步连接池 |
| 前端 | WebSocket 可视化 | SSE 逐节点进度 |

---

## 二、v0.1 —— 从零搭建（复用两源项目经验）

**目标**：把数模经验（清洗/统计/建模/出图）产品化为"自动数据分析 Agent"。

- **工作流**：8 节点 LangGraph 状态机（load→profile→clean→analyze→model→visualize→insight→report）
- **从 deep_search_pro 继承**：ContextVar 协程级会话隔离、路径穿越防护、异步任务模式、Markdown→Word→PDF 报告管线
- **从 shopkeeper-agent 继承**：LangGraph 多阶段状态机、SSE 事件总线（node_start/step/node_end/done/error）、分层架构、request_id 全链路日志
- **踩坑**：
  - `list += str` 拆字符（chart_forecast 返回类型错误，图表路径变单字符）
  - LangGraph 节点返回值必须包含所有变更字段（steps 记录丢失）
  - pandas 3.0 字符串变 `str` dtype，`dtype == "object"` 判断失效（日期列转换静默失败）

## 三、v0.2 —— P0：指令驱动 + 持久化 + 大文件（从"工具"到"Agent"）

**动机**：固定流水线不智能；重启丢历史；大文件内存爆炸。

- **指令驱动规划**：LLM 解析指令+字段画像 → JSON 分析计划（goal/focus_columns/steps/modeling/insight），三重防线（JSON 提取→schema 校验→降级默认计划）
- **SQLite 持久化**：任务表 + result.json，历史可回看/复现
- **大文件采样**：超限随机采样（保留分布代表性）并标记
- **踩坑**：LangGraph checkpointer 在 Windows 上 AsyncSqliteSaver 死锁（aput 挂起 2 分钟）——果断弃用，改任务表方案（一次性流程用不到断点续跑）

## 四、v1.0 —— P1：数据库直连 + 多文件对比（数据分析能力扩展）

**动机**：业务数据不只在文件里。

- **NL2SQL**：meta 元数据 → LLM 生成 SELECT → **只读校验（补 shopkeeper 缺失的安全项）** + EXPLAIN 真实解析 → 重试一次 → dw 库执行进流水线
- **多文件对比**：join_config 驱动 pandas merge（主文件 + 关联键），merge 日志可追溯
- **安全沉淀**：`tests/test_read_only.py` 11 项用例——写操作拒绝、注释绕过、多语句注入、换行分隔注入（实测发现并修复了"注释+换行绕过开头检查"漏洞）

## 五、v2.0 —— P2：企业级（归因 + 容器化 + 多用户 + 队列）

**动机**：从"能跑"到"能部署给团队"。

- **异常自动归因**：原始数据 IQR 离群 + 末段突变检测 → LLM 业务归因（可选 RAGFlow 知识库检索）→ 写入报告
  - *踩坑*：清洗会把离群值 clip 掉导致检测不到 → 归因改用原始数据（put_raw/get_raw）
- **企业知识库（RAGFlow）**：正式客户端（datasets/retrieval + 自动选库）+ 知识库构建 CLI，服务不可达自动降级
- **容器化**：Dockerfile + docker-compose（healthy + 容器内连宿主机 MySQL 实测）
  - *踩坑*：requirements.txt 漏 asyncmy，容器构建后运行时才发现
- **多用户**：注册/登录（JWT + PBKDF2）+ 用户级隔离（任务表 user_id、目录 output/{user}/{sid}、接口按用户过滤、越权统一 404）
- **任务队列**：ARQ + Redis（任务入队、worker 消费、失败重试 3 次、并发 4），Redis 不可用自动降级直跑

---

## 六、最终架构（v2.0）

```
用户（登录 JWT）
  ├─ 上传文件（单/多文件 join）/ NL2SQL 数据库取数
  ↓
任务入队（Redis，可选）→ ARQ Worker
  ↓
LangGraph 10 节点：load → profile → plan(LLM) → clean → analyze
  → model(OLS/KMeans/ARIMA) → visualize(图+ECharts) → attribution(异常归因+知识库)
  → insight(LLM) → report(md/docx/pdf)
  ↓
SQLite 持久化（任务/用户/历史）+ Docker 部署
```

**代码规模**：45 个 Python 文件 / 约 2,700 行 + 前端单页 + 41 项测试用例

---

## 七、沉淀的方法论

1. **确定性分析 + LLM 增强**：统计/清洗全程序化，LLM 只做规划/解读/归因，无 Key 全流程可降级运行
2. **State 纯净**：DataFrame/连接对象不塞 LangGraph State（会话 store + runtime context）
3. **LLM 输出三重防线**：JSON 提取 → schema 校验 → 降级默认
4. **安全优先**：NL2SQL 只读白名单、路径穿越防护、用户数据隔离、SSE token 鉴权
5. **优雅降级**：RAGFlow 502、Redis 不可用、LLM 无 Key——全部降级不阻塞主流程
6. **可追溯**：步骤记录、join 日志、merge 日志、归因来源、request_id 全链路
