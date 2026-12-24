---
name: codex-ledger-dispatch
description: >-
  当需要在 Antigravity 主会话负责规划与审查、通过 codex-worker-mcp 将复杂实现、跨模块重构、批量子任务或广度只读调研派发给本机 Codex CLI 执行（尤其是配合 Ledger 单文件任务做「规划 → Codex 执行 → 独立审查 → 增量返工」单窗口闭环）时使用。
---

# Codex Worker MCP 路由与 Ledger 联动

## 1. 分工边界
- **主会话直办**：问答、进程排查、架构规划、局部小改（按钮样式、图标、文案、已定位单点修复）以及最终独立审查与交付收口。
- **派给 Codex（`codex-worker-mcp`）**：跨模块或复杂实现、多文件重构、广度只读调研、批量独立子任务。直接调用 `codex_run_task` / `codex_run_batch` 派单，不经多余中转子代理；派单时传清目标、参考路径、项目硬约束与验收条件，源码由 Codex 深读。

## 2. Ledger 单窗口闭环
1. **规划（主会话 `ledger-intake` / `ledger-plan`）**
   - 先核对项目规则、契约与调用链，落盘单文件任务（如 `docs/tasks/YYYYMMDD-短主题.md`），写清目标、步骤依赖、文件范围、红线约束和定向验证命令。
   - 仅当用户明确要求「只规划不执行」时停在规划并输出手动交接提示词；用户确认继续执行或已授权实施时，直接进入派单执行。
2. **单任务执行（`codex_run_task`）**
   - 传 `workspace`（项目根绝对路径）、`files_hint`（任务文件与核心源码路径）和 `verify_cmd`。
   - 在 `task` 中明确要求 Codex 按 `ledger-execute` 接手任务、遵守项目 `AGENTS.md` 硬红线、完成后回填改动与验证证据并将任务状态置为「待审查」，**禁止执行者自行判定通过**。
3. **并发批处理（`codex_run_batch`）**
   - 仅拆解写入文件互不重叠的独立子任务。
   - **禁止多个并发子任务同时改写同一个 Ledger 任务文件**：各子任务只改各自负责的业务代码并返回改动摘要与验证证据，整批结束后由主会话统一汇总回填任务文件。
   - 共享构建或带锁命令（如 Maven）只在批次根 `verify_cmd` 执行一次，不在子任务中并发运行。
4. **独立审查与增量返工（主会话 `ledger-review`）**
   - Codex 返回后，主会话对照原任务、实际 `git diff` 与 `verify_cmd` 真实输出独立审查，不轻信口头摘要。
   - 发现必修问题记「需返工」后，**优先携带上次返回的 `session_id` 调用 `codex_run_task`**，仅传审查项、修复边界与复测要求做增量返工。
5. **验收与台账收口（主会话 `ledger-sync`）**
   - 审查「已通过」后的交付确认、任务置「已完成」、模块台账与总览同步及审查基线更新，统一由主会话完成，不交给 Codex Worker 执行。

## 3. MCP 调用约定
- **角色与沙箱**：未在本机 `~/.codex/agents/` 配置自定义 `.toml` 前，省略 `agent` 参数（默认 `worker` 自动回退 `~/.codex/config.toml`，不传 `explorer` / `reviewer` 以免因缺文件报错）。需要只读调研或独立复核时，显式传 `sandbox="read-only"`，并在 `task` 中写明角色职责与精简输出要求。
- **异步等待与回执**：保持默认 `background=true` 立即拿 `run_id`，调用 `codex_get_result(run_id=..., wait_seconds=40)` 分段等待，避免单次阻塞过长触发客户端超时。取完整详情：单任务 `task_id="task"`，批次子项 `task_id="<id>"`（可加 `brief=true` 提前取摘要），批次共享验收日志 `task_id="@batch"`。中断或丢号时单传 `workspace` 找回在途与最近回执。
- **简报与优先级**：派单后按回执真实状态用 1 句话简报（区分已提交与在跑，未确认模型不报型号，失败或阻塞标明结果）。项目有更具体的规则时优先遵守。
