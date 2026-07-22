# merge-request-context Specification

## Purpose
TBD - created by archiving change add-yunxiao-llm-mr-cli. Update Purpose after archive.
## Requirements
### Requirement: 合并请求概览渲染
系统 SHALL 将 Codeup 合并请求概览渲染为 LLM-readable 文本，内容包含 frontmatter、描述、当前状态快照、评审状态快照和可执行后续命令。

#### Scenario: 请求合并请求概览
- **WHEN** 用户运行 `mr view <localId> --repo <repo>`
- **THEN** 输出包含合并请求 ID、仓库、标题、可用时的 URL、作者、当前状态、源分支、目标分支、更新时间、拉取时间、可用时的标签和描述区块

#### Scenario: 合并请求存在可用下一步动作
- **WHEN** 概览被渲染
- **THEN** 输出包含可直接运行的命令，用于加载评论、加载变更文件或 diff hunk、添加普通评论，以及在权限足够时提交评审意见

### Requirement: Comments and patchsets timeline 渲染
系统 SHALL 基于可回查的云效顶层评论及其嵌套回复、patchset/commit 和 commit status 数据合成按时间排序的 timeline，并且 SHALL NOT 伪造 API 没有暴露的 MR 状态历史事件。

#### Scenario: 评论和 patchset 可用
- **WHEN** `mr view` 基于合并请求评论、patchset/commit 元数据和 commit status 数据渲染 timeline
- **THEN** 每个 timeline item 包含事件来源、可用时的时间戳、可用时的 actor、摘要，以及正文或详情被隐藏时的展开命令

#### Scenario: 评论包含嵌套回复
- **WHEN** 云效评论响应包含任意层级的回复
- **THEN** timeline 为每个顶层评论和回复生成独立 comment event，并使用各自的评论 ID 生成展开命令

#### Scenario: 只有当前 MR 状态可用
- **WHEN** MR detail 只提供当前状态、当前评审意见或当前卡点状态
- **THEN** 系统在概览区渲染这些 snapshot 字段，并且不在 timeline 中生成 open、review、close、reopen、merge 等历史状态事件

#### Scenario: 状态历史不可回查
- **WHEN** 云效 API 没有暴露按 MR 查询的原生状态变更历史
- **THEN** 输出在 frontmatter 或 section 文本中标记 timeline 为 comments/patchsets focused synthetic timeline

### Requirement: 渐进式上下文加载
系统 SHALL 控制默认合并请求输出大小，并为大评论、变更文件列表和 diff hunks 提供显式展开命令。

#### Scenario: 合并请求上下文过大
- **WHEN** 评论、变更文件或 diff hunks 超出默认输出预算
- **THEN** 默认输出总结隐藏内容，并打印可展开被省略页面、评论、文件或 hunk range 的命令

#### Scenario: 用户展开特定上下文区域
- **WHEN** 用户运行用于展开评论、变更文件页或 diff hunk range 的命令
- **THEN** 系统只渲染被请求的区域，并提供足够元信息将其关联回该合并请求

### Requirement: 变更文件与 diff review-start
系统 SHALL 以适合评审的形式渲染变更文件和 diff hunks，并在可用时标出后续单行行内评论命令可使用的行位置。

#### Scenario: 用户开始 diff review
- **WHEN** 用户运行 `mr diff-start <localId> --repo <repo>`
- **THEN** 输出列出变更文件、patchset 信息、hunk previews，以及用于聚焦文件或 hunk range 的生成命令

#### Scenario: 可评论行 metadata 可用
- **WHEN** 云效 compare 或 diff API 暴露足够的行号和 patchset metadata 以创建行内评论
- **THEN** diff 输出标记单行行内评论命令所需的可评论文件路径、单个行号和 patchset identifiers

### Requirement: Commit status checks 摘要
系统 SHALL 使用合并请求最新源分支 patchset 的 commitId 查询 Codeup commit status，并将其作为 `mr view` 的 checks 摘要来源；Flow run 详情只作为可选补充。

#### Scenario: 最新 MERGE_SOURCE patchset 存在 commitId
- **WHEN** 系统通过 patchset 列表找到最新 `relatedMergeItemType = MERGE_SOURCE` 的 `commitId`
- **THEN** 系统使用该 commitId 查询 Codeup commit status 列表

#### Scenario: commit status 可用
- **WHEN** Codeup commit status 列表返回 status items
- **THEN** `mr view` 包含 checks 区块，展示每个 status 的 context、state、description、targetUrl 和更新时间，当 targetUrl 可用时提供打开或展开详情的命令

#### Scenario: commit status 不存在
- **WHEN** 最新源分支 commit 没有返回 commit status
- **THEN** `mr view` 仍然成功，并报告该 commit 暂无 commit status

#### Scenario: Flow 详情可补充
- **WHEN** commit status 的 `targetUrl` 可识别为 Flow run 链接，或用户显式提供 `pipelineId`
- **THEN** 系统 MAY best-effort 查询并展示 Flow run 详情

#### Scenario: Flow 详情无法稳定关联
- **WHEN** 系统无法从 commit status `targetUrl` 或显式 `pipelineId` 解析 Flow run
- **THEN** 系统 SHALL 保留 Codeup commit status checks，并且不基于 Flow run 的 branch 或时间窗口猜测 MR 关联关系

### Requirement: 嵌套评论线程渲染
系统 SHALL 保留云效评论 API 返回的完整父子层级，并在 `mr comments` 输出中渲染所有层级的回复，不得将支持深度限制为固定的一层。

#### Scenario: API 返回多层评论树
- **WHEN** 评论响应包含顶层评论、一级回复和更深层回复
- **THEN** `mr comments` 输出包含每个节点的评论 ID、正文和可用元信息，并以稳定的编号或缩进表达父子关系

#### Scenario: 按子评论 ID 展开线程
- **WHEN** 用户通过 `mr comments <localId> --repo <repo> --comment <commentBizId>` 请求任意层级的回复，且 API 返回其所属评论树
- **THEN** 输出展示该完整线程，并使目标评论及其后续回复可见

#### Scenario: 评论没有回复
- **WHEN** 评论响应只包含顶层评论
- **THEN** 系统保持现有顶层评论输出，不生成空的回复层级
