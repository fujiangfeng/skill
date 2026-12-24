---
name: codex-ledger-dispatch
description: >-
  Antigravity 主会话默认路由技能：凡是较长的开发/整改/调研任务（包括继续执行或返工 Ledger 任务、修复多项审查问题、跨前后端或跨模块实现、多文件重构、补写整组回归测试、批量子任务或广度只读调研），默认必须先读本技能并直接通过 codex-worker-mcp（codex_run_task / codex_run_batch）派发给本机 Codex CLI 执行，无需等用户点名 Codex 或 MCP；主会话仅直办问答、架构规划、局部小改（单点文案/样式/小修）以及最终独立审查与台账收口。
---

# Codex Worker MCP 路由与 Ledger 联动

## 1. 分工边界
- **主会话直办**：问答、进程排查、架构规划、局部小改（按钮样式、图标、文案、已定位单点修复）以及最终独立审查与交付收口。
- **派给 Codex（`codex-worker-mcp`）**：跨模块或复杂实现、多文件重构、广度只读调研、批量独立子任务。直接调用 `codex_run_task` / `codex_run_batch` 派单，不经多余中转子代理；源码由 Codex 深读。

## 2. 派单设计准则（防超时、易审查）
- **锁定契约再并发**：前后端或跨模块并发派单前，主会话先在任务文档中写清共享接口路径、入参/出参字段、枚举与红线，确保多路 worker 一次对齐。
- **控制单轮粒度（3~5 分钟收尾）**：大需求拆为按层或按模块的独立切片分批派发；将编码与耗时重型构建（如多模块 Maven 全量回归）解耦——Codex 专注写码与轻量快测，重型验证交由独立 `verify_cmd`（配 `verify_timeout_seconds`）或主会话统一执行。耗时差异大的任务分开派发，仅在各子项耗时均等且写入文件零重叠时使用 `codex_run_batch`。
- **明确写入白名单与公共组件护栏**：派单时给出允许改动的目录/文件范围；如需改动共享或公共组件，要求 Codex 在回执中单独列明改动原因与兼容性影响。
- **要求紧凑四段回执**：在 `task` 中约定结束时固定按四段返回，避免长篇流水账：
  1. 改动文件清单（含共享组件影响标注）
  2. 关键设计与取舍
  3. 实际执行的检查命令与真实结果
  4. 已知风险与未覆盖项

## 3. Ledger 单窗口闭环
1. **规划（主会话 `ledger-intake` / `ledger-plan`）**
   - 核对项目规则、契约与调用链，落盘单文件任务（如 `docs/tasks/YYYYMMDD-短主题.md`），写清目标、接口契约、步骤依赖、文件白名单、红线约束与定向验证命令。
   - 仅当用户明确要求「只规划不执行」时停在规划并输出手动交接提示词；用户确认继续执行或已授权实施时，直接派单。
2. **单任务执行（`codex_run_task`）**
   - 传 `workspace`（项目根绝对路径）、`files_hint`（任务文件与核心源码路径）、合理 `timeout_seconds`（后台默认 300 秒，复杂任务可调高至 600~1200 秒）以及独立的 `verify_cmd` / `verify_timeout_seconds`。
   - 在 `task` 中要求 Codex 按 `ledger-execute` 接手、遵守项目 `AGENTS.md` 硬红线、完成后回填改动与验证证据并将任务状态置为「待审查」，**禁止执行者自行判定通过**。
3. **并发批处理（`codex_run_batch`）**
   - 仅拆解写入文件互不重叠、耗时接近的独立子任务。
   - **禁止多个并发子任务同时改写同一个 Ledger 任务文件**：各子任务只改各自白名单内的代码并返回四段回执，整批结束后由主会话统一汇总回填任务文件。
   - 共享构建或带锁命令（如 Maven）只在批次根 `verify_cmd` 执行一次（配独立 `verify_timeout_seconds`），不在子任务中并发运行。
4. **独立审查与增量返工（主会话 `ledger-review`）**
   - Codex 返回后，主会话逐文件核对全部改动 `git diff`（含被触及的共享组件）与真实测试输出，不轻信口头摘要。
   - 发现必修问题记「需返工」后，**优先携带上次返回的 `session_id` 调用 `codex_run_task`**，仅传审查项、修复边界与复测要求做增量返工。
5. **验收与台账收口（主会话 `ledger-sync`）**
   - 审查「已通过」后的交付确认、任务置「已完成」、模块台账与总览同步及审查基线更新，统一由主会话完成。

## 4. MCP 调用与恢复约定
- **角色与沙箱**：未在本机 `~/.codex/agents/` 配置自定义 `.toml` 前，省略 `agent` 参数（默认 `worker` 自动回退 `~/.codex/config.toml`）。只读调研或独立复核显式传 `sandbox="read-only"`，并在 `task` 中写明职责与精简输出要求。
- **异步等待与细粒度查看**：保持默认 `background=true` 立即拿 `run_id`；分段等待建议 `codex_get_result(run_id=..., wait_seconds=90)`（90~120 秒），减少空转轮询，并关注回执中的 `elapsed_seconds`、`touched_files_count`、`recent_files` 与 `last_action`。取详情：单任务 `task_id="task"`，批次子项 `task_id="<id>"`（可加 `brief=true` 提前取摘要），批次共享验收 `task_id="@batch"`。
- **超时降级与中断恢复**：返回 `status="timeout"` 或批次 `status="partial"` 时，已完成的子项独立保留不重跑；对超时项直接检查返回的 `touched_files`、`recent_actions`、`partial_summary` 与 Git 状态，携带 `session_id` 增量续跑剩余部分。丢号时单传 `codex_get_result(workspace=...)` 找回在途与最近回执。
- **简报与优先级**：派单后按回执真实状态用 1 句话简报（区分已提交、在跑、已完成、超时中断与失败，未确认模型不报型号）。项目有更具体的规则时优先遵守。
