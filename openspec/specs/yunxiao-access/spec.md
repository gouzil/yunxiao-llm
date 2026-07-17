# yunxiao-access Specification

## Purpose
TBD - created by archiving change add-yunxiao-llm-mr-cli. Update Purpose after archive.
## Requirements
### Requirement: 云效凭证与默认配置
系统 SHALL 把凭证、endpoint 选择和重试交给 `yunxiao` CLI，并且 SHALL NOT 为普通命令预加载或保存默认 organization、默认仓库或 endpoint。`yx-llm` SHALL NOT 直接读取 CLI 凭据存储，也 SHALL NOT 从 `YUNXIAO_*` 或 `.yx-llm.toml` 构建自己的运行时配置。

#### Scenario: 执行云效资源命令
- **WHEN** 用户使用显式资源 selector 执行 `yx-llm` 命令
- **THEN** 系统直接通过 `yunxiao api` 发起包含资源 organization 的请求
- **THEN** 系统不先调用 `yunxiao auth status`、`yunxiao config get organization` 或 `yunxiao config get repo` 构建默认上下文

#### Scenario: 缺少必要配置
- **WHEN** `yunxiao api` 因未登录或凭证无效而失败
- **THEN** 系统返回 authentication 类别错误并提示执行 `yunxiao auth login`

#### Scenario: 环境变量凭证可用
- **WHEN** CLI 或环境中存在 organization、repo、endpoint 或旧 `yx-llm` 专属配置
- **THEN** 系统不得使用这些值补全缺失的资源 selector

### Requirement: 仓库与合并请求 selector 解析
系统 SHALL 只接受显式携带 organization 的仓库或合并请求 selector。仓库 selector SHALL 是包含 organization 的 Codeup web URL，或 `<organization>/<repository-id-or-full-path>` 地址；系统 SHALL 从该 selector 同时解析 organization 和 repository，并 SHALL NOT 使用全局默认值补全任一部分。

#### Scenario: 提供 local MR ID 和 project/repo path
- **WHEN** 用户运行 `mr view <localId> --repo <organization>/<project>/<repo>`
- **THEN** 系统把首个 path segment 解析为 organization，并把剩余 path 解析为 repository
- **THEN** 规范化引用及生成的后续命令保留完整的 organization/repository 地址

#### Scenario: 提供 local MR ID 和带 organization 的 repository ID
- **WHEN** 用户运行 `mr view <localId> --repo <organization>/<repository-id>`
- **THEN** 系统使用 selector 中的 organization 和 repository ID 定位目标合并请求

#### Scenario: 提供 local MR ID 和 Codeup web URL
- **WHEN** 用户传入包含 organization、仓库路径和 local MR ID 的 Codeup MR URL
- **THEN** 系统从该 URL 解析全部资源上下文，且不要求额外的 `--repo`

#### Scenario: 提供裸 repository ID
- **WHEN** 用户传入不含 organization 的裸 repository ID
- **THEN** 系统在发起远端请求前返回 selector 类别错误
- **THEN** 错误提示要求改用 Codeup URL 或 `<organization>/<repository-id-or-full-path>`

#### Scenario: local MR ID 缺少显式仓库
- **WHEN** 用户只传入 local MR ID，既未提供 MR URL，也未提供 `--repo`
- **THEN** 系统在发起远端请求前失败，且不读取默认仓库进行回退

#### Scenario: selector 无效或不可访问
- **WHEN** selector 结构无效，或当前凭证无法访问解析出的 organization、仓库或合并请求
- **THEN** 命令报告 selector 无效或不可访问，并包含本次解析出的完整仓库地址和 local ID

### Requirement: 诊断命令
系统 SHALL 提供 `doctor` 命令，用于验证 `yunxiao` CLI 是否可用、是否存在活动登录，并在用户提供显式 repo/MR selector 时执行最低限度的远端探测。诊断 SHALL NOT 要求或报告默认 organization、默认仓库或 endpoint。

#### Scenario: 诊断成功
- **WHEN** `yunxiao` CLI 可执行且存在活动登录
- **THEN** `doctor` 报告 CLI 与认证 probe 成功，并且不显示或请求 token

#### Scenario: 诊断显式资源成功
- **WHEN** 用户向 `doctor` 提供带 organization 的 repo selector 和可选 MR local ID
- **THEN** 系统使用该 selector 解析资源上下文并执行对应远端 probe

#### Scenario: 诊断缺少默认上下文
- **WHEN** CLI 未配置默认 organization、默认仓库或 endpoint 覆盖值
- **THEN** `doctor` 不因此失败

#### Scenario: 诊断发现 API 失败
- **WHEN** CLI 缺失、未登录、selector 无效或远端 probe 失败
- **THEN** 命令报告失败 probe、可识别的失败分类和可执行的下一步命令
