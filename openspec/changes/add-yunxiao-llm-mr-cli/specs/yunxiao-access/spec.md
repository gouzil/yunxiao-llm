## ADDED Requirements

### Requirement: 云效凭证与默认配置
系统 SHALL 只从 `YUNXIAO_TOKEN` 环境变量读取云效访问 token；endpoint、组织和默认仓库等非敏感默认值 MAY 来自环境变量或可选本地配置。

#### Scenario: 环境变量凭证可用
- **WHEN** 用户在已配置 `YUNXIAO_TOKEN`、`YUNXIAO_ORG_ID` 和 `YUNXIAO_ENDPOINT` 的环境中运行云效命令
- **THEN** 系统使用这些值进行 API 鉴权，并且不打印 token 值

#### Scenario: 缺少必要配置
- **WHEN** 用户运行云效命令时缺少 `YUNXIAO_TOKEN`、组织或 endpoint 配置
- **THEN** 命令在发起 API 请求前失败，并打印缺失的配置 key

### Requirement: 仓库与合并请求 selector 解析
系统 SHALL 支持通过 local ID 和仓库参数解析合并请求 selector；仓库参数 SHALL 支持 Codeup web URL 和 `project/repo` path，并在无法解析时给出清晰错误。

#### Scenario: 提供 local MR ID 和 project/repo path
- **WHEN** 用户运行 `mr view <localId> --repo <project/repo>`
- **THEN** 系统基于已配置的云效组织和用户提供的仓库标识解析目标 Codeup 合并请求

#### Scenario: 提供 local MR ID 和 Codeup web URL
- **WHEN** 用户运行 `mr view <localId> --repo <codeup-web-url>`
- **THEN** 系统从 web URL 中解析仓库标识，并基于已配置的云效组织解析目标 Codeup 合并请求

#### Scenario: selector 无效或不可访问
- **WHEN** 当前凭证无法找到目标合并请求或仓库
- **THEN** 命令报告 selector 无效或不可访问，并包含本次尝试解析的仓库和 local ID

### Requirement: 诊断命令
系统 SHALL 提供 `doctor` 命令，用于验证本地 CLI 配置、鉴权状态和最低限度的云效 API 连通性。

#### Scenario: 诊断成功
- **WHEN** 用户在有效配置和可达云效 API 环境下运行 `doctor`
- **THEN** 命令报告 endpoint、组织、凭证来源和成功的 API probe，并对敏感值做 redaction

#### Scenario: 诊断发现 API 失败
- **WHEN** 鉴权、网络、权限或 endpoint probe 失败
- **THEN** 命令报告失败 probe，分类可能的失败原因，并建议下一步要检查的命令或配置值
