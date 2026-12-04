# 本地 API 契约

仅供本地单用户使用。请求和响应均为 JSON，日期使用 YYYY-MM-DD，
响应中的活动时间由 jsonable_encoder 输出为 HH:MM:SS（当前业务输入使用分钟精度），
日期时间使用包含时区的 ISO 8601 字符串。地点经纬度分别使用 latitude、longitude 数值。

## 本地入口

- `GET /`：返回服务名称、前端地址和文档入口。
- `GET /docs`：FastAPI 自动生成的 Swagger UI，可手动调用接口。
- `GET /redoc`：接口阅读页面；`GET /openapi.json`：机器可读接口定义。

这些是 HTTP 路由，不生成本地 docs 文件夹。通过 Vite 的 `/api` 代理调用业务接口。

## POST /api/plans/parse

只解析自然语言需求，不查询旅行资料、不生成行程、不保存。会调用模型。

请求示例：

```json
{"text": "我想去杭州玩两天，美食为主"}
```

成功：200，示例响应（识别内容取决于模型）：

```json
{
  "fields": {
    "destination": "杭州",
    "start_date": "",
    "days": "2",
    "end_date": "",
    "travelers": "",
    "budget_cny": "",
    "preferences": "美食"
  },
  "missing": ["start_date"],
  "issues": [],
  "summary": "杭州，2 天，偏好：美食"
}
```

fields 的七个字段始终为字符串；缺失字段补空串，多余模型字段丢弃。
missing 标出 destination、start_date 或 days（天数与结束日期均缺失时）；
必填完整后，复用 parse_trip_request 检查并在 issues 返回问题。
存在缺失或问题时仍可返回 200，由用户补齐并确认表单；这不表示请求已可用于规划。
相对日期以北京时间（UTC+8）为准，每次只解析本次输入，不携带聊天历史。
空文本或不可解析的模型 JSON 返回 422，模型请求失败返回 502。

## POST /api/plans

请求字段：destination、start_date、days（或 end_date）、travelers、
budget_cny、preferences。前端传字符串，与现有 parse_trip_request
的输入格式一致；preferences 为逗号分隔字符串。

成功：200，返回以下结构示意（request、places、daily_plans 的字段见 core/trip_models.py）：

```json
{
  "plan_id": "服务端生成的不透明 ID",
  "itinerary": {
    "request": {},
    "places": [],
    "daily_plans": [],
    "estimated_total_cny": null,
    "generated_at": "含时区的 ISO 8601 时间",
    "web_evidence": "本次检索的编号、标题、URL 和摘要；旧行程可能为空"
  },
  "map_days": [
    {
      "day_number": 1,
      "plan_date": "YYYY-MM-DD",
      "stops": [
        {
          "order": 1,
          "place_id": "高德地点 ID",
          "name": "地点名称",
          "position": [120.15, 30.25]
        }
      ],
      "line": {
        "kind": "place_order_schematic",
        "label": "地点顺序示意线，非实际道路路线",
        "positions": [[120.15, 30.25]]
      }
    }
  ]
}
```

itinerary 由现有规划与校验流程生成。places 保留高德 place_id、
name、address、latitude、longitude、source、queried_at，以及可选 citycode；
citycode 仅保留高德 POI 返回的非空 ASCII 数字字符串（保留前导零），缺失或异常为 null；
旧记录缺字段按 null 读回，不从城市名或 adcode 推导；
daily_plans 保留日期、按顺序排列的 activities、transport_segments、
weather 和费用字段。地图按每天 activities 的顺序，通过 place_id
关联 places；相邻不同地点的坐标连线标注为“地点顺序示意线”，
不代表实际道路路线。
position 和 line.positions 中的坐标顺序均为 [经度, 纬度]；
按 stops.order 绘制标记。map_days 新增可选 segments，按相邻不同地点的活动顺序排列：
每项含 from_order、to_order、kind、parts、fallback_positions。
kind 为 route_snapshot 时，parts 保留快照中每个 mode 与 positions；各 part 独立绘制，不跨 part 连接。
kind 为 place_order_schematic 时 parts 为空；fallback_positions 和原 line 仅为后端兼容字段，前端不绘制示意连线。
失败、无快照或几何损坏时仅保留地点标记；旧响应没有 segments 时也只保留标记。
成功段按 parts 独立绘制，不跨 part 连接；步行绿色、驾车蓝色、公交紫色实线。
交通行对失败显示“该段路线不可用”，无快照显示“该段路线未查询”，隐藏原估计及失败详情；failure_reason仍保留于响应。成功继续显示距离、耗时、来源和查询时间。
地图展示已有快照不会触发路线查询。两端地点均有 citycode 时公交已接通查询，但真实公交端到端尚未验收。

生成成功后的行程暂存在当前服务进程内，但尚未标记为“已保存”。
本次 `preferences` 留空时采用本地默认偏好；显式填写时以本次值为准。

## POST /api/plans/{plan_id}/save

无请求体。成功：200，返回 {"plan_id": "...", "saved": true}。
将当前进程中已生成且通过校验的行程写入独立的 `data/trips.db`；
不接收客户端回传的行程内容。重复保存同一 ID 不创建副本。

## GET /api/plans

返回 `{"plans":[...]}`，只列出已保存行程的摘要。每项含 plan_id、destination、
start_date、days、generated_at、saved_at，按保存时间倒序排列。

## GET /api/plans/{plan_id}

仅能读取已保存的行程。成功：200，返回与规划接口相同的
plan_id、itinerary 和 map_days 结构；map_days 从读取的行程重新派生。
未知或未保存的 ID 返回 404。

## DELETE /api/plans/{plan_id}

永久删除指定行程。已保存的行程从 `data/trips.db` 删除；当前进程中未保存的生成结果也可按 ID 删除。
成功返回 `{"plan_id":"...","deleted":true}`；ID 不存在返回 404。删除后列表与按 ID 读取不再返回该行程。
前端仅在归档面板中提供此操作，确认后执行；删除无法撤销。

## PUT /api/plans/{plan_id}/days/{day_number}

只编辑已保存行程的某一天。请求提供当天完整的 `activities` 和 `transport_segments`：

```json
{
  "activities": [{"place_id":"已有地点 ID","description":"参观","start_time":"09:00","end_time":"10:00"}],
  "transport_segments": []
}
```

地点必须来自该行程已有 `places`；活动时间不得重叠；相邻活动换地点时交通段必须按顺序连接。
成功返回更新后的 itinerary 和 map_days；无效内容返回 422 且原行程不变，未知行程返回 404。
编辑不调用模型，不刷新地点、天气或网页资料；校验后会复用未变路线并查询需要更新的路段，可能增加高德请求及串行等待时间。当天及总费用置为未知。普通单日保存仍沿用原有更新方式，没有新增客户端指纹协议。

## GET /api/preferences、PUT /api/preferences

GET 返回 `{"preferences":["美食"]}`，未设置时为空列表。PUT 请求同一结构，
空列表可清除；最多 20 项，每项去除首尾空白后为 1–100 个字符。无效输入返回 422。
默认偏好与行程中本次实际采用的偏好分别保存，修改默认值不改写旧行程。

## POST /api/chat（v0.7.0 自然对话）

`core/chat_contract.py` 定义请求和响应结构。已生成行程的普通聊天消息
经此接口处理；明确的地点移除请求仍先走当前前端定位流程。

请求包含 `text`（本条用户消息）、可选 `plan_id`（当前行程）和 `history`
（按顺序排列的 `{role, content}`，role 只能为 `user` 或 `assistant`）。
响应以 `kind` 区分四种结果：

- `answer`：`{"kind":"answer","message":"..."}`，普通回答。
- `clarify`：`{"kind":"clarify","message":"..."}`，请求用户澄清。
- `edit_target`：含 `message` 和 `target`；`target` 指明从 1 开始的
  `day_number`、从 0 开始的 `activity_index` 及 `place_id`。后端用当前
  行程核对三者，目标不存在或不一致时返回 `clarify`，不修改行程。
- `edit_draft`：含 `message` 和 `draft` 的修改建议；`draft` 指明
  `plan_id`、生成时行程的 `source_fingerprint`、从 1 开始的 `day_number`、从 0 开始的 `activity_index`、
  `original_place_id`、`candidate_place_id`，以及拟替换当天的完整
  `activities` 和 `transport_segments`。

此协议检查响应的类型、必需字段和基本取值；确认接口还会按当前已保存行程重新核对地点、目标活动、时间、交通连接与行程指纹。`edit_draft` 不是保存指令；生成草案不写数据库，也不更新地图。

`POST /api/chat` 当前返回 `answer`、`clarify` 或已核对的 `edit_target`，不会在普通对话响应中返回 `edit_draft`；模型输出非法或模型调用失败返回 502。`plan_id` 未找到时返回 404。该接口只读取行程，不写数据库或更新地图。网页仍在本地内存保存聊天历史；未生成行程的新聊天继续使用原需求解析流程，尚未接入此自然对话接口。

## 行程替换草案与确认（v0.7.0）

`POST /api/plans/{plan_id}/edit-draft` 接收 `day_number`、`activity_index`、`original_place_id` 和 `candidate_place_id`，生成内部草案并返回 `edit_draft`。Agent 只建议新活动描述；程序沿用原行程相邻交通方式，生成不写入，也不查询交通路线。行程不存在返回 404；目标或候选无效返回 422；模型失败或响应不合规返回 502。

`POST /api/plans/{plan_id}/edit-draft/confirm` 接收前一步返回的 `draft` 对象，仅对已保存行程确认。后端先核对草案与当前行程，再更新编辑日路线，最后按原 source_fingerprint 条件更新；查询期间行程若变化则返回 422，不覆盖其他修改（已经发生的查询不会撤销）。成功返回 `plan_id`、更新后的 `itinerary` 和 `map_days`；过期或非法草案返回 422，行程不存在返回 404。Web 选定候选后点击“确认替换”，依次调用这两个接口，不单独展示草案或交通方式。

## 错误

输入无效：422，返回 {"detail": "可读的具体原因"}。
请求体类型等由 FastAPI 校验的错误可能返回 detail 数组，前端同时支持字符串和数组。
地点、天气、网页资料或模型服务失败：502，返回
{"detail": "可读的具体原因"}。不在响应中返回密钥。
未知或未保存的 plan_id：404。

## 保存边界

### v0.8.0 路线快照与生成、编辑边界

交通段新增可选 `route`，旧行程缺失此字段时按 `null` 读取，表示未查询。
非空快照含 `status`（`ok` 或 `failed`）、`source`、带时区的 `queried_at`、
`distance_meters`、`duration_seconds`、`parts`、`failure_reason`。
成功快照的距离和秒数必须为正整数，失败原因为 null；`parts` 至少一项，
每项含非空 `mode` 及至少两个 `[经度, 纬度]` 有限坐标的 `positions`。
失败快照必须有非空原因，距离和秒数为 null，parts 为空。
有成功快照时 `estimated_minutes` 必须等于秒数向上取整到分钟；失败时为 null。

新行程生成并校验后，后端逐段查询明确的步行、驾车方式，失败不阻断整份行程。
公共交通段在两端地点均有 citycode 时查询，传入两端编码及当天行程日期；缺编码或方式未支持时不发请求，返回带原因的失败快照。
成功预计分钟数来自路线秒数；失败清除原模型估计耗时。生成接口由此新增高德请求，
当前逐段串行查询，不自动重试。GET 和 /save 不重新查询；单日编辑与替换确认按下述规则更新路线。
地图按成功快照的 parts 绘制路线，失败或无快照仅保留地点标记，不绘制示意线；不重新查询。
模型生成结果和单日编辑请求中的 route 不作为可信事实接受。编辑先由 edit_day 重建并校验，再由后端从旧行程复用快照或发起查询：

- 同一编辑日内，起终点 ID 和归一化交通方式相同且旧 route 非空时，复用旧成功或失败快照，保留其原查询时间及对应分钟数；描述或活动时间变化不会触发重新查询。复用不代表实时交通信息。
- 新连接、端点或方式变化、旧 route 缺失时，清除输入快照和旧分钟数，按当前方式查询；成功按秒数向上取整，失败分钟数为 null。
- 删除中间活动形成的新连接不能复用被删除地点两侧路线；剩余原连接可复用。无交通段时不查询，其他天不重新查询。
- 公共交通待查询段在两端均有 citycode 时发起一次查询，传入当天行程日期；缺编码及不支持的方式不请求，生成带原因的失败快照。
- 草案生成不查询路线、不写数据库；替换确认在草案校验后更新路线，最终指纹条件写入保护保持不变。

旧行程原有 estimated_minutes 仍保留，但不能视为高德查询结果。
新增字段存于原 JSON，schema_version 仍为 1；旧版本程序不保证保留新字段。

已保存行程跨后端重启有效，未保存生成结果仅在当前进程暂存。
数据库位于被 Git 忽略的 `data/trips.db`，与 CLI 记忆数据库分开；记录含 `schema_version=1`。
本版支持按 ID 删除行程；没有账号或多用户隔离。

网页聊天标题、消息和草稿只保留在页面内存中。刷新后可通过列表与 GET 重新打开已保存行程，
不会恢复完整聊天或未保存草稿；重启后端不主动清除页面已有快照。

## 验证状态

截至 8.2.3.2，74 个后端离线 unittest 通过（路线服务和模型均使用模拟）；git diff --check 通过。新增验证覆盖编辑路线复用、变更重查、保存读回、草案不查询及查询期间并发更新拒绝覆盖。真实路线接口及编辑后的真实浏览器路线行为尚未验收。

历史真实浏览器案例已完成生成、保存、后端重启、刷新后重新打开和编辑地点；
后端 GET 读回首站“九峰公园”，地图首站及六项顺序与行程一致。编辑后活动描述仍写着原先的室内展馆，
用户选择暂不处理。没有自动化浏览器测试或量化效果评测。
Swagger UI 可以手动复现接口调用；执行解析或规划接口会产生真实外部调用和潜在费用。


### v0.8.0 验收补充

当前81项后端、10项前端离线测试通过。模拟浏览器检查覆盖实线方式配色、局部失败回退、日期切换及候选组件点选；一条真实步行查询成功并完成道路底图对照。项目作者报告新生成行程显示、保存及刷新读回正常，未提供该次详细快照。真实驾车/公交与编辑重查尚未单独验收；公交城市编码和旧行程主动刷新未实现。以上补充优先于历史步骤的待验状态，不表示版本已发布。


### 8.2.3.5a 公共交通查询接入补充

明确方式公交、公交车、公共交通、地铁、bus、subway、metro、transit统一调用公共交通接口，保留原方式文本；归一化兼容大小写及首尾空白。按接口返回顺序选首个距离、耗时和分段几何均通过校验的公共交通方案，跳过损坏及暂不支持的方案；每段单次查询、不重试、不自动改成打车；标为地铁不保证返回方案只含地铁。铁路/出租车混合或几何不完整仍返回失败。尚无地铁优先、合理性筛选或有限替代查询策略。既有失败快照继续复用，不自动补全旧行程。90项后端离线测试通过，真实公交响应、城市编码有效性和端到端未验收。


8.2.3.5b补充：所有公交方案均不可用时返回无距离、耗时和几何的失败快照；不拼接残缺方案。步行及驾车仍取第一条方案。92项后端离线测试通过，未新增网络请求，真实公交兼容性仍待验收。


### 8.2.3.5c 公共交通地铁偏好（当前规则）

同一次公交请求将AlternativeRoute设为5，最多返回5条方案；不增加请求次数。先排除距离、耗时或几何无效的方案，再取耗时最短者作为基准。实际采用的首条busline的type为“地铁线路”时判为含地铁方案，不根据名称猜测。含地铁方案相对基准额外耗时同时不超过900秒且不超过25%时优先，多个符合者取耗时最短；无符合者取全部可用方案中耗时最短者，同类耗时相同保持接口顺序。类型缺失仍作为普通公共交通候选。以上替代此前首个可用方案规则，尚无步行距离、换乘上限或方式替代。93项后端离线测试通过，真实公交未验收。


### 8.2.3.5d 有上限的交通替代查询（2026-11-27）

仅公共交通段启用替代：起终点球面直线距离不超过800米时先查步行，真实步行距离不超过1200米且耗时不超过1200秒则采用；否则查公共交通。公共交通明确无可用方案或缺城市编码时最多再查一次驾车道路，成功将方式改为“打车”；步行替代成功改为“步行”。明确步行、打车及自驾只查原方式。直线距离只用于查询选择，不展示为道路距离。每段至多3次请求，非短距离至多2次，不重试，不新增车费或接驾耗时。

RouteSnapshot末尾新增可选failure_kind：no_route表示明确无可用方案；blocked表示权限、配额、参数或其他服务拒绝；unavailable表示超时、网络或响应异常。旧快照缺字段读回None。失败分类不通过原始错误文本判断；只有no_route允许继续替代，blocked、unavailable及未知分类停止。缺城市编码直接跳过公交请求；非路线计算类拒绝保守停止。失败仍无距离、耗时和几何；全部失败保留原方式并显示不可用。生成和编辑待查询段共用规则，已有快照复用不变，旧行程不会自动补全。

本步局部修改core/trip_routes.py、core/trip_models.py、tools/amap_route_tool.py、web/src/types.ts及对应离线测试；96项后端离线测试、前端build和git diff --check通过。测试禁用dotenv并阻止真实HTTP请求，覆盖阈值边界、调用顺序和上限、明确方式保持、错误停止、失败分类往返及旧快照兼容。未改Agent代码或新增UI入口，未读取环境文件、调用真实业务服务或修改业务数据库。真实业务验收、旧行程补全入口及公交步行/换乘约束仍未完成。


### 8.2.3.6a 已保存行程主动补全交通（2026-11-27）

新增POST /api/plans/{plan_id}/routes/complete，无请求体，仅处理已保存行程，未知ID返回404。整份行程仅补查失败或无快照的交通段，成功快照保留；沿用当前方式策略及每段至多3次请求，不调用模型或补查地点编码。查询后按原行程指纹条件保存，期间发生修改或删除返回409，不覆盖并发结果，已发生的查询无法撤销。成功返回plan_id、itinerary、map_days，仍失败的段保存失败快照。

已保存行程详情交通区域新增“补全交通”，执行时禁用并显示“补全中…”，编辑表单打开时禁用，当前编辑保存与补全互斥。成功保存后才更新展示；打开、刷新或普通保存不自动补查。缺城市编码的旧公交段仍只能按既有步行/打车替代策略处理，不代表旧公交编码恢复。

局部修改core/trip_routes.py、api.py、core/trip_store.py及前端API/App/行程组件，新增tests/test_route_completion.py。旧JSON指纹比较补齐citycode与failure_kind默认值，避免新增可选字段导致旧记录误报冲突，保留原事务及原JSON条件更新。99项后端离线测试、10项前端测试、build、lint和git diff --check通过；覆盖成功不查、失败/缺失查询、旧JSON保存读回、并发编辑拒绝覆盖及404不查询。测试禁用dotenv和真实HTTP请求，业务数据库未修改，未调用真实服务或修改Agent。按钮状态仅代码检查及类型构建通过，真实浏览器交互尚未验收。


### 全部行程统一驾车语义（2026-11-27）

本规则适用于所有目的地和地图，青岛仅为此前验收案例。TransportSegment在构造及旧记录读回时将打车、出租车、taxi（忽略大小写与首尾空白）归一为驾车；公共交通替代道路成功也写驾车。前端兼容旧响应统一展示驾车。现有真实几何及成功快照复用规则不变，不批量改写业务数据库；打开、刷新不自动查询，旧缺失或失败段由补全交通显式触发。

局部修改core/trip_models.py、core/trip_routes.py、core/trip_store.py及前端格式化/展示与测试。条件写入的旧记录指纹同步归一交通别名，避免旧别名读回后误报冲突。100项后端、11项前端测试、build、lint及git diff --check通过，含旧taxi记录读取不写库及条件保存测试。验证禁用dotenv和真实HTTP请求，未调用真实业务或修改业务数据库、Agent功能。前述打车表述作为历史记录保留，当前统一称驾车，不代表真实公交或所有城市均已实测。


### 8.2.3.7 待查询段统一交通策略（2026-11-27，离线验证）

生成、编辑待查询段及显式补全失败/缺失段共用request.preferences选择策略，不再将模型segment.mode视作用户明确偏好。完整方式词（沿用MODE_ALIASES，忽略大小写及首尾空白）一致指向步行或驾车时，仅查询指定方式；公共交通或未识别明确偏好时执行已有距离策略。多个已识别方式冲突时回到默认策略；复合、否定表达不做包含匹配，例如“不自驾”“自驾游”不会识别为明确自驾。这是当前有限识别边界，并非完整自然语言偏好理解或禁止驾车约束。

无明确偏好时，模型写驾车、步行或旧“打车约10分钟”均不能绕过策略：直线<=800米先查步行，真实<=1200米且<=1200秒才采用，否则公共交通；公共交通明确无方案或缺citycode时才尝试驾车。沿用既有地铁优先、每段最多3次/非短距最多2次、不重试及故障停止规则，未增加阈值。已查询段输出统一为步行、公共交通、驾车；失败默认标为公共交通，失败事实仍以快照为准。

局部修改core/trip_routes.py及tests/test_trip_routes.py。102项后端离线测试及git diff --check通过；测试禁用dotenv加载并阻止requests/httpx真实HTTP。覆盖三个入口、模型方式不能越过默认策略、精确偏好与冲突/复合边界、既有阈值及故障停止、成功补全快照不变。没有重跑前端测试/build/lint，未改Agent、UI、业务数据库或调用真实服务，未重启服务。

编辑仍复用同连接和归一化方式的旧成功/失败快照；补全仍保留所有成功段。因此本步只修待查询段，不纠正旧成功但不合策略的路线。旧城市编码补齐、重新规划范围与入口、运行服务版本、页面同步及真实公交验收仍待后续审核；v0.8.0未完成。docs保持忽略，采用追加并比较实际文本。


### POST /api/plans/{plan_id}/routes/replan

无请求体，仅处理指定的已保存行程。显式重新查询全部交通段，包括已有成功快照，复用生成入口enrich_trip_routes及当前request.preferences交通策略；不调用模型、不补查地点城市编码、不改变活动、日期、地点、预算和网页资料。每段沿用最多3次、非短距最多2次请求及故障停止规则。成功保存新快照与分钟数；失败以新失败快照替换旧成功几何，分钟数为null，地图保留标记、不绘制示意线。

查询前记录行程指纹，查询后条件保存；期间被编辑或删除返回409，不覆盖其他结果，已经发生的查询无法撤销。未知或仅在内存未保存的ID返回404且不查询。成功返回plan_id、itinerary、map_days，结构与补全接口一致。现有routes/complete继续只补查失败/缺失段并保留成功快照；GET、打开、保存不自动重新规划。本步未增加前端入口。缺citycode仍按既有规则跳过公交，重新规划不能保证旧行程获得公共交通。


### 8.2.3.9 按POI ID查询城市编码适配器（2026-11-27，离线验证）

新增tools/amap_place_tool.py的query_amap_citycode：单个非空ASCII字母数字POI ID，调用GET https://restapi.amap.com/v3/place/detail，参数为key、id、output=JSON，固定timeout=(5,10)，单次请求不重试。仅接受唯一且ID完全匹配的POI；有效citycode为非空ASCII数字字符串，保留前导零。空pois或匹配POI缺失/无有效编码返回None，不从名称、坐标、adcode推导。ID不匹配、多结果、损坏响应、服务拒绝、HTTP/网络/超时及JSON错误抛脱敏异常，不透传原始正文、URL或Key。输入无效或缺Key不请求。

官方文档核对来源：https://lbs.amap.com/api/webservice/guide/api/search 的ID查询章节。当前文档明确使用单个id，结果结构引用关键词搜索；并提示无法获取POI详情时需要联系商务申请高级权限。本次仅读取公开文档，未调用真实地点详情服务，账号权限及返回citycode仍未实测。

新增5项含子案例的离线测试，110项后端测试及git diff --check通过。测试禁用dotenv并阻止requests/httpx真实HTTP。函数尚无业务调用方，不保存、不改变地点/路线、不新增API/UI，不修改Agent或业务库，未重启服务。旧编码补齐编排及条件保存入口仍需后续审核，v0.8.0未完成。docs保持忽略，追加后比较实际文本。


### POST /api/plans/{plan_id}/places/citycodes/complete

无请求体，仅处理指定已保存行程。收集全部交通段端点，按places顺序对来源严格为amap、citycode为null的端点POI ID去重，每个ID最多调用一次详情适配器，不重试。已有编码、未被交通引用的地点及非amap地点不查询。只补写有效citycode，保留名称、地址、坐标、原queried_at及全部活动和路线快照，不调用模型或交通查询，不自动重新规划。

无结果或无有效编码保留缺失并继续；服务拒绝、超时、损坏响应、ID不匹配、无效ID或缺Key立即停止，返回502，整次不保存，已发生查询无法撤销。按查询前指纹条件保存，并发修改或删除返回409；未知或未保存ID返回404且不查询。

成功返回plan_id、itinerary、map_days，以及completed_count（本次成功补齐的唯一ID数）、missing_count（全部交通端点仍缺编码的唯一ID数，包含非amap来源）。无待查端点返回计数0且不发外部请求，仍核对指纹保存。保留原queried_at表示原地点快照时间，不表示本次编码查询时间。本接口尚无UI入口，详情权限和真实响应仍未验收。


### 8.2.3.11 前端交通重新规划入口（2026-11-27，离线验证）

已保存行程交通区域在“补全交通”旁增加“重新规划交通”。点击先确认“将重新查询整个行程的交通路线，已有路线也会更新。继续？”，取消不请求。确认后依次补齐端点citycode、重新规划全行程交通。补齐保存结果先更新至发起操作的聊天；missing_count>0时停止并提示缺编码，不请求重规划。补齐失败停止；重规划失败保留地点资料更新并提示两步保存状态。处理中显示“处理中…”，与补全/当天编辑互斥，路线操作使用同步ref锁阻止重复点击。原补全语义保留，不新增独立编码按钮或修改布局。切换聊天仍有既有全局notice范围限制；本步未修handleSelect不GET问题。

局部修改web/src/api.ts、App.tsx、PlanResultView.tsx、ItineraryView.tsx，新增routeReplan.ts编排函数及4项离线测试。15项前端测试、build、lint和git diff --check通过；覆盖取消、调用顺序、分步更新、缺编码停止、两阶段故障。锁与禁用状态经代码检查/构建，尚无自动化组件或真实浏览器交互验收。未改后端/Agent或调用真实行程接口，未读取环境文件、重启服务或改业务数据库；后端测试本步未重跑。详情权限、真实公交与浏览器显示仍待明确授权验收，v0.8.0未完成。docs追加后比较实际文本并保持忽略，未提交/推送/发布。


### 8.2.3.12 路线解析失败停止替代（2026-11-27，离线验证）

修正tools/amap_route_tool.py：明确空方案列表仍为no_route；有方案但全部因距离、耗时、几何、暂不支持的混合分段等无法采用，或路线容器损坏时归为unavailable，不再伪装为明确无路线。适用于公共交通及道路解析失败，不改变已明确服务错误码的分类。同一响应后续有效候选仍可采用。unavailable沿用既有策略停止后续驾车替代，不新增请求或重试；失败无几何、距离和耗时。

118项后端离线测试及git diff --check通过，新增容器损坏分类测试及真实适配器串联默认策略测试：损坏公交方案只发一次公交请求；明确空公交仍允许随后一次驾车请求。既有候选选择、地铁偏好与阈值回归通过。测试禁用dotenv并阻断requests/httpx真实HTTP，未修改Agent/UI或业务数据，未重启服务、重查青岛或调用真实接口。公交真实嵌套字段兼容问题仍待定位，本步只修错误分类；v0.8.0未完成。docs追加并比较实际文本、保持忽略，未提交/推送/发布。


### 8.2.3.13 公交嵌套几何兼容（2026-11-27，离线验证）

真实单段诊断已确认栈桥景区→八大关风景区公交响应的步行steps及buslines中，polyline值为{"polyline":"经纬度点串"}对象；当次5个候选中检查到的内层点串均通过现有坐标校验。此前字符串限定导致整个候选失败，不能归因于公交权限或城市编码不可用。诊断仅一次公交查询，无保存或驾车请求；不将该响应结构核对记为完整路线/地图验收。

局部修改tools/amap_route_tool.py，公交分段通过_transit_part仅解包一层明确polyline字段，同时兼容原字符串。复用原坐标校验、保持parts独立，不跨段拼接；不改道路模式解析、地铁偏好、阈值或请求次数。缺字段、异常类型、过深嵌套、损坏坐标仍拒绝整个候选，后续有效候选可采用；全部无法解析仍为unavailable并停止替代。

新增3项含子案例测试，121项后端离线测试及git diff --check通过，覆盖步行/公交字符串与对象混用、独立parts、备选线路不拼接、损坏方案无部分几何泄漏、后续有效候选、道路格式不扩展。测试禁用dotenv并阻断requests/httpx真实HTTP。本次实现未重查真实接口、修改业务数据、重启服务或改Agent/UI；前端检查未重跑。真实解析成功、保存及地图显示仍待后续明确授权验收，v0.8.0未完成。docs追加后比较实际文本并保持忽略，未提交/推送/发布。
# v0.11.0 Web 确定性工作流补充

用量UI补充：解析、生成、聊天及替换草案请求可带UUID格式的X-Conversation-ID；该值只作本地对话分组，绝非用户身份。GET /api/usage/conversations/{UUID} 返回summary（calls/input_tokens/output_tokens/unknown_calls/reconciliation_calls）、最近100条calls与truncated；每条call新增requires_reconciliation。超过一小时仍为pending的调用标为待核对，数据库原始状态保持pending，不自动推断服务商是否已计费。累计涵盖全部匹配记录，null用量仅统计已知部分。当前无账号鉴权，仅适用于既有本地单用户运行方式；不得直接作为多用户商业账本接口。旧记录新增conversation_id列为null，不猜测归属。刷新页面重建聊天ID时不恢复历史用量归属。

模型记录补充：经 Web 中间件处理的响应增加服务端生成的 `X-Request-ID`，不接受客户端伪造归属；业务 JSON 结构不变。模型调用持久化至独立 SQLite model_usage.db，可通过 core.model_usage.list_calls 本地查询，无新增 HTTP 查询接口。每次 generate 独立 call_id，规划修复和 ReAct 多轮分别记录。用途区分 requirement_parse/planning/conversation/travel_tool_reasoning/edit_description，CLI 暂为 cli.unspecified。

记录状态 pending/succeeded/failed 指客户端调用状态，不等于行程校验、保存或扣积分状态；客户端返回文本成功而后续JSON校验失败时，调用仍为 succeeded。网络异常用量可能未知；有响应但无候选答案时仍保留返回用量。进程中断保留 pending，不自动推算消耗。SDK内部自动重试暂按一次generate聚合耗时，不保证逐次物理HTTP尝试可见；计费前须与服务商账单核对。数据库写入失败会抛错：开始记录失败不调用模型，完成记录失败可能已产生消耗，不能安全地自动重试业务。保留 pending 以便后续核对。用户归属、价格版本、积分流水及幂等扣费均未实现。

`POST /api/chat` 在加载行程后、创建模型客户端前，先尝试与 Web 相同的有限编辑地点匹配：明确编辑词之后的地点全名、去后缀简称或至少两字的最长连续片段。唯一活动返回既有 `edit_target`；多个活动（含跨日重复地点）返回 `clarify`；无法匹配或非编辑表达保留原模型分支。不写行程，不改变响应结构；有限匹配不代表通用语义理解。

`POST /api/plans/{plan_id}/edit-draft` 将交通连接和使用原描述的单日结构校验放到模型建议之前；结构无效返回 422，不创建模型客户端。结构通过后才生成描述，再校验最终草案。草案生成仍不写库、不查询路线，确认保存行为不变。
## v0.10.0 本机Web与手机只读同步

独立同步服务，不属于主业务FastAPI端口。Web开发代理`/mobile-sync/*`→127.0.0.1:8766，启动见sync/README.md。

- `GET /mobile-sync/session`：返回本机控制CSRF令牌，no-store，不用于手机认证。
- `POST /mobile-sync/pair`：`{plan_ids: string[]}`，1至20个不同已保存ID；严格Origin/CSRF/Host检查，通过只读SQLite事务选择并建立USB反向通道后返回`{svg,fingerprint,expiresAt}`。二维码180秒、一次性，重新生成使旧码失效。
- `POST /mobile-sync/selection`：同样的选择输入和安全检查，刷新内存快照；返回`{count}`，不要求已有手机令牌、不自动写手机。不刷新配对窗口。
- `POST /mobile-sync/status`：返回`{active}`表示当前配对窗口可用，不代表手机已成功保存资料。
- 手机`POST /pair`：沿用一次性秘密换原生设备令牌。
- 手机`GET /sync/collection`：必须Bearer认证，返回`{protocol_version:1,collection_version:1,plans:[...]}`。每份plan含`protocol_version/schema_version:1,plan_id,revision,read_only:true,itinerary`；只有明确选中项，最多8MiB。只读服务不暴露业务API或PUT上传接口。

手机检查只预览；用户确认后以一次SQLite更新合并整个批次，按plan_id更新，未选中资料不删除。网络/校验/本地保存失败保留旧资料。电脑快照更新仅由Web显式选择动作触发，不自动重新查询地图/天气或模型。资料、令牌、二维码不得记录在访问日志中。

## 资料收藏接口

### 补搜、地点核对与草案保存

`POST /api/materials/draft` 接收 `analysis_id`，按当前分析提供的确认地点和资料生成一次草案。结果包含新 `plan_id`、`itinerary`、按日和活动位置排列的 `citations`、仅包含已引用编号的 `sources` 及 `unresolved_gaps`。分析过期或正在生成返回 409，缺少确认地点或资料返回 422，模型失败或输出校验失败返回 502。

使用 `POST /api/plans/{plan_id}/save` 显式保存草案，保存暂时失败返回 503，可用同一 ID 重试。保存后 `GET /api/plans/{plan_id}` 在 `itinerary.material_snapshot` 返回生成时引用的来源、活动和未解决缺口。旧行程该字段为 `null`。快照与当前关联资料独立，修改收藏或编辑行程后仍保留生成时记录。

`POST /api/materials/places` 接收 `analysis_id`、`keyword`。地名必须出现在本次采用片段或旅行偏好中，按分析的目的地查询高德。同一分析最多查询三个不同地名，重复查询返回缓存。结果为 `candidates`、`no_match` 或 `failed`。`PUT /api/materials/places/choice` 另传本次候选 `place_id` 确认，传 `null` 撤销。选择仅保存在当前分析的内存记录中。

`POST /api/materials/supplement` 接收分析返回的 `analysis_id` 和整数 `max_searches`（0–3）。当前进程最多保存 100 份分析，有效期 15 分钟。未知、过期或并发执行返回 409。首次执行的预算和结果对该分析生效，重发返回已有结果。响应含 `search_calls`、逐查询的 `queries`（策略、状态、候选及原因）、原始 `unresolved_gaps` 和 `verified: false`。

### 显式资料检索

原 `POST /api/materials/retrieve` 保留为只检索接口；网页已保存旅程的关联资料面板现使用下方analyze接口，显式选择ID尚无网页入口。结果仅当前页面展示，不接生成或保存。刷新资料、切换旅程或需求变化后旧结果失效；丢弃响应不代表取消服务端模型调用。

`POST /api/materials/retrieve` 输入对象：`trip` 为现有规划表单字符串字段（destination/start_date及days或end_date等），可选 `plan_id`、`selected_material_ids`（最多100个ID），必须显式提供 `max_calls`（整数0—10）、`max_input_chars`（整数1—20000）、`max_output_chars`（整数1—4000）。未知顶层字段拒绝。上限为初始工程防护，可后续调整，不是费用/Token预算保证。

候选仅指定旅程关联或显式选择的资料，未知旅程/选择ID为404，非法请求422。先筛读取状态，逐份判断并验证连续原文，返回 `{snippets:[{material_id,title,text,source_url}],excluded:[{material_id,reason}]}`。不自动读取、补搜或保存行程，不返回有效独立资料数。空候选/全不可读/零额度不创建模型客户端。完整输入（提示+序列化数据）超限整份跳过；响应长度在收到后检查，不能防止服务商已产生输出费用。

调用目的标记material_relevance；一般模型失败作为relevance_failed返回，其他成功资料保留；用量账本失败中止整次请求502，配置错误502，错误详情不回显。max_calls统计generate次数，SDK重试仍属客户端策略，非HTTP请求数保证。未接规划；新提示词完整6例合成短文真实回归通过，长文和广泛稳定性未验，GET不触发该操作。

### 显式资料分析与独立计数

2026-12-03缺口扩展：analyze可另传`max_coverage_calls`（严格整数0/1，默认0）、`max_coverage_input_chars`（1—20000，默认20000）、`max_coverage_output_chars`（1—4000，默认4000）。旧调用默认不追加模型请求；网页显式传1，最多3次相关性+3次关系+1次覆盖，共7次generate，点击前提示。所有限制在首次模型调用前校验。

响应新增`coverage_calls`、`coverage:{requirements,checks,reason}`及`gaps`。requirements按trip.preferences逐项保留原文，status为supported/missing/uncertain，supported必须有本次相关片段证据；其他状态证据为空。checks的kind为key_fact/conflict/place_ambiguity，每项必须有证据，conflict至少两份资料。证据为`{material_id,quote}`，连续逐字匹配本次相关片段，拒绝遗漏/重排需求、越界及伪造引用。语义正确性仍依赖模型，未判断事实时效或官方真实性。

gaps项为`{kind,need,evidence}`：insufficient_materials（采用集独立数少于3）、relation_unresolved/relation_conflict、retrieval_incomplete、coverage_unresolved、need_missing/need_uncertain、key_fact/conflict/place_ambiguity。数量>=3也独立检查偏好和关键事实；不返回“资料充分”保证。无片段不调用覆盖模型，偏好标本次缺依据；未读/失败/限额等保留检索不完整。覆盖超长/额度0/失败/非法输出保留coverage.reason并输出覆盖待判断，原检索/计数保留；账本故障502。没有偏好时仍可检查关键事实；覆盖模型只见相关片段，不见全文，片段外事实不能视为已核实。

网页显示“待补充与核实”、逐项需求依据及待核实原文；本组只输出缺口，不执行搜索、地点核对或修改行程。离线测试与合成浏览器通过；提示词明确需求信息与事实/地点可靠性分开、泛指类别缺地址不自动构成具体地点歧义，修正后的4例固定真实覆盖回归全部通过，不代表未见样本/长文稳定性或事实已核实。

`POST /api/materials/analyze` 串联相关性检索、仅相关ID配对和保守计数。网页已保存旅程的关联资料面板提供“分析关联资料”按钮，使用当前trip和plan_id，每阶段最多3次、每次输入20000/输出4000字符，点击前提示可能产生费用；最多6次generate，不含底层SDK重试。独立于原retrieve接口，不在GET、收藏、读取或关联时自动调用。

页面显示本次采用集去重数或“独立资料数量待判断”、冲突/未完成原因、原相关片段与来源、未采用资料；可展开逐对关系和双方原文。明确数量不代表覆盖充分，结果不修改行程。分析中禁重复提交，刷新/切旅程丢弃旧响应；需求变化按当前请求key重建组件使旧结果失效（代码路径，未单独浏览器模拟需求编辑）。桌面合成API浏览器验收通过计数0/2、待判断/冲突、引用/来源、失败重试及慢响应切旅程/刷新；另有4例合成短文真实关系验收通过，手机专项暂缓。

输入沿用 `trip`、可选 `plan_id` / `selected_material_ids` 的范围并集规则，显式选择最多100个ID；关联与选择合计超过100份候选返回422，不静默截断。以下六个限制全部必填，拒绝布尔值、字符串数字和未知顶层字段：

| 字段 | 整数范围 |
| --- | --- |
| max_relevance_calls / max_pair_calls | 分别0—10 |
| max_relevance_input_chars / max_pair_input_chars | 分别1—20000 |
| max_relevance_output_chars / max_pair_output_chars | 分别1—4000 |

两阶段额度不挪用，总generate次数不超过两者之和；不是底层HTTP次数、Token或费用保证，SDK重试沿用客户端策略。范围/参数错误422，未知旅程或选择资料404；空候选、全不可读、零相关性额度或全部输入超长时不创建模型客户端。

返回JSON结构（嵌套元组均为数组）：

```json
{
  "retrieval": {"snippets": [], "excluded": []},
  "pair_batch": {"pairs": [], "excluded": [], "attempted_calls": 0},
  "count": {
    "independent_count": 0,
    "reason": null,
    "relations": {"groups": [], "pairs": [], "excluded": []},
    "excluded": []
  },
  "relevance_calls": 0,
  "pair_calls": 0
}
```

`retrieval` 沿用retrieve输出和原始排除原因。`pairs`项为 `{left_id,right_id,result:{assessment,reason,excluded}}`；明确assessment包含输入双方ID、status、left_quotes/right_quotes，引用为各自正文原文，uncertain引用为空；未判断assessment为null并保留原因。`groups`项为 `{material_ids,status,conflict_pairs}`，status为same_article声明组、conflict或unresolved单份。组内“不同信息”声明造成冲突，不自动选边。

`independent_count` 仅描述本次已采用的相关资料集，多个片段同ID只计一次。同篇计一组；所有相关对明确且无冲突才返回条件性整数，否则为null，reason为relation_unresolved或relation_conflict。0/1份无需关系调用。同篇传递组内缺失/待判断也不确认精确数。数量不代表候选全集已判断，必须结合retrieval.excluded中的失败、超限和待判断原因使用；count.excluded中的no_relevance_evidence只表示本次未纳入，不断言无关。未读/失败/空正文原排除原因保留；不据数量达3声称覆盖充分、事实可靠或停止补查。

相关性单份模型失败保留relevance_failed并继续；关系调用失败保留pair_failed，后续对为pair_not_run_after_failure，不追加调用。非法输出、超长响应和待判断保留对应对的状态。账本故障或配置错误中止整次请求502，错误内容不回显。用量目的material_analysis，响应带X-Request-ID；返回两阶段实际generate次数，关系阶段与pair_batch.attempted_calls一致。不自动读取、补搜、创建/修改收藏关联或保存行程。只使用本次候选/需求内存副本，没有持久化引用快照。4例合成短文真实关系语义验收通过，不证明事实、长文或私人资料端到端能力。

- `GET /api/materials/{id}/plans` 返回 `{ "plans": [...] }`，仅列仍存在的已保存旅程摘要。
- `PUT /api/materials/{id}/plans/{plan_id}` 输入 `{ "linked": true/false }`，返回最新关联旅程；必须为布尔值，否则422。关联未知旅程/资料404；取消不存在的关联幂等成功，允许取消已删除旅程的残留关系。
- 独立多对多关联表不改动资料或行程，关联不触发读取/外部服务。已删除旅程的残留ID仅被隐藏，暂未做跨库清理。

- `POST /api/materials/{id}/read` 显式读取，返回更新后的资料；404不存在，409表示读取期间原始链接/正文已改变。提取故障以200及 `read_status=failed` 返回并保留原输入。
- 返回新增 `read_status`（unread/ready/failed）、`read_text`、`read_error`、`read_at`。有粘贴正文优先本地读取，否则Tavily extract一次，无自动重试/搜索/模型。正文最大100000字符，超长拒绝；错误脱敏。
- 修改url/content重置读取字段，标题/备注/归类修改保留结果；读取结果按原始url/content条件写入，避免慢请求覆盖已改内容。读取中为当前页面临时状态，重载后可再次显式触发。

- `GET /api/materials/folders` 返回 `{ "folders": [{ "id": "…", "name": "…" }] }`。
- `POST /api/materials/folders` 输入 `{ "name": "青岛" }`，创建成功201；名称去首尾空白后1–60字符，同名或非法名称422。
- 资料返回新增 `folder_id`，为null表示未分类。新增/编辑可传有效文件夹ID或null；编辑省略此字段保留原归类，不存在的文件夹422。旧数据库自动增加可空字段，保留全部原资料。

- `GET /api/materials`：返回 `{ "materials": [...] }`，按修改时间倒序。
- `POST /api/materials`：创建资料，成功201；输入 `title`、`url`、`content`、`notes`，返回完整资料。
- `PUT /api/materials/{id}`：完整替换可编辑字段；成功200，不存在404。
- 标题必填且最多200字符；url/content至少一项非空，url仅HTTP/HTTPS且不含账号密码；正文最多100000字符、备注10000字符、URL4096字符。错误422。
- 返回字段另含 `id`、`created_at`、`updated_at`。数据保存在本机 `data/materials.db`，不与行程库混写。保存/列表不发起网页读取、模型或搜索调用；读取需显式调用read接口，关联使用plans接口。

### 同链接收藏冲突

POST /api/materials 或 PUT /api/materials/{id} 的新链接与已有资料完整URL（去首尾空白）相同时，返回409，detail为 {code: "duplicate_url", material: 已有资料对象}。事务内串行检查防止并发重复新增；不更改原记录、时间或关联。原链接未变化的编辑保留兼容性，旧重复不自动合并。空URL的文本收藏不受此规则限制。
