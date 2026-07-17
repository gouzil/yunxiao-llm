## Why

`yx-llm` 当前把登录用户或 CLI 配置中的 organization 当成全局默认值，导致访问其他组织中的仓库时把请求发往错误的资源上下文。organization 属于目标仓库或 MR，而不是登录会话；应由用户提供的资源 selector 明确携带。

## What Changes

- **BREAKING** 删除默认 organization、默认仓库和 endpoint 的预加载，不再调用 `yunxiao auth status`、`yunxiao config get organization` 或 `yunxiao config get repo` 来构建每条命令的运行时配置。
- **BREAKING** 删除 `load_config` 及仅为其服务的配置模型；服务和 API client 不再持有全局 `YunxiaoConfig`。
- **BREAKING** 仓库 selector 必须是包含 organization 的 Codeup URL 或 `<organization>/<repository-id-or-full-path>` 地址；拒绝裸 repository ID 和不含 organization 的仓库路径。
- MR URL 直接提供 organization、仓库和 local ID；使用 local MR ID 时必须显式传入符合新格式的 `--repo`，不再回退到默认仓库。
- 每个 Codeup 和 Flow API 请求从已解析的资源上下文取得 organization；规范化 API 输出中仍可保留 `organization_id`，但该值来自 selector，而不是默认配置。
- `doctor` 只诊断 `yunxiao` CLI、登录状态和可选的显式 repo/MR 探测，不再报告或要求默认 organization、endpoint 或默认仓库。
- 更新 README、仓库技能说明和测试，使示例与错误提示使用带 organization 的 selector。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `yunxiao-access`: 删除默认配置依赖，并把仓库与 MR selector 改为显式携带 organization 的资源地址。
- `yunxiao-cli-access`: 移除 CLI 上下文预加载，改为无状态服务/API client，并调整诊断、错误和输出兼容契约。

## Impact

- 主要影响 `src/yx_llm/config.py`、`cli.py`、`models.py`、`selectors.py`、`api.py`、`service.py`、相关测试、README 和 `skills/yunxiao-conversation/SKILL.md`。
- 不新增依赖；继续通过现有 `yunxiao api` 子进程边界完成认证、endpoint 选择、重试和远端读写。
- 这是 selector 与结构化引用模型的破坏性变更；依赖裸 repository ID、组织外置默认值或默认仓库的调用方必须改为传入带 organization 的 URL/仓库地址。
- 本变更以已完成的 `replace-yunxiao-api-with-cli` 变更为前置上下文；归档时应先归档该变更，再归档本变更。
