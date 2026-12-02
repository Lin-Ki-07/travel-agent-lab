# 电脑与安卓只读同步

通用实现公开，运行数据留在本机。独立 FastAPI 服务不导入业务 API、不加载 dotenv、不调用模型/地图/搜索。

当前推荐入口为下文“Web联动只读收尾”：从Web勾选行程并扫码下载。前面的独立二维码/合成命令保留为历史实验入口。

## 能力与边界

- 一次性180秒配对窗口、最多5次错误尝试；新码替换旧码，成功后不可复用。
- 电脑回环网页生成二维码；安卓扫码并人工核对证书指纹，保持系统主机名验证。
- 合成样例支持 revision、SQLite事务条件更新、持久请求ID与幂等重试、冲突拒绝覆盖。
- 完整行程快照只读下载；`export_snapshot.export_selected`通过只读SQLite连接导出明确选中的唯一记录，不自动调用。
- 手机设备令牌经Android Keystore AES-GCM保护，绑定电脑端点与指纹，不返回JavaScript。
- 电脑令牌目前仅内存保存，服务重启后需重配。每次启动生成新证书；旧独立实验30分钟停止，正式`run_web_usb`持续运行到手动停止或进程退出。
- 手机行程SQLite尚未加密，不能视为已完成正式安全存储验收。

## 安装与USB二维码配对

Python 3.10+，Node 24（测试直接加载TypeScript），Java 21，Android SDK。安卓构建见[手机说明](../mobile/README.md)。在本目录执行：

```powershell
python -m pip install -r requirements.txt
python -m server.run_qr_usb --adb adb
```

`adb`需在PATH，也可用`--adb`指定自己的SDK可执行文件。连接一台已授权USB调试的手机，在终端输出的本机页面点击生成二维码。手机管理配对→扫描电脑二维码→核对指纹→确认，再选择下载。首次扫码需相机权限。二维码不代替数据通道，USB断开时无法同步。

默认只开放合成样例。若已明确选择并批准传输某份兼容快照：

```powershell
python -m server.run_qr_usb --adb adb --snapshot runtime/selected.json
```

仓库不提供真实快照。导出函数需调用者显式传入数据库、目的地和输出路径；匹配多条或未知顶层字段会拒绝。勿将真实快照写入源码、APK资源或测试夹具。`runtime/`已忽略。

`run_local`保留控制台配对文件方式，需要事先显式创建runtime证书。`run_lan_trial`为暂缓的LAN实验入口，需明确提供RFC1918接口CIDR及`--approved-personal-network`，仅允许同子网来源，不改防火墙；Wi-Fi全链路尚未验收，不作为推荐运行入口。旧的个人USB文件推送脚本未迁入；使用二维码入口替代。

## 验证

以下均在本目录执行；只使用临时合成数据：

```powershell
python -m unittest discover -s tests -v
node tests/test_mobile_state.mjs
node tests/test_pair_payload.mjs
```

TLS Java测试从JAVA_HOME或PATH找JDK，缺失时明确跳过；完整验证需Java21。浏览器二维码闭环还需Playwright及浏览器、已构建安卓依赖中的ZXing 3.4.1核心：

```powershell
$env:PYTHONPATH=(Get-Location).Path
# JAVA_HOME指向Java21；Playwright须能被Node找到（本地安装或NODE_PATH）
# 可选BROWSER_CHANNEL=msedge，否则使用Playwright Chromium
python tests/qr_browser_check.py
```

浏览器测试渲染合成二维码并交由ZXing解码，再验证HTTPS配对、下载、旧码失效与过期隐藏；临时二维码/秘密随测试临时目录清理。测试浏览器并不等同真机相机验收。

`tests/run_emulator_https.py`仅供可丢弃模拟器集成测试：需JAVA_HOME、ANDROID_HOME以及ADB环境变量或PATH中的adb；会更新模拟器测试APK并清除其测试配对状态，不能对日常使用手机运行。瞬时夹具已忽略，不提交测试APK。

## 公开范围

源码、合成测试、构建配置可提交；runtime、数据库、密钥、设备令牌、配对文件、个人路径与APK不提交。二维码依赖qrcode 8.2（BSD），安卓扫码依赖ZXing Android Embedded 4.3.0及ZXing（Apache-2.0），由包管理器获取；依赖许可继续适用。


## Web联动只读收尾（2026-12-01，以本节为准）

本轮交付范围调整为只读随身查看。默认使用下述Web入口；上面的单快照/合成实验命令仍保留用于测试，不作为正式使用流程。

1. 启动原Web后端（仓库根目录）：`python -m uvicorn api:app --host 127.0.0.1 --port 8000`。
2. 启动同步服务（本sync目录）：

```powershell
python -m server.run_web_usb --database ../data/trips.db --adb adb
```

3. 启动Web（web目录）：`npm run dev -- --host 127.0.0.1 --port 5173`。现有Vite配置把`/mobile-sync`代理到回环8766端口；生产部署并未纳入此次范围。若改Web端口/主机名，同时为同步服务设置准确的`--web-origin`；默认`http://127.0.0.1:5173`。
4. 左栏“随身行程 · 同步到手机”展开已保存列表，勾选1至20份行程，点击“同步到手机”，直接显示二维码浮窗。USB连接手机并允许调试，手机App扫码，在电脑浮窗展开指纹核对后确认。
5. 手机点击“检查电脑所选行程”，确认下载/更新。按plan_id更新当前批次，未选中的本地行程保留，旧版单份快照兼容读回。
6. 配对仍有效时，Web使用“已配对，仅更新所选资料”，手机重新检查并下载。电脑编辑后的内容需要再次点击此按钮，才刷新本次提供的快照；检查本身不会自动读库或修改手机。

本服务仅监听回环：HTTP控制端默认8766，仅同源Web代理+CSRF可选取/生成；手机HTTPS仅提供`/pair`与认证`GET /sync/collection`，不开放合成写接口或业务API。数据库仅在用户显式提交选择时以mode=ro/query_only事务读出选中ID的快照；无业务库写入，不查询模型/地图/搜索。快照仅内存保存，每批最多20份/8MiB，客户端整批校验后单次SQLite写入。窗口过期/旧码替换不撤销既有设备令牌。

`run_web_usb`持续运行直到Ctrl+C或服务退出，退出时撤销内存配对并移除本轮ADB反向端口；不同于旧实验启动器的30分钟上限。电脑服务重启会失去配对状态，需重扫码。手机资料仍为未加密的应用私有SQLite，此次不声称完成全面安全存储审核。

新增验证：29项主机测试、`node tests/test_mobile_collection.mjs`；后者覆盖旧版读回、未选项保留、重复更新、断网/磁盘失败和非法批次拒绝。已构建Web的真实浏览器交互检查：`python tests/web_selection_check.py`（本目录执行，PYTHONPATH指向本目录，Node可找到Playwright及浏览器，web/dist需先以envDir:false构建）；该测试只使用临时合成数据库并核对前后字节不变。实际Web代理也已检查返回正常。用户已确认新APK与实际Web的勾选、二维码、扫码、手机下载和原资料保留正常。

真实编辑/双向写回、持久电脑配对改进、Wi-Fi、导航、导出备份、聊天Agent及其他外围功能暂缓，不作为本次只读试用收尾前提。
