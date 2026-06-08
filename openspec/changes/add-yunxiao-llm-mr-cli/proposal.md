## Why

在云效 Codeup 上做合并请求评审时，Agent 需要像 `gh-llm` 读取 GitHub PR 一样，快速拿到一份紧凑、结构化、适合 LLM 消化的上下文：元信息、讨论、变更文件、评审状态、流水线状态和下一步可执行命令。云效已经通过 OpenAPI 暴露了这些原始数据，但它们分散在多个接口里，缺少一个面向评审工作流的统一读取层。

## What Changes

- 新增面向云效 Codeup 合并请求的 Python CLI，用结构化文本渲染 MR 上下文。
- 新增环境配置和 `doctor` 诊断能力，用于检查云效鉴权、组织、仓库和 API 连通性。
- 新增 MR 上下文读取命令，渲染元信息、描述、评审人当前状态、评论、patchset、变更文件、diff 入口和 commit status/check 摘要。
- 新增渐进式展开命令，用于按需加载大评论、变更文件页和 diff hunk，避免默认输出过大。
- 新增评审写入命令，支持普通评论、行内评论和 PASS/NOT_PASS 评审意见。
- 暂不追求 GitHub GraphQL timeline 的 1:1 复刻；第一版 timeline 聚焦可回查的评论和 patchset/commit 数据，MR 状态只作为当前快照展示。

## Capabilities

### New Capabilities

- `yunxiao-access`: 管理和诊断云效 API 访问，包括 token 配置校验、组织/仓库解析和连通性探测。
- `merge-request-context`: 解析并渲染 Codeup 合并请求上下文，覆盖元信息、当前状态快照、评论、patchset、变更文件、diff、commit status 和可选 Flow 详情。
- `merge-request-review-actions`: 通过云效 API 执行合并请求讨论和评审动作，包括普通评论、行内评论和评审意见。

### Modified Capabilities

- None.

## Impact

- 新增云效合并请求工作流相关 CLI 命令和使用文档。
- 新增 Python 云效 API client 层，覆盖 Codeup MR、评论、diff/compare、patchset、commit status 和可选 Flow 流水线详情接口。
- 新增面向 LLM 输出的 Pydantic `BaseModel` 领域模型和渲染层。
- 新增基于 fixture 的云效 API 响应测试和命令输出快照测试。
- 不影响现有运行时行为；当前仓库还没有应用实现面。
