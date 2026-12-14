# Go

- 按 go.work 和 go.mod 确定模块、语言版本和构建条件。沿处理器、服务、存储及远端调用追踪 context 传递、超时和 cancel 责任。
- 检查调用者提前退出时 goroutine 的结束条件、通道关闭责任、阻塞发送、共享 map 和锁的生命周期。并发测试需覆盖取消、超时及部分失败。
- 检查包装错误能否用 errors.Is 或 As 判别，核对 rows.Err、资源关闭、事务内是否误用外层连接以及 Commit 错误。比对 JSON 标签、omitempty、指针、零值与旧客户端。
