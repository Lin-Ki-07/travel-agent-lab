<div align="center">
  <img src="assets/travel-agent-logo.png" width="112" height="112" alt="Travel Agent Lab 标识：青绿色底板上的米白折叠地图与蜿蜒路线">
  <h1>Travel Agent Lab</h1>
  <h3>从一个旅行想法，到地图上的逐日行程</h3>
  <p>结合真实地点、天气与网页资料的本地旅行规划 Agent。</p>
  <p>生成行程 · 查看路线 · 对话调整 · 保存旅程</p>
  <p><a href="#核心能力">核心能力</a> · <a href="#快速开始">快速开始</a> · <a href="#代码结构">代码结构</a> · <a href="#验证与当前进展">验证与进展</a></p>
</div>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB" alt="Python 3.10 及以上"></a>
  <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/API-FastAPI-009688" alt="FastAPI 后端"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/Web-React%20%2B%20TypeScript-61DAFB" alt="React 与 TypeScript 前端"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-70b7a5" alt="MIT 许可证"></a>
</p>

<p align="center">
  <img src="assets/travel-agent-cover.jpg" width="1200" alt="旅行规划概念插画：背包女生站在展开的地图前，海岸、山城与路线相连，天气和日程卡片悬浮其上">
</p>


---

Travel Agent Lab 是一个本地单用户旅行规划项目。输入目的地、日期和偏好后，React 网页通过 FastAPI 调用 Python 规划流程，结合高德地点、wttr.in 天气和 Tavily 网页资料，生成经程序校验的逐日行程，并在高德地图上按天展示地点与真实交通路线快照。

本地版本标签 **0.12.0** 对应 Web 资料规划的限定桌面验收，覆盖从收藏到后端重启后读回引用的流程。当前 `main` 还包含 **v0.12.1 收藏页改版与体验优化**的阶段成果。桌面验收使用固定的外部服务响应，私人资料的真实端到端流程和长文稳定性仍待验证。

## 在线界面预览

[打开静态前端 Demo](https://lin-ki-07.github.io/travel-agent-lab/)

首次部署完成后入口可用。GitHub Pages 展示前端界面，收藏读取、保存和行程生成等功能需要 FastAPI 后端；完整操作请按下方说明在本地运行。当前静态站尚未接入预设演示数据。

Pages 使用 GitHub Actions 部署，工作流为 `.github/workflows/pages.yml`。在仓库 Settings → Pages 中选择 GitHub Actions，提交并推送工作流后，在 Actions 中查看部署状态，也可手动运行该工作流。

## 核心能力

### 用收藏资料规划旅程

左侧黑色图标导航可切换「我的旅程」与「资料收藏」。收藏页的文件夹栏默认收起，可拖动边缘把手、点击把手或使用左右方向键展开／收起，正文随侧栏移动。搜索和筛选固定在列表上方，资料列表与详情内容各自滚动，详情顶部的编辑入口保持可见。

1. 在「资料收藏」保存链接或粘贴正文，点击「读取资料」，然后勾选一份已保存旅程。粘贴正文在本地读取，纯链接需要 Tavily。
2. 在旅程页点击「分析关联资料」，查看采用片段、独立资料数及待核实事项。网页每次最多判断 3 份资料、3 对关系及 1 次需求覆盖。
3. 按需点击「按缺口补搜」，最多搜索 3 次。补搜摘要可供草案参考，独立资料数仍基于本次采用的收藏片段。
4. 输入相关片段或旅行偏好中的地名，在高德候选中确认地点。以「必去」「一定要去」「必须去」开头的地点偏好需要先确认，生成时会检查该地点是否实际排入行程。
5. 生成草案后，展开活动引用可查看原片段和来源。点击「保存为新旅程」后，重新打开可查看生成时的引用快照。预约、开放时间和票价仍需核实。

取消关联会保留收藏，后续编辑收藏或行程也会保留生成时的引用。分析、补搜、地点查询和生成均由用户显式触发，可能消耗服务额度。[API 契约](API_CONTRACT.md)

| 能力 | 可以做什么 |
| --- | --- |
| 旅行规划 | 自然语言整理需求，结合地点、天气与网页资料，生成逐日活动、时间和费用信息 |
| 地图与交通 | 按天展示编号地点及步行、公交、驾车路线快照，支持显式补全和重新规划交通 |
| 对话与调整 | Web 自然对话、活动移除、候选地点选择与确认替换；单日编辑后同步地图 |
| 保存与管理 | SQLite 保存行程及默认偏好，重新打开已保存行程，管理对话的置顶、归档和删除 |
| 安卓随身查看 | Web 勾选行程、二维码配对、USB 只读下载与离线查看；未选中的本地行程保留 |
| 本地交互 | 全屏地图、可拖动悬浮面板、聊天切换及明暗主题 |
| Agent 实验 | CLI 保留文本 ReAct、工具执行记录、多轮历史和独立 SQLite 长期记忆 |
| 模型用量 | Web 聊天顶部查看当前对话的调用与 Token，支持打票机小票预览；异常与久未完成记录提示核对 |

步行、驾车、公交分别使用绿色、蓝色、紫色实线。查询失败或旧行程没有路线快照时，保留地点标记并提示，不绘制示意连线；打开旧行程不会自动请求高德。

当前为本地单用户原型，先支持单目的地、短途多日。已保存行程及默认偏好存于被忽略的 `data/trips.db`；未保存行程仍只在当前后端进程中，网页聊天消息、草稿及手动标题刷新后不恢复。CLI 长期记忆保存在独立的 `data/memory.db`。多 provider 配置不代表已逐一验证所有服务。

<details>
<summary>展开完整能力与实现说明</summary>

- FastAPI 提供自然语言需求解析、行程规划、SQLite 保存、列表、按 ID 读取、删除、单日编辑和默认偏好接口；详见 [API 契约](API_CONTRACT.md)。
- React + TypeScript + Vite 前端支持需求表单、解析填表、生成中和失败状态、逐日结果、三栏拖动、聊天切换及明暗主题。
- 新聊天立即创建卡片，默认“新的旅游规划”；解析出目的地后自动命名，也可右键重命名。手动标题不被自动覆盖。
- 已保存行程可在刷新页面或重启后端后重新打开；可编辑某天活动并同步地图。默认偏好留空时用于新规划，网页资料区展示本次搜索来源和不确定性。
- 对话列表支持置顶、归档、恢复归档及永久删除；已保存行程的删除接口会移除对应 SQLite 记录。对话中可通过地点全名或部分简称定位当前行程活动，再选择直接去掉或查看其他地点。候选可从列表或地图点选；点选本身不会保存，已保存行程可点击“确认替换”生成内部草案并提交校验保存。
- 后端在生成及需要更新的编辑交通段查询高德路线；前端按 map_days 绘制编号标记和分段路线，步行绿色、驾车蓝色、公交紫色实线。失败或旧行程无快照时保留地点标记，不绘制示意连线；打开旧行程不自动查询高德。已保存行程支持“补全交通”（保留成功段）和“重新规划交通”（先补端点城市编码，再重查全部段）。
- v0.7.0 已接入 Web 自然对话、受控只读旅行工具、候选地点确认替换和活动移除；替换仅由 Agent 建议活动描述，程序负责校验、保存和地图数据同步。CLI 保留原 ReAct 与记忆工具。
- 文本 ReAct 循环：模型输出 Action，Python 解析并执行工具，将 Observation 回传模型。
- 天气查询：wttr.in；旅行网页证据搜索：Tavily，保留来源编号、标题、URL 和文本。
- 函数和工具对象注册，函数签名绑定检查，执行耗时和结果记录。
- 结构化 Message、Agent 抽象基类、独立的 AgentConfig 与 LLMConfig。
- OpenAI 兼容模型客户端、模型调用异常处理、工具请求超时。
- 连续对话，按完整轮次裁剪旧历史；模型调用失败或步数耗尽时恢复本轮开始前的历史。
- SQLite 记忆新增、读取、字面关键词搜索、更新、删除和最近记录列表。
- 直接记忆命令不调用模型；MemoryTool 为 Agent 提供同一套存储能力。
- `/plan` 收集目的地、出发日期、天数或结束日期、人数、全程预算和偏好；先校验请求，再查询高德地点、wttr.in 逐日天气和 Tavily 网页证据。
- 规划模型输出 JSON，经解析后检查天数与日期、真实地点 ID、活动时间顺序、交通段连接、每日费用与总额；非法输出最多重试一次。
- 逐日命令行输出保留地点 ID、坐标、来源和查询时间；无可用预报、未知费用与未知交通耗时明确标注。

</details>

## 快速开始

### 1. 准备 Python 环境

需要 Python 3.10 或更高版本。请从项目根目录执行命令，因为提示词使用相对路径读取。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

当前 `requirements.txt` 没有锁定依赖版本。此前环境中出现过 HTTP 解压依赖兼容问题；已在学习过程中使用的修复方案是：

```powershell
python -m pip install "openai>=1,<2" "httpx>=0.27,<0.29"
```

这是一项已知的复现限制，后续需要整理可复现的依赖清单。

### 2. 配置后端服务

在根目录创建 `.env`，填写自己服务商提供的有效模型标识和密钥：

```dotenv
LLM_PROVIDER=deepseek
MODEL_ID=填写服务商支持的模型标识
DEEPSEEK_API_KEY=填写自己的密钥
OPENAI_BASE_URL=https://api.deepseek.com
LLM_TIMEOUT=60
LLM_TEMPERATURE=0.7
AGENT_MAX_STEPS=5
AGENT_MAX_HISTORY_MESSAGES=20
TAVILY_API_KEY=填写自己的密钥
AMAP_API_KEY=填写自己的高德 Web 服务 Key
```

DeepSeek 专用密钥为空时，配置会回退读取 `OPENAI_API_KEY`。显式设置的 `OPENAI_BASE_URL` 优先于 provider 默认地址，切换服务商时应同步调整。`.env` 已加入忽略规则，不要提交真实凭证。

### 3. 启动本地网页

前端需要兼容当前 Vite 版本的 Node.js 与 npm；安装依赖前可查看 `web/package-lock.json` 中的 engines 要求。首次在根目录安装前端依赖：

```powershell
npm --prefix web ci
```

在 `web/.env.local` 配置独立的高德 **Web端（JS API）** Key，示例与说明见 [前端运行文档](web/README.md)。后端 `AMAP_API_KEY` 是 Web 服务 Key，不要复制进前端配置。

开两个 PowerShell 窗口，均从仓库根目录执行；Python 窗口如使用虚拟环境，先激活环境。

窗口一，启动后端：

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

窗口二，启动前端：

```powershell
npm --prefix web run dev -- --host 127.0.0.1 --port 5173
```

打开 [旅行页面](http://127.0.0.1:5173)。后端 [首页](http://127.0.0.1:8000) 提供入口说明；[Swagger UI](http://127.0.0.1:8000/docs) 可调试接口，[ReDoc](http://127.0.0.1:8000/redoc) 可阅读接口文档。`/docs` 是网页路由，不会生成本地 docs 文件夹。Vite 把 `/api` 代理到 8000，当前开发方式不需要跨域配置。若端口被占用，以终端实际显示的地址为准。

两个进程均需保持运行；关机后重新启动。修改环境变量后重启相应进程。后端使用一个工作进程，避免未保存的内存行程分散到多个进程。自然语言解析会调用模型；对话补齐必要资料后会自动发起规划，表单也可手动提交。规划会查询外部资料并调用模型，两类请求均可能产生费用。

### 4. 命令行入口（可选）

```powershell
python main.py
```

启动后直接输入旅行问题，或使用以下命令：

| 命令 | 用途 |
| --- | --- |
| `/remember 内容` | 保存长期记忆 |
| `/memories` | 查看最近创建的 10 条记忆 |
| `/recall 关键词` | 字面关键词搜索，最多返回 10 条 |
| `/update 完整ID 新内容` | 更新指定记忆，保留 ID 和创建时间 |
| `/forget 完整ID` | 删除指定记忆 |
| `/memory-help` | 查看记忆命令帮助 |
| `/history` | 查看当前对话消息 |
| `/plan` | 逐项填写需求，生成结构化逐日行程 |
| `/new` | 清空对话历史，保留长期记忆 |
| `/quit` | 退出程序 |

部分明确的自然语言列表请求，例如“我保存的长期记忆是什么？”，也会直接查询数据库。这是固定表达匹配，不是通用意图识别。未知斜杠命令返回帮助，不进入 Agent。

记忆命令不调用模型；普通旅行请求进入 ReAct。`/plan` 按提示填写目的地和出发日期，并在旅行天数、结束日期中只填一项；人数默认 1，预算和偏好可留空。预算单位为人民币，口径是全程所有同行者合计。规划会调用外部服务和模型，可能产生费用。程序启动会初始化模型客户端，因此仍需可用的模型配置；初始化不等于发起模型请求。

历史消息默认软上限为 20 条，可通过 `AGENT_MAX_HISTORY_MESSAGES` 调整。超限时删除最早的完整轮次，但保留当前轮次，因此不是严格的消息或 token 上限。

## 代码结构

```text
Travel Agent Lab/
├── api.py                 # FastAPI 入口
├── main.py                # 命令行入口
├── web/                   # React + TypeScript + Vite 网页
├── core/                  # 需求解析、规划、校验、路线与行程存储
├── agents/                # Agent 抽象与文本 ReAct 循环
├── tools/                 # 地点、天气、网页检索与记忆工具
├── memory/                # CLI 长期记忆
├── commands/              # CLI 命令与行程输出
├── prompts/               # 提示词模板
├── tests/                 # 后端离线回归
└── API_CONTRACT.md        # 前后端接口契约
```

前端配置与操作说明见 [前端运行文档](web/README.md)，接口字段与约定见 [API 契约](API_CONTRACT.md)。

<details>
<summary>展开关键文件说明</summary>

```text
main.py                         组装配置、客户端、工具和 Agent
api.py                          FastAPI 入口、规划、保存、读取、编辑与偏好接口
API_CONTRACT.md                 前后端接口契约
web/                            React + TypeScript + Vite 页面
commands/
  memory_commands.py            直接记忆命令及固定表达分流
  trip_commands.py              规划请求的命令行输入
  trip_output.py                逐日行程文本输出
core/
  config.py                     AgentConfig、LLMConfig 与环境变量解析
  exceptions.py                 LLMError
  itinerary_validator.py        模型 JSON 解析与行程校验
  llm_client.py                 消息转换与模型请求
  message.py                    消息数据结构
  planning_context.py           规划模型的事实上下文
  trip_input.py                 输入解析与默认值
  trip_models.py                请求、地点、天气和行程数据结构
  trip_planner.py               模型生成与有限重试
  trip_sources.py               高德、天气和 Web RAG 资料获取
  trip_service.py               CLI 与 API 共用的规划入口
  trip_store.py                 独立 SQLite 行程与默认偏好存储
  trip_edit.py                  已保存行程的单日编辑候选构造
  trip_parser.py                自然语言解析填表，日期基准为北京时间
  map_view.py                   从已校验活动生成逐日地图数据
memory/
  item.py                       MemoryItem 记忆数据结构
  sqlite_store.py               SQLite 存储、检索与维护
agents/
  base.py                       公共接口与历史管理
  react_agent.py                ReAct 循环与文本 Action 解析
tools/
  base.py                       工具抽象基类
  registry.py                   注册、签名检查、描述、执行记录
  weather_tool.py               天气函数及 WeatherTool 包装类
  attraction_tool.py            景点搜索函数
  amap_place_tool.py            高德地点搜索
  trip_weather_tool.py          wttr.in 逐日预报
  memory_tool.py                供 Agent 调用的记忆工具
prompts/
  system_prompt.md              含工具占位符的提示词模板
tests/
  test_trip_flow.py             规划流程固定离线案例
  test_itinerary_json.py        模型 JSON 围栏与外围文字清理
  test_trip_parser.py           自然语言解析固定离线案例
```

</details>

## 数据流与校验边界

1. 网页发送需求文本到 `/api/plans/parse`；模型提取字符串字段，后端整理缺失项与问题，前端填入表单等待确认。相对日期以北京时间（UTC+8）为准，每次解析只使用本次输入，不自动携带整段聊天历史。
2. 确认表单后，网页通过 Vite 代理调用 `/api/plans`。API 调用共用 `plan_trip`，复用 CLI 的请求解析、高德地点查询、天气查询、Tavily 检索和模型规划。
3. 模型输出经 JSON 格式清理和原有行程校验；检查日期、地点 ID、活动时间、交通段连接及预算内部一致性。非法输出最多重试一次，仍不合法则返回失败。
4. 后端从通过校验的活动列表派生 `map_days`；前端只按这些数据绘制，坐标顺序为 `[经度, 纬度]`。成功路线按快照 parts 独立绘制；失败或无快照段不绘制连线。
5. 保存接口将已生成行程写入独立 SQLite 数据库；刷新后通过列表和 GET 重新打开已保存行程。单日编辑先校验再更新数据库，地图从编辑后的行程重新派生。

程序校验保证结构与内部一致性，不能证明开放时间、交通方式、费用估算或模型摘要的现实准确性；真实地点 ID 也不代表行程安排一定可执行。

## 验证与当前进展

语法检查不会发起外部请求：

```powershell
python -m compileall -q agents core tools memory commands main.py api.py
```

规划固定案例运行：

```powershell
python -m unittest discover -s tests -v
npm --prefix web test
npm --prefix web run build
npm --prefix web run lint
```

最近合并回归：主后端 135 项离线 unittest、Web 27 项测试、TypeScript/Vite 构建及 lint 通过。后端覆盖规划、解析、行程校验、路线、编辑定位和模型用量故障；前端覆盖交通、地图、照片、活动删除与交通编排。补齐 `sync/requirements.txt` 声明的 `qrcode==8.2` 后，手机同步 Python 29 项及 Node 状态、配对解析测试通过。测试不等于真实服务或真机全面验收。

真实浏览器案例覆盖生成、保存、重启后读回及地点编辑；青岛交通查询和整体路线显示已按限定范围验收。尚无自动化浏览器测试，也没有量化成功率、延迟或成本评测。

<details>
<summary>展开历史浏览器验证记录</summary>

真实浏览器案例已完成生成、保存、后端重启、刷新后重新打开及编辑首站地点；后端 GET 读回“九峰公园”，地图首站和六项地点顺序与行程一致。尚无自动化浏览器测试，也没有量化成功率、延迟或成本评测。

v0.6.0 回归中，真实台州行程输入“不想去合胜”后定位到“合胜广场”；点击“看看其他地点”可在地图选择候选，选中标点整体变橙色，原行程未被预览修改。旧的三个替换手填框已移除。另用可丢弃的两活动行程验证“直接去掉”：浏览器删除后只剩第二项，地图列表同步更新，后端重新读取也只剩第二项；测试记录已清理。

</details>

<details>
<summary>展开 v0.8.0 交通策略与验收边界</summary>

待查询段从request.preferences识别完整方式词，模型mode不代表用户明确偏好。默认直线距离≤800米先查步行，真实步行≤1200米且≤20分钟才采用，否则公共交通；符合已批准耗时条件时优先含地铁方案。明确无路线或缺城市编码才继续驾车，权限、配额、超时、解析异常停止替代。每段最多3次请求，非短距最多2次，不重试。公交几何兼容一层polyline对象及字符串，成功parts独立绘制。

真实验收限青岛一份行程，不能推广为所有城市或地铁偏好实测通过。复合/否定偏好尚非完整自然语言约束；路线更新不会自动重排活动，新公交耗时可能超过旧活动间隔。旧成功快照不会因打开或补全自动纠正。详情权限、配额及覆盖由实际账号和服务决定。隔离浏览器已验证取消分支、加载互斥、故障恢复及聊天刷新；青岛整体路线显示通过。原生确认弹窗人工取消、完整异步竞态、其他城市及逐坐标底图对照未覆盖，不据此承诺所有场景可靠。

</details>

## 当前限制

- 关键词搜索是字面包含匹配，英文区分大小写，不理解同义表达；列表按创建时间排序，更新不改变创建时间。
- 记忆不会自动注入每次请求。普通旅行任务是否检索记忆由模型结合提示词决定。
- 直接记忆命令不写入对话历史；更新或删除数据库不会同步清除历史中的旧信息。需要排除旧上下文时使用 `/new`。
- 失败历史恢复仅覆盖 `LLMError` 和步数耗尽，不撤销数据库写入、工具请求、执行记录或费用。
- 模型对记忆工具的写入行为依赖提示词，尚无独立的授权校验；执行记录中的 success 表示函数执行未抛异常，不保证业务成功。
- 无多用户隔离、自动总结或 TTL 遗忘；依赖未锁版本，`Ctrl+C` 和输入结束的退出处理暂缓完善。
- 规划校验检查结构及内部一致性，不证明活动开放时间、交通方式或费用估算的现实准确性；费用未知时总额保持未知，不能据此判断符合预算。
- wttr.in 仅在返回的日期范围内提供预报；范围外显示暂无可用预报。缺少资料或外部服务失败时，规划给出错误或限制说明。
- 普通 ReAct 对话的历史与记忆不会自动注入网页或 `/plan` 的规划流程；网页将每次解析出的需求字段合并并追问缺项，但还不是通用多轮 Agent。
- 仅已保存行程可跨重启读取；未保存行程及聊天消息、草稿、手动标题刷新后不恢复。选择已保存聊天会 GET 最新行程；读取失败保留旧快照并提示，本地编辑或路线操作期间不额外读取。
- 地点、天气、费用及网页摘要均为快照，不能作为实时票价、开放时间或具体活动依据。编辑地点后描述可能仍保留旧内容；浏览器案例中首站改为九峰公园后，描述仍写着室内展馆，用户选择暂不处理。
- 未实现账号、部署或预订支付；候选地点替换的自动草案与确认保存已接入，真实浏览器替换、刷新读回和地图同步仍待完整验收。
- 后端依赖未锁定，离线 API 模拟需要 httpx；当前 requirements.txt 未将其列为独立测试依赖。模型 JSON 解析失败会在后端日志记录截断的原始输出，分享日志前应检查其中的旅行需求内容。

## 开源许可

本项目采用 [MIT License](LICENSE)。

相同链接收藏：按去首尾空白后的完整URL匹配，重复新增返回已收藏提示，可查看原资料，不更新原内容/时间。编辑改成其他资料已用链接也会提示冲突；不解析短链或去追踪参数，旧重复记录保留且原链接不变时仍可编辑。
