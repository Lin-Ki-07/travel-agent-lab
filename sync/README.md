# 电脑与安卓同步实验

通用实现公开，运行数据留在本机。独立 FastAPI 服务不导入业务 API、不加载 dotenv、不调用模型/地图/搜索。

## 能力与边界

- 一次性180秒配对窗口、最多5次错误尝试；新码替换旧码，成功后不可复用。
- 电脑回环网页生成二维码；安卓扫码并人工核对证书指纹，保持系统主机名验证。
- 合成样例支持 revision、SQLite事务条件更新、持久请求ID与幂等重试、冲突拒绝覆盖。
- 完整行程快照只读下载；`export_snapshot.export_selected`通过只读SQLite连接导出明确选中的唯一记录，不自动调用。
- 手机设备令牌经Android Keystore AES-GCM保护，绑定电脑端点与指纹，不返回JavaScript。
- 电脑令牌目前仅内存保存，服务重启后需重配。每次USB实验生成新证书，服务30分钟自动停止。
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
