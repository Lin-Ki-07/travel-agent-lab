# v0.11.1：模型调用记录可靠性

2026-12-02，沿用 `codex/v0.11.0` 分支，从 `92ca066` 开始实施。未合并、打标签或发布。

## 范围

- 调用前记录写入失败时明确报错，不请求模型，避免产生完全没有本地记录的调用。
- 调用完成记录写入失败、或待更新记录不存在时，报出调用 ID 供人工核对；模型可能已经计费，不自动重试。
- 超过一小时仍为 `pending` 的调用在本地用量面板及小票上提示待核对；原始状态仍保留 `pending`，不臆断成功、失败或实际 Token。
- 用量接口增加 `reconciliation_calls` 和每条调用的 `requires_reconciliation`；旧字段保持原样。

## 验证

新增针对调用前失败、完成写入失败、记录缺失及陈旧 pending 的离线测试。`python -m unittest discover -s tests -q` 通过 135 项，`npm --prefix web test` 通过 27 项，前端 build、lint 与 `git diff --check` 通过。后端测试仍出现既有的未关闭数据库连接 ResourceWarning；不影响本次通过结论，需另行定位。

一次真实 DeepSeek 短请求成功，SDK 回报 `deepseek-flash`，本地调用记录为输入 38、输出 11、合计 49 Token，状态 succeeded。此前沙箱网络阻断的一次尝试留下 failed 记录；该次用量未知。作者提供的 DeepSeek 控制台截图显示 `deepseek-flash` 在对应时段有 1 次 API 请求、49 Token，与本地成功调用的请求数和总 Token 相符。截图未分别显示输入与输出 Token，故 38/11 拆分尚未独立核对；也未提供逐请求 ID，结论限于该时段的汇总对照。浏览器实际显示未核对，暂无自动补偿或积分结算。当前仅适用于本地单用户原型。
