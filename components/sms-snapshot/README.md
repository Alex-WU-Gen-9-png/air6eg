# AirOS 短信只读列表

用于已登录的本地客户端。此组件在维护分支内单独安装，默认不随上游固件部署。适配 AirOS Pro 2.6.12 的指定 API 构建。

原生 sms_list 会同步基带并可能清理调制解调器上的副本。这里通过固定查询只读打开 AirOS 已导入的短信数据库。它不会触发导入，也不会更改已读标记。新消息取决于固件自身的收件流程。

## 接口

- 仅接受对 `/cgi-bin/air6-sms-snapshot` 的无参数 GET，使用原 AirOS 管理会话，不接受带 Origin 的请求。密码保护关闭、会话失效或鉴权服务异常均拒绝。
- 成功时返回 JSON，含 ok、readOnly 和最近 100 条 messages，按时间及 ID 倒序。号码和内容以原值返回到已经过授权的客户端。仅在信任的局域网使用经过验证的 HTTPS，避免将响应写入日志或缓存。
- 列表读取失败返回错误，客户端应保留上一次成功结果，不能自动切到强制基带导入。

## 组件管理

先在 Mac 或开发机上执行 `python3 offline.py` 和 `python3 rollback_check.py`。这两个测试只使用生成的临时数据，需要 Lua 或 LuaJIT、SQLite 和 POSIX shell。安装前确认具备可信的恢复手段。

将 manage.sh 和 air6-sms-snapshot 同置于目标设备的受信任目录。由管理员执行 `sh manage.sh check` 只核对文件状态。明确选择增加该接口时，在线路空闲后执行 `sh manage.sh install`。脚本检查板型、固件版本、原生 API 和加载文件的 SHA-256、sqlite3 只读支持及未登录拒绝行为。不会覆盖未知文件。

回退时先停止客户端的自动轮询，再执行 `sh manage.sh rollback`。回退只删除当前版本的新增 CGI，原 API 和短信库保留。更新固件后须先核验兼容性。
