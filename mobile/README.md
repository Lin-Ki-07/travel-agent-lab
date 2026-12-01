# 安卓本地行程与电脑同步

React + TypeScript + Vite + Capacitor 8.6.3，原生SQLite 8.1.1。当前同步页面支持扫码配对、电脑身份恢复、本地离线查看、合成样例时间/描述编辑、手动上传下载及冲突副本；完整行程目前只读。

## 构建

Node 24、Java21、Android SDK（compile/target36、min24）。配置自己的JAVA_HOME、ANDROID_HOME，不提交本机local.properties或签名材料。在本目录执行：

```powershell
npm ci
npm run typecheck
npm run build
npm run android:sync
cd android
.\gradlew.bat assembleDebug
```

`build`程序化禁用环境文件加载。Unix使用`./gradlew`。APK输出在`android/app/build/outputs/apk/debug/app-debug.apk`，仅本机测试，不纳入Git。首次构建需获取Gradle/Maven依赖。图标来自仓库README的项目标识。

## 使用

电脑运行[独立同步服务](../sync/README.md)，手机经USB连接。管理配对→扫描电脑二维码→核对指纹→确认。二维码180秒过期，可在电脑重新生成。相机仅用于扫描，不保存扫码图像；也保留文件导入备用入口。

合成样例可编辑并手动同步；真实完整快照单独保存、只读展示，不能通过样例上传入口写回。成功配对后保存电脑身份，重开会恢复本地状态但不自动联网；电脑服务重启、凭证失效或证书过期需要重配。清除配对不删除已下载行程。

## 已知限制与验证

- 已验证：主机25项回归、前端类型检查/构建、状态故障测试、浏览器实际二维码解码及HTTPS闭环；Android APK构建通过。
- 此前模拟器通过Keystore/真实HTTPS合成同步；用户已确认真机USB扫码配对、只读下载和本地离线读回。此次源码迁移未重新安装手机或重跑完整真机闭环。
- Wi-Fi验证暂缓，不能声称无线同步已通过；新版配对后强制停止重开身份恢复需独立确认。
- SQLite行程当前未加密，系统备份禁用但完整安全审核未完成；令牌使用原生Keystore加密。
- 真实行程编辑/双向写回尚未完成，正式全部页面也未完成。

原生测试仅在可丢弃模拟器运行；会更改测试凭证。源码可公开，运行数据、签名、生成夹具、APK均保持忽略。
