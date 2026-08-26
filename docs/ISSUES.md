# DataFlow Agent · 问题与解决记录（开发全周期）

> 按类别归档开发以来遇到的所有问题：现象 → 根因 → 解决方式 → 涉及模块。
> 本文档与 `docs/EVOLUTION.md`（进化历史）互补：一个讲"怎么改"，一个讲"为什么踩坑/怎么排"。

---

## 一、环境与部署类

### 1. `.venv` 缺依赖导致服务启动即崩
- **现象**：双击 `start.bat` 后服务起不来，页面"连普通数据都过不了"；报 `ModuleNotFoundError: No module named 'uvicorn' / 'reportlab'`
- **根因**：开发依赖装在了系统 Python（C:\Python314），PyCharm 用的 `.venv`（D:\桌面\project\.venv）从未同步；新功能引入的包（reportlab/scikit-learn/mlxtend）只装了一个环境
- **解决**：给 `.venv` 补装全部 `requirements.txt` 依赖，并验证 `from app.report import pdf_builder` 可导入
- **涉及**：环境管理、`requirements.txt`

### 2. `requirements.txt` 漏包，容器构建后才发现
- **现象**：Docker 容器启动失败，日志 `ModuleNotFoundError: No module named 'asyncmy'`
- **根因**：P1.1 开发时 asyncmy 是手动 pip 安装的，没写进 requirements.txt；本地能跑、容器构建用 requirements.txt 就缺
- **解决**：补入 `asyncmy>=0.2.11`（后并入 arq/redis/pyjwt），重新 `docker compose build`
- **教训**：**依赖必须进 requirements.txt**，容器化是依赖清单的"验收测试"

### 3. 端口被旧/重复进程占用 → 页面卡死无响应（本次事故）
- **现象**：页面"卡死、重进没反应、登录不了"；`curl http://127.0.0.1:8123` 无响应
- **根因**：多次启动 `start.bat` 产生 **4 个残留进程**（2 个 uvicorn + 2 个 arq worker）——新的 uvicorn 绑不上 8123（半死进程占着），浏览器访问的其实是僵尸服务；worker 重复消费队列
- **解决**：
  1. 任务管理器/命令行清理全部 `python.exe`（uvicorn/arq 相关）
  2. 确认端口释放（`Get-NetTCPConnection -LocalPort 8123`）
  3. 单实例重启 → 恢复正常（用户数据在 SQLite 中完好，登录成功）
- **预防**：start.bat 启动前先杀同端口旧进程；或前端在 fetch 失败时提示"服务未启动/端口被占"
- **涉及**：进程管理、`start.bat`、端口 8123

### 4. `start.bat` 中文乱码把命令拆断
- **现象**：双击报 `'" set "PY' 不是内部或外部命令`、`'taFlow' 不是内部或外部命令`
- **根因**：bat 文件 UTF-8 中文在 cmd 默认 GBK 代码页下解析成乱码字节，破坏了命令结构
- **解决**：bat 内容改为**纯 ASCII（英文）**，任何代码页安全
- **涉及**：`start.bat`

### 5. LangGraph AsyncSqliteSaver 在 Windows 上死锁
- **现象**：`aput` 调用挂起 2 分钟无响应
- **根因**：aiosqlite 在 Windows + Python 3.14 的兼容问题，异步 checkpointer 写操作阻塞
- **解决**：弃用 LangGraph checkpointer，任务持久化改由 **SQLite 任务表（tasks.db）+ result.json** 承担（当前一次性全流程用不到断点续跑）；如需断点续跑后续换 Postgres checkpointer
- **涉及**：`app/agent/graph.py`、`app/data/task_store.py`

---

## 二、代码逻辑类（Bug）

### 6. `list += str` 把图表路径拆成单字符
- **现象**：`chart_paths` 里出现 `'c','h','a','r','t','s','D:/'`，报告图片加载失败
- **根因**：`chart_forecast` 返回 `str` 而非 `list`，`paths += "charts/forecast.png"` 等价于 `extend(str)` 拆成字符；`chart_categories` 里 `paths.extend(_save(...))` 同样中招
- **解决**：统一返回 `[str]` / 用 `paths.append(...)`
- **涉及**：`app/viz/charting.py`

### 7. LangGraph 节点修改 state 但不返回 → 步骤记录丢失
- **现象**：报告"执行步骤 0 条"
- **根因**：`_record_step` 只改了传入的 state 对象，节点返回值里没有 `steps`——LangGraph 状态合并以**节点返回值**为准，内部修改不生效
- **解决**：`_record_step` 返回新列表，每个节点 `return {"...": ..., "steps": steps}`
- **涉及**：`app/agent/nodes.py`

### 8. SQL UPDATE 绑定参数少一个
- **现象**：`sqlite3.ProgrammingError: Incorrect number of bindings supplied. The current statement uses 7, and there are 6 supplied`
- **根因**：`finish_task` 的 UPDATE 语句有 7 个占位符（含 `WHERE session_id=?`），但传入元组漏了 session_id
- **解决**：补上 session_id 参数
- **涉及**：`app/data/task_store.py`

### 9. pandas 3.0 字符串 dtype 变化导致日期列转换静默失败
- **现象**：时间趋势/趋势图丢失（`trend is None`）
- **根因**：pandas 3.0 默认字符串是 `str` dtype（不再是 `object`），`df[col].dtype == "object"` 恒为 False，日期转换被跳过
- **解决**：改用 `pd.api.types.is_string_dtype(df[col])`；`select_dtypes(include=["object","string"])`
- **涉及**：`app/analysis/cleaning.py`、`statistics.py`

### 10. NL2SQL 里 `asyncio.run` 在运行中的事件循环报错
- **现象**：`RuntimeError: cannot be called from a running event loop`
- **根因**：`_validate` 里用 `asyncio.run(explain(...))`，但 generate_sql 本身在 asyncio 流程中执行
- **解决**：generate_sql/_validate 全部改 async，直接 `await connector.explain(...)`；LLM 调用用 `await llm.ainvoke`
- **涉及**：`app/db/nl2sql.py`

### 11. 只读校验的"注释+换行"绕过漏洞
- **现象**：`SELECT 1 -- comment\nDROP TABLE x` 未被拦截（写操作在第二行，开头检查只看第一行）
- **根因**：校验只匹配语句开头，`DROP` 被换行分隔到中间位置
- **解决**：剥离注释后**合并所有空白（含换行）**，再对全文本扫描写操作词（`\b(insert|update|...)\b`）
- **涉及**：`app/db/read_only.py`（安全强制项，11 项单测覆盖）

### 12. 归因检测不到被清洗截断的异常
- **现象**：数据末段突增（100→420），归因却报"无异常"
- **根因**：清洗阶段 IQR 把离群值 clip 到边界，归因在**清洗后**数据上检测自然看不到原始异常
- **解决**：DataFrameStore 增加原始数据存储（`put_raw/get_raw`），归因用**清洗前**数据检测
- **涉及**：`app/data/dataframe_store.py`、`app/agent/nodes.py`

### 13. 测试断言与统计现实不符
- **现象**：`test_no_anomaly_when_clean` 失败（正态数据报 4 个离群）
- **根因**：IQR 法对正态数据本身有约 0.7% 尾部误报率，seed 效应导致样本偶尔出现少量"离群"
- **解决**：断言放宽（极端值必中 + 下限断言）；无异常用例改用 IQR=0 的等差序列
- **涉及**：`tests/test_anomaly.py`

### 14. 测试用户名残留冲突
- **现象**：重复跑 pytest 时 `409 用户名已存在`（alice/apitest 等）
- **根因**：用户表持久化在 SQLite，测试用户名固定，二次运行冲突
- **解决**：测试用随机用户名（`uuid4().hex` 后缀），保证幂等
- **涉及**：`tests/test_auth.py`、`tests/test_e2e.py`

### 15. README 示例接口字段过时
- **现象**：照抄 README 的 curl 用 `-F "file=@..."` 报 422
- **根因**：接口从单文件 `file` 升级为多文件 `files` 后，README 示例未同步
- **解决**：更新为 `files` / `db_question` / `join_config` 三种正确示例
- **涉及**：`README.md`

---

## 三、外部依赖/服务降级类

### 16. RAGFlow 服务 502 不可达
- **现象**：`/api/v1/datasets` 返回 502，知识库检索失败
- **根因**：远程 RAGFlow 服务端未启动/网关异常（`http://43.137.12.90`）
- **解决**：客户端全部异常吞掉返回空 + `DATASET_ID` 留空自动取第一个库；归因自动降级纯 LLM；服务恢复后 `scripts/ragflow_kb.py` 建库即用
- **涉及**：`app/ragflow/client.py`

### 17. Redis 不可用
- **现象**：任务提交失败风险
- **解决**：`enqueue_or_run` 入队失败返回 False → 任务降级为进程内直接执行，不阻塞
- **涉及**：`app/queue/enqueue.py`、`app/api/routers/task_router.py`

### 18. LLM 未配置/调用失败
- **现象**：规划器/解读/归因/NL2SQL 无法工作
- **解决**：全链路降级——规划器回默认计划、解读跳过、归因模板文案、NL2SQL 明确报错提示配置；`LLM_ENABLED` 统一开关
- **涉及**：`app/agent/planner.py`、`app/agent/nodes.py`、`app/db/nl2sql.py`

---

## 四、调试工具类（开发环境经验）

### 19. PowerShell 不支持 heredoc 且转义坑多
- **现象**：`python - <<'EOF'` 报语法错；`-c` 里的 `\"` 破坏字符串；`2>&1` 管道中文乱码
- **解决**：多行脚本一律写文件再执行；验证命令避免内联解释器；stderr 干扰用 `2>$null` + `$LASTEXITCODE`
- **涉及**：开发环境（Windows PowerShell）

### 20. PowerShell 把程序 stderr 误判为命令失败
- **现象**：pip/docker/uvicorn 实际成功，但 PowerShell 报 `exit status 1` / `NativeCommandError`
- **根因**：PowerShell 对写 stderr 的原生命令显示红色错误并影响退出码判定
- **解决**：用 `--log` 参数让工具自写日志、`2>$null` 抑制、看 `$LASTEXITCODE` 而非提示文本
- **涉及**：开发环境（Windows PowerShell）

---

## 五、前端/浏览器类

### 20. 登录按钮点了没反应（前端 JS TDZ 崩溃）★本次事故
- **现象**：服务日志只有 `GET /`、`GET /echarts.min.js`（均 304），**没有任何 POST /api/auth/login**；点击登录无任何反馈
- **根因**：脚本里 `if (token) showApp()`（第 210 行）在 `const $`（第 219 行）**定义之前**执行——`const` 有暂时性死区（TDZ）。已登录用户 localStorage 有 token → 页面加载即抛 `ReferenceError: Cannot access '$' before initialization` → **整个脚本中断**，`$` 从未初始化 → 之后点登录 `authAction` 里 `$("authUser")` 同样报错 → 请求根本发不出去
- **解决**：把 `const $ = (id) => document.getElementById(id)` 提到脚本**最顶部**（任何使用之前）；同时给静态资源加 `Cache-Control: no-cache` 中间件，避免浏览器缓存旧版 JS
- **排查手法**：服务日志无 POST = 前端没发请求 → 怀疑前端 JS → `node --check` 验证语法（语法 OK）→ 审查执行顺序发现 TDZ
- **涉及**：`frontend/index.html`、`main.py`

### 21. 静态图表（PNG）读取失败（多用户改造后的遗留任务 404）
- **现象**：结果区静态图表显示文件名列表（`charts/distribution.png distribution ...`），图片加载失败
- **根因**：多用户改造后文件目录从 `output/{session_id}/` 变为 `output/{user_id}/{session_id}/`，下载/结果接口按新结构查找——**改造前的遗留任务**（旧目录 + tasks 表 user_id=''）全部 404
- **解决**：
  1. `download_file` / `get_result` 增加**旧目录回退**（用户目录未命中时查 `output/{session_id}/`）
  2. `get_session` / `list_sessions` 兼容遗留任务（user_id 为空），历史列表合并展示
  3. 前端 img `onerror` 显示"图片加载失败，可刷新重试"占位，问题可见可诊断
- **衍生修复（安全）**：`list_tasks(user_id="")` 里 `if user_id:` 空串判 False 走了"返回全部"分支——历史列表会**泄露其他用户任务的存在性**；改为 `is not None` 判断（None=全部、''=仅遗留、其他=按用户）
- **涉及**：`app/api/routers/stream_router.py`、`session_router.py`、`app/data/task_store.py`、`frontend/index.html`

---

### 22. 队列模式下"等待执行"不更新、静态图表空白（跨进程 SSE 事件丢失）
- **现象**：创建任务后前端一直显示"等待执行…"，刷新页面才看到结果；静态图表区域空白
- **根因**：任务入队后由 **ARQ Worker 独立进程**执行——Worker 进程的节点事件发布到**它自己进程的 event_bus**（内存 dict），而 SSE 消费方在 uvicorn 进程，两个进程的事件总线互不相通 → 前端收不到任何进度/完成事件 → 永不触发渲染。**任务实际执行成功**（result.json 完整：6 图 + 3 报告 + 9 步骤），刷新页面拉历史才可见
- **解决**：前端增加**结果轮询兜底**——创建任务后 SSE 之外每 3 秒 `GET /result`，任务完成（200）即自动渲染结果并刷新历史；SSE 事件到达时即时渲染并停止轮询；文案区分"已入队，等待 Worker 执行 / 正在执行"
- **排查手法**：查 result.json 确认任务已成功（排除执行失败）→ 确认图片文件存在（排除 404）→ 定位为事件传递问题
- **涉及**：`frontend/index.html`（startPolling/stopPolling）
- **可选演进**：Worker 进度事件经 Redis 广播（pub/sub）到 uvicorn 再推 SSE，实现队列模式的实时进度；当前轮询方案已满足"自动出结果"

---

### 23. 大数据（37MB xlsx / 87 万行）处理卡死：silhouette_score O(n²)
- **现象**：上传数模 C 题附件2（37.3MB / 878,503 行 xlsx）后任务长时间不完成，前端一直轮询 404
- **根因**（两处）：
  1. `pd.read_excel` 全量载入 80 万行 + 全量分析 → 极慢
  2. **致命**：KMeans 的 `silhouette_score(X, labels)` 复杂度 O(n²)——30 万行需计算 ~900 亿对距离，**永远跑不完**（这才是"卡死"）
- **解决**：
  1. **大文件流式读取**：xlsx >15MB 用 openpyxl `read_only` 流式解析（内存友好）；CSV 超限先数行再随机采样行号读取
  2. **默认分析行数降到 300,000**（超限自动采样并标注 `sampled/original_rows`，前端/报告展示）
  3. **silhouette_score 大数据采样**：>20,000 行时 `sample_size=5000`
  4. 前端轮询超 30s 提示"正在处理大数据…"
- **实测**：87.85 万行附件2 全链路 **~60s**（读取 44s + 清洗 6s + 统计 0.3s + 建模 3.9s）
- **涉及**：`app/utils/file_reader.py`、`app/analysis/modeling.py`、`app/core/config.py`、`frontend/index.html`

---

### 24. start.bat / python main.py 启动后服务"失效"（MySQL 不可达导致 lifespan 卡死）
- **现象**：双击 start.bat 或 `python main.py` 后窗口停在启动阶段，页面进不去
- **根因**：lifespan 初始化 MySQL 连接池时，`asyncmy.create_pool` **无超时挂起**——Docker Desktop 未启动/MySQL 容器不在时，连接一直等待，服务永远起不来
- **解决**：`init_pools()` 用 `asyncio.wait_for(..., timeout=5)` 包裹，连接失败降级——**MySQL 不可达时服务以"文件分析模式"启动**（文件上传/清洗/建模/报告全链路不受影响，仅 NL2SQL 不可用，前端 db 接口返回明确错误）
- **实测**：Docker 关闭 + MySQL 不可达 → 服务 5s 内启动、前端 200、文件分析任务完成（md+docx+pdf/6 图/9 步）
- **涉及**：`app/db/connector.py`

---

## 六、运维速查

| 症状 | 处理 |
|---|---|
| 页面无响应/登录不了 | `Get-NetTCPConnection -LocalPort 8123` → 清理所有 python(uvicorn/arq) 进程 → 重启 start.bat |
| 任务提交后一直"排队"不执行 | 检查 `redis-stack` 容器是否启动（`docker start redis-stack`）+ worker 进程是否存在 |
| NL2SQL 报"未配置 LLM" | `.env` 填 `LLM_API_KEY` |
| 归因没有知识库内容 | 确认 RAGFlow 服务可达 + `scripts/ragflow_kb.py list` 建库 |
| 容器起不来 | `docker logs dataflow-agent` 看缺什么包 → 补 requirements.txt 重建 |
| 历史任务丢了 | `output/tasks.db` 是唯一持久化源，勿删；目录结构 `output/{user_id}/{session_id}/` |
