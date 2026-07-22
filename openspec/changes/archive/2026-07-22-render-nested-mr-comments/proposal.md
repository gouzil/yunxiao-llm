## Why

云效 `ListMergeRequestComments` 会通过 `child_comments_list` 返回多层回复，但当前规范化器忽略该字段，评论渲染器也只支持一层回复，导致 `mr comments` 和 `mr view` 无法看到二级及更深层评论。需要保留并展示 API 已返回的完整评论树，避免模型遗漏后续讨论和待处理请求。

## What Changes

- 兼容云效实际返回的 `child_comments_list` 字段，将每层回复规范化到现有 `MrComment.children`。
- 递归渲染 `mr comments` 中的完整评论树，并用稳定的层级缩进保留父子关系。
- 当 `--comment` 指向任意层级的回复时，展示 API 返回的完整线程，并让目标评论及其后续回复可见。
- 将嵌套回复纳入 `mr view` 的 comments/patchsets synthetic timeline，使默认概览能够发现回复事件。
- 增加基于真实 API 字段形状的规范化、评论详情渲染和 timeline 回归测试。

## Capabilities

### New Capabilities

- 无。

### Modified Capabilities

- `merge-request-context`: 评论上下文从仅支持顶层或单层回复，改为保留、展开并渲染 API 返回的完整嵌套评论树。

## Impact

- 影响 `src/yx_llm/normalization.py` 的评论规范化、`src/yx_llm/render.py` 的评论输出，以及 `mr view` timeline 的评论遍历。
- 补充现有测试，不新增依赖、不增加 API 请求、不修改命令参数或写操作行为。
- 富文本 JSON 内容解码不在本次变更范围内。
