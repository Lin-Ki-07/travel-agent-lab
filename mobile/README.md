# 安卓本地保存实验

10.1技术验证壳，非正式手机UI实现。只写合成数据，不连接后端或模型。

在mobile目录运行npm ci、npm run typecheck、npm run build；构建显式禁用env文件加载。随后npx cap add android（首次）、npm run android:sync。Android SDK/JDK和Gradle另行验证。

验收：安卓内写入样例→强制停止应用→重开→读取样例→结果仍存在。浏览器明确拒绝原生SQLite操作，不回退内存或localStorage冒充持久化。

当前数据库未加密，仅限合成资料；后续真实资料需单独审核安全存储、备份与同步。生成Android工程后必须先禁用系统备份并检查签名/本地路径忽略规则，不发布APK或签名资料。

2026-11-30 验证：Java 21.0.8 + Gradle 8.14.3 执行 assembleDebug 成功；Pixel_10a（Android 17 / API 37）安装后完成写入→force-stop确认进程退出→重开→读取合成样例。APK位于 android/app/build/outputs/apk/debug/app-debug.apk（忽略产物）。仅模拟器通过，真机及局域网HTTPS/配对未验收。最终合并Manifest保留禁备份/禁明文配置，系统备份实际行为仍待验证；SQLite依赖带入生物识别权限，本实验未调用。