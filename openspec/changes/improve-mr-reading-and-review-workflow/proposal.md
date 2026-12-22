## Why

当前 `mr view` 即使限定 `--show` 也会加载完整评论、版本、检查和变更文件树。大型或反复更新的 MR 容易占用大量模型上下文，旧版本上的未解决讨论也难以逐项追踪。参考 gh-llm v0.2 的渐进式读取和评测经验，完善适合云效 Codeup 的 Agent 评审流程。

## What Changes

- **P0 · BREAKING** 将默认 `mr view` 调整为简览，包含 MR 元信息、简短描述、当前 head、评审与卡点汇总、最近 8 条活动和完整的未解决讨论索引。`--show all` 提供完整区块，`mr snapshot --json` 提供版本化的完整快照。
- **P0** 支持显式选择输出区块并按区块查询必要数据。新增 `--show threads` 文本及版本化 JSON，保留旧 patchset、未知解决状态、稳定讨论 ID 和回复摘要。
- **P0** 扩展 `mr comments --comment` 为可重复的 ID 参数，一次读取多个目标所属的完整讨论，校验归属并去重。
- **P1** 提供带时间范围和分页的合成 timeline，识别旧评论编辑、新回复、解决状态变化和当前检查更新，输出安全的增量读取时间点。
- **P1** 增强当前源 patchset 的 CI 检查与合并条件说明，新增评论编辑、解决和重新开启讨论操作，提供可验证的写入回执。
- **P1** 建立可重复的离线读取评测，以完整证据、调用次数、输出字节及可选 Token 计数评估渐进式读取效果。
- **P1** 将 `yunxiao-conversation` skill 的入口缩短，提供按需阅读的检查、评审、发布及合并参考。

## Capabilities

### New Capabilities

- `mr-reading-evaluation` — 固定场景的读取正确性与成本评测、基准比较及 CI 回归检查。
- `mr-conversation-guidance` — Agent 渐进式读取、评审闭环、发布和合并所需的 skill 指引。

### Modified Capabilities

- `merge-request-context` — 简览、选择性读取、完整讨论索引、批量 ID 读取、增量 timeline、patchset CI 检查以及快照兼容契约。
- `merge-request-review-actions` — 评论正文更新、根讨论解决与重开、结果验证与异常恢复。
- `yunxiao-cli-access` — 复用现有原始 API 通道及新增宿主结构化命令，明确 Flow/Codeup 读取依赖、版本能力和错误边界。

## Impact

- Python 入口及模型、服务、API、规范化、渲染层（`src/yx_llm/`），README，fixture 测试及 CI。
- `skills/yunxiao-conversation/` 增加按需加载的参考文档并同步安装使用说明。
- P0 使用现有 `yunxiao api`。P1 的原生 CI 查询及评论更新命令依赖 `yunxiao-cli` 的关联变更 `extend-mr-comment-and-check-commands`，通过宿主显式 organization、repository、MR 和 patchset 参数访问云效。
- 参考 [gh-llm v0.2 简览与评测](https://github.com/ShigureLab/gh-llm/pull/110)、[完整讨论索引](https://github.com/ShigureLab/gh-llm/pull/108) 及 [云效评论查询契约](https://help.aliyun.com/zh/yunxiao/developer-reference/listmergerequestcomments)。
