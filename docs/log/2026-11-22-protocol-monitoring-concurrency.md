# 实际协议监测的有界并发

开发分支：`main`，基于 `6ef2af6`。

`LocalPageHost.run()` 调用的 `ProtocolReading.tick()` 已改为有界异步派发：全局默认最多 8 个检查，同一 origin 最多 4 个。派发前预留站点名额，避免同站等待者占满全局名额。实际 transport 共享同一 origin 的 `OriginPacing(4)`，继续遵守请求启动间隔（Moodle 默认 2 秒）、robots 与共享冷却；每页沿用各自的认证上下文、账号证明、任务版本和执行代次。

网络请求位于领取任务和提交结果的数据库事务之外。重复 tick 不会启动第二个派发器。单页异常只记录固定错误消息，其余页面继续；宿主取消会等待所有子检查退出，再关闭会话及 transport。中断后未完成的数据库任务沿用已有租约过期重试机制。

## 验证

- 调度上限、同站与跨站容量、重复触发、异常隔离和取消清理均有回归测试。
- 使用实际 `LocalPageHost.run()`、`ProtocolReading`、`PageMonitor`、HTTP transport 和 SQLite 结果交付链路，模拟两个同会话 Moodle 作业页：第一个响应阻塞时，第二个页面已更新原事项。另验证等待期间暂停或撤销授权后，迟到响应不会覆盖原事项。HTTP 使用合成响应和内存传输，不访问真实学校；测试将请求间隔缩短至 20 毫秒并验证仍然执行限速。
- 定向测试：13 项通过。新增测试计入全量回归。
- 后端全量：549 项通过、4 项跳过、3 项失败。失败均位于旧 `test_e2e.py`，查找“实验一”“创新创业”“实验二”时触发 `StopIteration`；三项均已使用原始 `6ef2af6` 导出代码复现相同失败。
- 全后端 Ruff lint 通过，四个改动代码文件的格式检查通过。全后端格式检查报告五个原有未修改文件需格式化：`core/monitors.py`、`core/pipeline.py`、`core/reading_contract.py`、`tests/test_browser_capture.py`、`tests/test_reading_sources.py`。

本次验证覆盖本地协议监测链路；真实学校的吞吐量及服务端会话锁行为尚未测量。扩展 DOM 读取的调度行为不属于本次变更。
