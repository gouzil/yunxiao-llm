## Context

当前仓库还是一个 OpenSpec-only 脚手架。这个 change 的目标是做一个云效版 `gh-llm`：用 CLI 把代码评审平台里的状态转换成结构化、适合 LLM 阅读的文本，并在输出里给出下一步可执行命令。

`gh-llm` 很依赖 GitHub 的 GraphQL 模型，尤其是原生 PR/Issue timeline、review threads、check rollup 和 cursor pagination。云效 Codeup 通过 OpenAPI 暴露了需要的原始材料，但没有一个完全等价的 timeline API，也没有可按 MR 回查完整状态变更历史的接口。因此实现上需要一个 normalization layer，把 MR 详情、评论、patchset、compare/diff、评审状态、commit status 和可选 Flow 运行详情组合成稳定的输出模型。

整体结构：

```text
CLI command
    │
    ▼
Yunxiao config/auth resolver
    │
    ▼
Yunxiao API client ── Codeup MR APIs
    │              ├─ Codeup commit status APIs
    │              └─ Optional Flow pipeline APIs
    ▼
Normalized domain model
    │
    ├─ meta / description / current status snapshot
    ├─ conversation + patchset timeline
    ├─ changed file and diff views
    ├─ review/comment actions
    └─ commit status / optional Flow summaries
    ▼
LLM-readable renderer + follow-up commands
```

## Goals / Non-Goals

**Goals:**

- 提供一个 CLI-first 的云效 MR 读取工作流，实用性对齐 `gh-llm pr view`。
- 先让只读命令有价值，再逐步补齐写入动作。
- 把云效 API 的具体响应形态封装到稳定的 Pydantic 领域模型和 renderer 后面。
- 支持大 MR 的渐进式加载，包括评论、变更文件和 diff hunk 的按需展开。
- 提供诊断命令，让鉴权、endpoint、组织、仓库解析失败时能快速定位原因。
- 基于录制 fixture 测试 normalization 和 rendering，单元测试不依赖真实云效账号。

**Non-Goals:**

- 不做通用 GitHub compatibility shim。
- 不引入额外平台适配层；第一版 CLI 直接基于云效 OpenAPI 构建。
- 不承诺云效 timeline 具备 GitHub GraphQL cursor 语义，也不承诺能回放完整 MR 状态历史。
- 第一阶段不做 issue/work-item 支持，范围限定在 Codeup 合并请求。
- 除用户明确执行的命令外，不推断或修改仓库状态。

## Decisions

### Decision: 使用 Python 实现

第一版使用 Python 3.12+ 实现，包名建议为 `yx_llm`，console script entrypoint 为 `yx-llm = yx_llm.cli:main`。配置对象、API 请求/响应对象、normalized domain model、CLI renderer 输入模型和错误输出模型都优先使用 Pydantic v2 `BaseModel` 表达；只有在边界上确实需要原始 JSON dict 时才保留 dict。命令解析、HTTP client、模型 normalization 和 renderer 都保持在 Python package 内，测试使用 fixture 驱动，避免单元测试依赖真实云效租户。

### Decision: 使用云效原生命令名和领域模型

CLI 使用云效语义，比如 `mr`、`change-request`、`pipeline`，同时保留 `gh-llm` 那种“读取上下文并给出后续命令”的交互方式。第一版 executable 固定为 `yx-llm`，不再同时提供 `yunxiao-llm` 作为并行命令名。

示例命令面：

```text
yx-llm mr view <localId> --repo <repo>
yx-llm mr comments <localId> --repo <repo>
yx-llm mr diff-start <localId> --repo <repo> --path <path>
yx-llm mr comment <localId> --repo <repo> --body-file reply.md
yx-llm mr review <localId> --repo <repo> --opinion PASS|NOT_PASS --body-file review.md
yx-llm doctor
```

这里不复用 `gh-llm pr ...` 命令名，因为它会隐藏云效里的 local ID、patchset ID、PASS/NOT_PASS 评审意见等关键概念。

### Decision: CLI 直接调用云效 OpenAPI

CLI 直接基于配置好的 endpoint、组织、仓库标识和 token 调用云效 API。第一版只支持一个 token 来源：`YUNXIAO_TOKEN` 环境变量；本地配置只用于保存 endpoint、组织、默认仓库等非敏感默认值，不参与 token 选择或优先级判断。

- `YUNXIAO_TOKEN`
- `YUNXIAO_ORG_ID`
- `YUNXIAO_ENDPOINT`
- 可选的默认仓库/项目标识

这里不保留额外平台适配层作为备选路径。该 change 的实现路径收敛为直接调用云效 OpenAPI，避免在 CLI、API client 和运行时依赖之间增加不必要的中间层。

### Decision: 仓库 selector 支持 web URL 和 project/repo path

`--repo` 第一版明确支持两种输入：

- Codeup 合并请求或仓库 web URL
- `project/repo` path

这两种是用户在日常评审中最常拿到的仓库标识。实现时应把它们 normalize 成 API client 可用的 repository identity；如果 URL 或 path 无法解析，应在发起 MR 查询前给出明确错误。

### Decision: Timeline 聚焦评论和 patchset，不重建 MR 状态历史

renderer 可以展示 timeline-like 区块，但第一版只把可通过 OpenAPI 回查的评论、patchset/commit 和 commit status 数据纳入 timeline。MR 当前状态、评审人当前意见和卡点状态来自 MR detail，是 snapshot，不作为历史状态事件渲染；Flow 详情只在能从 commit status `targetUrl` 或显式 `pipelineId` 定位时作为 checks 补充信息展示。

领域模型必须记录每个 timeline item 的数据来源：

```text
Current MR status snapshot    -> merge request detail (not a timeline event)
Reviewer opinion snapshot     -> merge request detail (not a timeline event)
Patchset/commit event         -> patchset list and compare metadata
Comment event                 -> merge request comments
Check/status summary          -> Codeup commit statuses for latest MERGE_SOURCE commit
Optional Flow detail          -> targetUrl/pipelineId best-effort lookup
```

如果 API 没有暴露某类状态变更，就不伪造事件。frontmatter 或 timeline 区块需要标明 fetched timestamp，并明确 timeline 是基于 comments/patchsets 的 synthetic timeline。

Webhook 事件可以在未来通过用户自建事件存储增强历史 timeline，但第一版不依赖 webhook，也不因为 webhook 文档存在就假设能回查历史事件。

### Decision: 行内评论作为第二阶段验证后的写入能力

普通评论和评审意见可以直接基于文档化 API 实现。行内评论需要精确映射 compare/diff 输出、patchset ID、文件路径和行号。实现应先提供 `diff-start` 命令打印可评论位置，再启用 `mr review-comment`。

备选方案是马上开放行内评论创建。这会带来误评论风险，因为云效 line coordinate 可能和渲染出来的 diff 行号不完全一致。

### Decision: Checks 以 Codeup commit status 为主，Flow 详情仅作补充

第一版不从 Flow run 反推 MR head commit。稳定关联路径是：

```text
MR localId
  -> ListMergeRequestPatchSets
  -> 最新 relatedMergeItemType = MERGE_SOURCE 的 commitId
  -> ListCommitStatuses(repository, commitId)
  -> context/state/targetUrl/description
  -> 可选：从 targetUrl 或用户显式 pipelineId 加载 Flow run 详情
```

`mr view` 的 checks 区块应优先展示 Codeup commit status，因为它直接绑定到 MR head commit。Flow API 中 `ListPipelineRuns` 和 `GetPipelineRun` 暴露的 run/source/branch 信息不足以跨租户稳定证明某次 run 对应某个 MR head commit；因此 Flow run 详情只作为 best-effort enrichment，不作为 `mr view` 成功的前置条件。

### Decision: 使用 fixture snapshot 测试

单元测试使用云效响应 JSON fixture 和类似 snapshot 的渲染断言。真实 API 测试放在 opt-in 环境变量开关后面，因为凭证、组织 ID 和仓库数据都和租户绑定。

备选方案是只做 live Yunxiao 测试。这会阻碍本地和 CI 的稳定验证。

## Risks / Trade-offs

- [Risk] 云效 API 响应字段可能因租户、API 版本或权限范围不同而变化。-> Mitigation: parser 保持 defensive，只在诊断需要时保留 unknown fields，并在 `doctor` 里增加关键 endpoint 探测。
- [Risk] synthetic timeline 不包含 MR 状态变更历史。-> Mitigation: 明确把 timeline 定义为 comments/patchsets focused；当前 MR 状态和 reviewer 状态作为 snapshot 单独展示。
- [Risk] 行内评论坐标可能和渲染 diff 行号不一致。-> Mitigation: 先交付 `diff-start`，并在 fixture/live spike 验证后再启用行内写入。
- [Risk] Flow run 与 MR head commit 的关联关系不稳定。-> Mitigation: checks 以 Codeup commit status 为准；Flow 详情只通过 commit status `targetUrl` 或显式 `pipelineId` best-effort 加载。
- [Risk] token 可能泄漏到日志或命令输出。-> Mitigation: diagnostics 中 redaction token-like values，永不 echo 完整 auth header。
- [Risk] 大 MR 默认输出可能过大。-> Mitigation: 默认只输出摘要和第一页上下文，评论、文件和 hunk 需要显式展开。

## Migration Plan

1. 引入 CLI package 和只读云效访问路径。
2. 增加 fixture-backed normalization/rendering 测试。
3. 增加普通评论和评审意见写入命令。
4. 只有在真实测试 MR 上验证 line coordinate 行为后，再加入行内评论支持。
5. 增加基于 Codeup commit status 的 checks summary；Flow pipeline 详情作为 best-effort enrichment，不阻塞 MR view。

这是一个新的 CLI 面，回滚路径直接：从 command parser 隐藏或移除不稳定命令，同时保留已稳定的只读命令。

## Reference Documents

- CLI 命令清单和输出结构见 `cli-reference.md`。
- 请求 API 接口清单和调用链见 `api-reference.md`。
