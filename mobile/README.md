# 安卓本地保存实验

10.1技术验证壳，非正式手机UI实现。只写合成数据，不连接后端或模型。

在mobile目录运行npm ci、npm run typecheck、npm run build；构建显式禁用env文件加载。随后npx cap add android（首次）、npm run android:sync。Android SDK/JDK和Gradle另行验证。

验收：安卓内写入样例→强制停止应用→重开→读取样例→结果仍存在。浏览器明确拒绝原生SQLite操作，不回退内存或localStorage冒充持久化。

当前数据库未加密，仅限合成资料；后续真实资料需单独审核安全存储、备份与同步。生成Android工程后必须先禁用系统备份并检查签名/本地路径忽略规则，不发布APK或签名资料。
