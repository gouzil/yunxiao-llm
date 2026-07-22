## Context

`ListMergeRequestComments` 当前会返回以 `child_comments_list` 递归嵌套的评论树。现有 `MrComment.children` 已能表达这棵树，但 `_normalize_comment` 只读取 `children` 或 `replies`，导致真实 API 的子节点在边界处丢失；即使节点被保留，`_render_comment` 也只输出直接子节点，`build_timeline` 则只遍历顶层评论。

本变更涉及同一条评论读取链路中的规范化、详情渲染和 timeline 生成，不改变 Yunxiao API 调用、CLI 参数或写评论行为。

## Goals / Non-Goals

**Goals:**

- 保留 API 返回的任意层级评论树及其现有 ID、父评论 ID、根评论 ID、作者和时间等字段。
- 让 `mr comments` 以稳定缩进和层级编号输出完整线程。
- 让 `mr view` timeline 将每个嵌套回复作为独立评论事件展示。
- 用真实 `child_comments_list` 形状的固定测试防止回归。

**Non-Goals:**

- 不解析 Codeup 富文本 JSON 内容，也不改变评论正文。
- 不增加评论详情 API 请求、分页策略或缓存。
- 不修改 `mr comment --reply-to`、评审写操作或现有领域模型。

## Decisions

### 1. 在规范化边界兼容真实子节点字段

继续使用现有递归 `_normalize_comment`，只把 `childCommentsList` 加入子节点候选键。`pick` 已统一处理 camelCase 与 snake_case，因此这一别名可覆盖真实的 `child_comments_list`，无需新增字段映射层或模型。

备选方案是保留原始响应并让每个消费者分别识别 `child_comments_list`；这会重复 API 兼容逻辑，因此不采用。

### 2. 保留树形输出，不把回复扁平化

`mr comments` 递归渲染 `MrComment.children`，延续现有 `Replies:` 区块和一级编号，并用 `1.1`、`1.1.1` 等路径编号及缩进表达更深层级。这样既保留现有一级输出形态，也让父子关系对模型明确可见。

备选方案是把所有回复平铺成同级列表并附加 `parent_comment_biz_id`；输出更短，但阅读者必须自行重建线程，因此不采用。

### 3. timeline 递归收集后统一排序

`build_timeline` 在构建事件前遍历整棵评论树，为每个节点生成现有格式的 comment event，再与 patchset 和 check 事件一起按时间排序。展开命令继续使用该节点自己的 `comment_biz_id`，不发起额外请求。

备选方案是仅在显式 `mr comments --comment` 时显示嵌套回复；这会让默认 `mr view` 继续漏掉新的回复事件，因此不采用。

### 4. 用一组端到端固定输入覆盖三个边界

测试输入包含顶层评论、一级回复和二级回复，并使用 API 实际的 `child_comments_list` 键。断言分别覆盖规范化后的树、`mr comments` 的层级输出和 timeline 中三个独立事件；不为每个深度建立重复用例。

## Risks / Trade-offs

- [Risk] 深层线程会增加输出长度。→ Mitigation：沿用现有显式评论展开入口，不新增默认正文扩张策略；本变更只输出 API 已返回的评论。
- [Risk] 递归渲染可能改变已有一级回复快照。→ Mitigation：保留 `Replies:` 和一级编号格式，并用回归测试锁定兼容输出。
- [Risk] 同一评论若被 API 同时作为顶层和子节点返回，timeline 可能重复。→ Mitigation：当前真实响应只在树中返回一次，暂不增加未经需求证明的去重状态；若 API 行为改变，再按 `comment_biz_id` 去重。

## Migration Plan

无需数据迁移。发布时随正常版本更新生效；若出现兼容问题，回退规范化别名和递归遍历即可恢复原行为。

## Open Questions

无。真实 MR 响应已确认字段形状和多层嵌套关系。
