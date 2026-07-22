## ADDED Requirements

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

## MODIFIED Requirements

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
