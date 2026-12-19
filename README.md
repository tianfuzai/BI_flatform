# 智析 BI —— 智能数据洞察与报告生成平台

面向企业经营分析场景的 BI 平台实训项目。系统把"用一句中文问业务数据"跑通成一条完整链路：
识别指标 → 检索口径 → 生成 SQL → 安全校验 → 查询 → 出图 → 异常归因 → 生成报告并导出 Word。

## 一、技术选型

| 层次 | 选型 | 说明 |
| --- | --- | --- |
| Web 框架 | FastAPI + Uvicorn | 路由分层清晰，接口文档可开关 |
| 数据库 | SQLite（开发）/ MySQL（答辩可切） | DAO 层统一，只改一个环境变量 |
| 语义检索 | 自研轻量 TF-IDF 检索器 | 语料含指标口径、字段字典、常见问题与业务规则，字符二元组够用，不依赖下载模型 |
| 问数 | 规则模板生成 SQL + SQL 校验器 | 模型只做理解；开启 `BI_LLM_ENABLE_SQL` 后可让模型写 SQL，但仍要过校验器和企业占位符闸门 |
| Agent | 自研工具注册表（不使用 LangGraph） | 七步链路固定，普通函数编排更好调试，支持 SSE 逐步推送 |
| 前端 | Jinja2 + 原生 JS + 自绘 SVG 图表 | 不引 Node 构建，也不依赖外网 CDN；语音默认走本地 Vosk，浏览器识别作兜底 |
| 报告导出 | python-docx | Markdown 存库，导出时转成 Word |
| 大模型 | OpenAI 兼容协议（可选） | 不配 key 时自动走规则兜底，功能不受影响 |

## 二、目录结构

```
BI_flatform/
├── backend/
│   ├── app/
│   │   ├── main.py              # 应用入口、页面路由
│   │   ├── config.py            # 环境变量读取
│   │   ├── db.py                # 数据库访问层（SQLite / MySQL 切换点）
│   │   ├── security.py          # 密码哈希、会话签名
│   │   ├── deps.py              # 登录态、管理员权限、企业范围绑定
│   │   ├── audit.py             # 后台操作审计
│   │   ├── sqlguard.py          # SQL 安全校验器
│   │   ├── routers/             # auth / dashboard / ask / reports / admin
│   │   ├── services/            # 指标计算、问数、图表、异常、报告、版本
│   │   ├── rag/                 # 语料构建、检索器、知识库种子与维护
│   │   ├── llm/                 # 模型客户端、提示词
│   │   └── agent/               # 工具注册表、工具实现、编排与 SSE 流式
│   ├── scripts/init_db.py       # 建表 + 生成演示数据
│   ├── scripts/smoke_check.py   # 线上冒烟：登录、筛选、问数、流式、历史页
│   └── frontend/                # 模板、样式、JS
├── db/schema.sql                # SQLite 建表脚本
├── db/schema_mysql.sql          # MySQL 8.0 建表脚本
├── tests/                       # 接口、查询、SQL 校验、加固、LLM 与浏览器 E2E
├── docs/screenshots/            # 系统运行截图（写文档/PPT可直接用）
├── requirements.txt
├── .env.example
└── run.py                       # 启动入口
```

## 三、环境要求

- Python 3.11（3.10 及以上都可以）
- 无需外网，无需 GPU
- 首次初始化大约 5 秒，生成 2 万行销售明细
- 页面 E2E 测试需要本机安装 Chrome，没装时该组自动跳过

## 四、安装与启动

在项目根目录执行：

```bash
# 1. 建虚拟环境（PyCharm 里也可以直接在解释器设置里选这个）
python -m venv .venv

# 2. 安装依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. 离线语音模型（约 65MB，可选；不装就用浏览器识别，断网时语音不可用）
curl.exe -L -o models\vosk-cn.zip https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip
Expand-Archive models\vosk-cn.zip -DestinationPath models
Remove-Item models\vosk-cn.zip

# 4. 初始化数据库并灌演示数据（--reset 表示删库重建）
.venv\Scripts\python.exe -m backend.scripts.init_db --reset

# 5. 启动
.venv\Scripts\python.exe run.py
```

浏览器打开 <http://127.0.0.1:8000>。

演示账号（密码均为 `123456`）：

| 账号 | 角色 | 能做什么 |
| --- | --- | --- |
| admin | 系统管理员 | 看板、问数、报告、后台管理全部功能 |
| analyst | 数据分析师 | 看板、问数、报告 |
| manager | 业务管理者 | 看板、问数、报告 |

## 五、功能验证步骤（答辩按这条走）

1. 登录 admin，进入数据看板：7 张 KPI 卡（含目标完成率）、12 个月趋势、区域/渠道/品类分布、异常提示和最近问数
2. 时间范围切到"上月"，区域选"华东"：指标卡变成 6 张（目标完成率只在无筛选的本月计算），筛选条上出现"区域：华东"，点一下可以清除
3. 直接点区域柱状图、渠道饼图的扇区或折线图的点，筛选条件会跟着联动；点各图的"详情"能看到完整表格和这张图对应的 SQL
4. 打开"智能问数"，输入 `近6个月销售额趋势`，能看到工具链一步步流式出现，最后是结论、折线图、明细表、报告片段和 SQL
5. 点"语音提问"，说完一句再点一次结束：默认走本地 Vosk 流式识别（断网可用），录音过程中页面会边说边显示识别出的文字，结束时填入输入框并自动提交；本地模型缺失时自动回退浏览器识别，两者都不行就提示改用文字
6. 换成 `2026年6月华南区域的销售额`，验证时间与区域筛选同时生效；再换 `本月各品类的毛利率`，验证比率型指标用"最高/最低"描述
7. 打开"分析报告"，生成一份报告，点"编辑正文"改几行字保存，再点"历史版本"看快照、恢复到编辑器；可以发布/撤回，也可以导出 docx
8. 打开"问数历史"，普通账号只看自己的提问；admin 勾上"查看全企业"能看所有人的，点"详情"能看到当时的 SQL，"再问一次"会带着问题跳回问数页
9. 进入"后台管理"，切换企业/部门/数据源/指标/字段字典/常见问题/口径规则/报表/用户，做一次新增与编辑；"审计日志"只能看，不能改
10. 退出登录，用 analyst 登录，确认进不去后台管理

## 六、接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | /api/auth/login | 登录，写会话 cookie |
| POST | /api/auth/logout | 退出 |
| GET | /api/dashboard | 首页全部数据，支持 `period` 与区域/渠道/品类筛选 |
| GET | /api/filters | 筛选下拉的候选值（来自当前企业真实数据） |
| GET | /api/metrics | 指标字典 |
| GET | /api/trend | 指标趋势 |
| GET | /api/breakdown | 按维度拆分，支持期间与筛选 |
| GET | /api/anomalies | 异常检测（含区域/渠道/品类三层归因） |
| GET | /api/suggestions | 推荐问题（从常见问题表取，空则内置） |
| GET | /api/history | 问数历史分页，`scope=all` 仅管理员 |
| GET | /api/history/{id} | 单条问数详情（含 SQL），非本人且非管理员按 404 |
| GET | /api/schema | 数据字典（仅管理员） |
| GET | /api/logs | 问数日志（仅管理员） |
| GET | /api/health | 健康检查（SQLite 检查文件，MySQL 真正执行 SELECT 1） |
| POST | /api/ask | 自然语言问数（每人每分钟 20 次） |
| POST | /api/ask/stream | 同上的 SSE 流式版，逐步推送工具链，最后推结果 |
| GET | /api/ask/voice/status | 本地语音模型是否就绪，前端据此决定识别方式 |
| POST | /api/ask/voice | 收整段 16k 单声道 PCM 转文字（一次性接口），只返回文本不直接回答 |
| POST | /api/ask/voice/stream/start | 开始流式语音识别，返回会话 id |
| POST | /api/ask/voice/stream/feed | 喂入一段 PCM 分片，返回当前识别出的中间文字 |
| POST | /api/ask/voice/stream/finish | 结束会话，返回最终文字并释放资源 |
| GET/POST | /api/reports | 报告列表（带 `can_edit`）/ 生成报告 |
| GET/PUT/DELETE | /api/reports/{id} | 报告详情 / 编辑标题正文状态 / 删除（作者或管理员） |
| GET | /api/reports/{id}/revisions | 历史版本列表 |
| GET | /api/reports/{id}/revisions/{revision_id} | 某个历史版本的正文 |
| GET | /api/reports/{id}/export | 导出 Word |
| GET/POST/PUT/DELETE | /api/admin/{resource} | 十类对象增删改查（仅管理员，审计日志只读） |

接口文档默认关闭；需要看时设 `BI_ENABLE_DOCS=1` 再访问 `/docs`，避免演示环境把接口结构直接暴露出去。

## 七、测试

在项目根目录（解压后的 `BI_flatform` 目录）执行，下面的命令与机器位置无关：

```powershell
$env:BI_DB_URL='sqlite:///db/test_run.db'
.\.venv\Scripts\python.exe -m pytest tests -q
Remove-Item Env:\BI_DB_URL
Remove-Item 'db\test_run.db' -Force -ErrorAction SilentlyContinue
```

Linux / macOS 下把 `.\.venv\Scripts\python.exe` 换成 `.venv/bin/python`，环境变量用 `export BI_DB_URL='sqlite:///db/test_run.db'`。

MySQL 下把 `BI_DB_URL` 换成 `mysql+pymysql://root:password@127.0.0.1:3306/bi_platform` 即可，测试会直接读写该库，别指向演示库。

当前 144 条用例在 SQLite 上全部通过；MySQL 8.0.23 独立实例上跑 136 条通过、1 条按环境跳过（字段字典反射用 SQLite `PRAGMA`，MySQL 侧由建表脚本保证），E2E 依赖本机 Chrome，单独跑。覆盖：

- `test_sqlguard.py`：写操作、多语句、越权表、注释绕过、带引号表名绕过、括号包表、逗号连接、LIMIT 缺失
- `test_query_service.py`：时间口径、指标别名、维度与筛选识别、SQL 生成，以及 20 条标准问题回归
- `test_api.py`：登录与登录失败、权限（含日志和数据字典仅管理员）、参数校验、后台增删改查、唯一键冲突、不能停用自己、报告只能作者删除、导出
- `test_hardening.py`：改密后旧会话立即失效、审计日志记录与只读、问数限流、跨站请求被拒、删除报告同时删文件、只读连接授权器、企业范围过滤
- `test_regressions.py`：登录锁定、令牌篡改/过期、企业缺失、外键冲突、查询超时、同名导出清洗、docx 正文、审计失败不阻塞、后台五类资源 CRUD
- `test_security_regressions.py`：空企业报告不可见、后台报告自动归属、作者 id 删除、停用企业踢会话、锁定计数不被噪声冲掉、大小写归一、目标按企业隔离、非法月份/超大时间窗口、逗号连接、后台必填与状态校验、响应头与 1 MB 请求体上限、工具异常脱敏
- `test_features.py`：字段字典覆盖 11 张表且列名真实存在、常见问题入库与指标校验、字典/规则 CRUD、看板期间与筛选、非法期间/区域拦截、问数返回报告片段与完整工具链、异常三层归因、SSE 事件流与非法月份 400、模型 SQL 双重闸门、报告编辑与版本快照及同事 403、问数历史分页与越权 404、本地语音的登录校验/采样率与体积校验/中文数字归一化/真实音频识别
- `test_llm.py`：本地假 OpenAI 服务验证成功、HTTP 失败、读超时、空 choices/HTML 异常响应、连续失败冷却与规则回退
- `test_e2e.py`：真实起服务 + Chrome，断言登录、看板指标卡、筛选联动与卡片数量变化、问数流式结果、报告生成/编辑/版本弹层/下载、问数历史页、analyst 后台跳转、审计页只读

注意：全量测试会写审计记录和测试数据，建议对独立库跑。没有设置 `BI_DB_URL` 时，`tests/conftest.py` 默认落到 `db/test_run.db`，不会碰 `db/bi.db`。E2E 会自己起 127.0.0.1 临时端口，不依赖当前 8000 端口。

## 八、切换到 MySQL

1. 建库并导入专用脚本：`mysql -uroot -p < db/schema_mysql.sql`（脚本会创建 `bi_platform` 库和 14 张表，其中 3 张是知识库与报告版本表）
2. 设置环境变量：`$env:BI_DB_URL='mysql+pymysql://root:password@127.0.0.1:3306/bi_platform'`
3. 初始化演示数据：`.venv\Scripts\python.exe -m backend.scripts.init_db`（已有表时只灌数据，不会重建）
4. 启动应用，接口和页面不用改

`db.py` 已经做了占位符适配（`?` → `%s`）、月份函数适配、MySQL 读超时和连接超时。
本项目已在本地 MySQL 8.0.23 独立实例（3307 端口）上跑过 136 条接口与服务层用例；
正式部署仍建议给应用单独建只读账号，因为 SQLite 的 authorizer 在 MySQL 上没有对应能力。

## 九、大模型配置（可选）

复制 `.env.example` 为 `.env`，填入：

```
BI_LLM_API_KEY=sk-xxx
BI_LLM_BASE_URL=https://api.deepseek.com/v1
BI_LLM_MODEL=deepseek-chat
```

不填也能跑，只是"分析结论"由规则模板生成。`BI_LLM_ENABLE_SQL=1` 会尝试让模型直接写 SQL，
写出来的语句仍要过校验器，失败自动回退到模板。

`config.py` 启动时会自己读项目根目录的 `.env`（KEY=VALUE，# 注释），不用装 python-dotenv，
也不用先 `$env:...`；命令行里已有的环境变量优先。改完 `.env` 要重启服务才生效。

演示库的数据截止 2026-11-30，所以 `.env` 里另有 `BI_DEMO_DATE=2026-11-30`，
让"本月/近 6 个月"落在有数据的那段时间；想按真实系统日期算就把它留空。

## 十、安全设计与已知边界

已经做掉的部分：

| 层面 | 做法 |
| --- | --- |
| SQL 注入 | 查询全部参数绑定；SQL 先过校验器：单条 SELECT、表白名单、禁写操作、禁引号标识符、禁括号包表、强制 LIMIT ≤ 200；SQLite 只读连接再挂 authorizer，只允许 SELECT 和白名单表 |
| 越权 | 后台接口统一 `require_admin`；数据字典和问数日志也仅管理员；问数日志、看板"最近问数"按人过滤；报告按企业可见、删除只允许作者或管理员；不能停用/降级当前账号，也不能删掉最后一个管理员；报告作者用不可变的 `author_id` 判断，不用可改的显示名 |
| 多企业 | 用户必须归属企业（数据库 `NOT NULL`，后台创建时默认取操作者企业）；`report.enterprise_id` 和 `author_id` 都是 `NOT NULL` 外键；会话绑定 `enterprise_id`，问数 SQL、趋势环比、报告列表与导出都带企业条件；跨企业报告按 404 处理；每个查数接口在同步线程里再绑一次企业范围；目标完成率按 `enterprise_id + month` 取目标 |
| 登录 | 密码 PBKDF2 加盐哈希（60000 次迭代）；会话 HMAC 签名 8 小时过期，带会话版本号；同一 IP + 账号连续失败 5 次锁 60 秒；锁定 key 做 `casefold` 归一，避免 MySQL 大小写不敏感时换大小写绕过；锁定表按过期淘汰、上限 10000，不能用噪声 key 冲掉受害账号；企业停用后新登录 403，已有 cookie 也立即视为未登录 |
| 会话吊销 | 重置密码或停用账号会把 `token_version` 加一，旧 cookie 立即失效，不用等 8 小时 |
| CSRF / 请求体 | 写接口的 `Origin` 只接受 http/https，且 netloc 必须和 `Host` 一致，不一致直接 403；Content-Length 超过 1 MB 返回 413；cookie 仍是 `SameSite=Lax`，配置 `BI_COOKIE_SECURE=1` 后加 `Secure`（需要 HTTPS）；响应加 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`（麦克风只放开同源页面，供语音问数用） |
| 知识库维护 | 字段字典按"表名+字段名"唯一，重复直接 409；常见问题关联的指标编码必须存在；字典/常见问题/规则改动后立即刷新检索缓存，下一次问数就用新口径；三类对象仍走字段白名单和长度校验 |
| 密钥 | 不配 `BI_SECRET_KEY` 时首次启动生成 `db/.secret_key` 并复用，不再用代码里的固定默认值；该文件已在 `.gitignore` 中 |
| 审计 | 登录成功/失败、后台增删改、报告导出写 `audit_log`，后台可查但不可改；审计写入失败不影响主流程 |
| 输入 | 问题 ≤ 200 字、标题 ≤ 60 字、后台字段按白名单取类型与长度，状态/角色/数据源类型只接受固定枚举；搜索词先去掉 `%` `_` 通配符；年月只接受 1–12 月，问数"近 N 个月"限制 1–24 个月；端口 0–65535；企业/部门/上级部门必须存在且同企业；必填字段不能通过传空值清空 |
| 失败兜底 | SQLite 只读查询 5 秒中断，MySQL 用 socket 读超时兜底；唯一键/外键冲突返回 409，NOT NULL 字段为空返回 400；找不到的记录返回 404；未处理异常统一返回"服务内部错误"，堆栈只进日志；工具异常只回"工具执行失败"，不把 SQL、表名、路径带到前端；导出文件名做字符清洗；SSE 180 秒等不到下一步就推一条超时错误并断开 |
| 限流 | 问数每人 20 次/60 秒；LLM 连续失败 3 次进入 300 秒冷却，避免每次问数都卡 12 秒超时 |
| 数据一致性 | 11 张表建了外键（`PRAGMA foreign_keys=ON`）；删除报告时同步删掉 `reports_out` 里的 docx；后台删除报告也走同一个清理逻辑 |
| 前端 | 所有动态内容 `escapeHtml` 后插入；接口请求 30 秒超时；只读资源隐藏新增/操作列 |

仍然留作已知限制的部分（写进文档即可，不影响验收）：

- 管理员后台接口仍是全局视角，没有按企业再隔离一层；多企业正式运营时要做"企业管理员"角色
- 密码策略仍是 6–128 位、PBKDF2 60000 次，演示够用，正式环境应提高迭代次数并加复杂度/泄露密码检查
- 登录锁定和问数限流是单进程内存结构，多 worker 或多实例部署时不共享；正式环境应换成 Redis 或数据库计数
- SQL 校验是正则 + 白名单 + 只读授权器，不是完整语法解析；MySQL 模式没有 SQLite 的 authorizer，正式部署建议用只读数据库账号兜底
- LLM 路径用本地假 OpenAI 服务验证过超时、空 choices、HTML 异常响应与冷却，但外部真实供应商仍需自己填 key 后 smoke 一次
- 审计日志只记关键动作，不记字段级 diff；两个人同时编辑同一条记录仍是后写覆盖先写
- 导出按报告 id 覆盖同名 docx，进程异常退出时可能留下孤儿文件，演示规模下靠删除报告顺带清理

功能边界：

- 问数一次只处理一个指标，多指标对比（"销售额和订单量"）需要拆成两次问
- 时间表达覆盖本月/上月/今年/去年/近 N 个月/指定年月，不支持"上周""第三季度"
- Agent 是固定编排，不是自由规划；好处是可解释、可测试，代价是灵活性有限
- 语音问数默认走本地 Vosk 中文小模型（约 65MB，CPU 推理，16k 单声道，单次最长 15 秒，首次加载约 1 秒）；模型缺失时回退浏览器 Web Speech（Chrome/Edge，需能连上云端识别），两者都不可用时只能打字，页面会给出提示
- SSE 流式靠单进程内存队列转发，服务重启会中断正在跑的分析，刷新页面后需要重新提问
- 看板筛选只支持区域/渠道/品类三个维度，且下拉值来自当前企业已有数据；新增维度要同时改后端白名单和前端下拉

## 十一、和提交材料的关系

| 材料 | 对应内容 |
| --- | --- |
| 02 软件需求规约 | 本文功能验证步骤 + `/api/*` 接口清单 + 指标口径表 |
| 04 数据库设计说明书 | `db/schema.sql` 的 11 张业务表 + 3 张知识库/版本表（faq、knowledge_rule、report_revision）的字段与外键 |
| 05 系统构架设计说明书 | `backend/app` 的分层目录与一次问数的数据流 |
| 07 测试用例 | `tests/golden_questions.json` 的 20 条标准问题 |
| 08 测试日志 / 11 问题跟踪表 | 开发过程中真实记录的问题与回测 |
| 答辩 PPT | `docs/screenshots` 里的运行截图 |


## 十二、版本记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| V1.0 | 2026-12-08 | 五个任务功能齐备；SQLite 全量测试通过；离线语音可用；13 份文档与源码包同步 |
| V1.1 | 2026-12-19 | 归因提示词接入异常归因流程，新增独立分析建议提示词，RAG 在无 key 时也进入回答，语音升级为边录边出字的流式识别；同步修正文档与自检脚本 |

源码以压缩包形式交付，不含 Git 历史；版本以本表记录为准，按 README 第四步启动即可验证对应功能。
