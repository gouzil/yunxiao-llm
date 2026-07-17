# yunxiao-cli-access Specification

## Purpose
TBD - created by archiving change replace-yunxiao-api-with-cli. Update Purpose after archive.
## Requirements
### Requirement: 云效访问必须经由 yunxiao CLI
系统 SHALL 通过系统可执行路径中的 `yunxiao` CLI 完成所有云效远端读写，不得由 Python HTTP 客户端直接访问云效 OpenAPI，也不得直接读取 CLI 的凭据存储。

#### Scenario: 执行只读云效请求
- **WHEN** 用户执行需要读取 MR、diff、评论、commit status 或流水线运行信息的 `yx-llm` 命令
- **THEN** 系统通过 `yunxiao api <METHOD> <PATH> --plain` 获取原始 JSON 响应
- **THEN** 系统使用现有规范化和渲染流程生成命令输出

#### Scenario: 执行写入云效请求
- **WHEN** 用户发表评论、行内评论或提交评审意见
- **THEN** 系统把请求模型序列化为 JSON 并通过 `yunxiao api` 的 `--body` 参数执行写请求
- **THEN** 系统不得把请求经 shell 字符串执行

### Requirement: 复用 yunxiao CLI 的认证和上下文
系统 SHALL 让 `yunxiao` CLI 负责认证、endpoint 选择和重试，但 SHALL NOT 在服务构建时解析默认 organization、默认仓库或 endpoint。每条资源请求的 organization SHALL 来自用户提供的仓库或 MR selector。

#### Scenario: 已登录且上下文完整
- **WHEN** 用户执行普通 `yx-llm mr` 命令
- **THEN** 系统构建不含全局 organization、默认仓库或 endpoint 的服务和 API client
- **THEN** 系统不执行独立的配置预加载

#### Scenario: 使用默认仓库
- **WHEN** 用户未提供带 organization 的仓库或 MR selector，且 CLI 配置中存在默认仓库
- **THEN** 系统不得使用该默认仓库补全 selector，并在发起远端请求前返回 selector 类别错误

#### Scenario: 显式仓库覆盖默认仓库
- **WHEN** selector 成功解析 organization 和 repository
- **THEN** 系统使用该 organization 构造本次 Codeup 请求及其可选 Flow 补充请求
- **THEN** 后续请求的认证、endpoint 选择和重试由 `yunxiao` CLI 负责

#### Scenario: 旧专属配置存在
- **WHEN** 环境或 CLI 配置中存在 token、endpoint、organization 或默认仓库值
- **THEN** `yx-llm` 不得读取这些值补全资源 selector

### Requirement: 保持 yx-llm 命令与输出兼容
除显式声明的 selector 和引用模型破坏性变更外，系统 SHALL 保持现有 `doctor` 和 `mr` 子命令的业务语义、校验、规范化及渲染行为。规范化 MR 引用 SHALL 保留从 selector 解析出的 `organization_id`，但 SHALL NOT 再输出仅来自预加载配置的 endpoint。

#### Scenario: 读取 MR 上下文
- **WHEN** 用户以 Codeup MR URL 或 local ID 加带 organization 的 `--repo` 执行 `mr view`、`mr comments`、`mr files`、`mr diff-start` 或 `mr checks`
- **THEN** 系统返回与迁移前相同的业务数据、分页行为和下一步动作
- **THEN** 输出引用中的 `organization_id` 等于 selector 中的 organization

#### Scenario: 写入评论与评审
- **WHEN** 用户以有效的新 selector 执行 `mr comment`、`mr review-comment` 或 `mr review`
- **THEN** 系统保持原有正文校验、目标定位、写入语义和结果模型

#### Scenario: CLI 返回带包装的 API 数据
- **WHEN** `yunxiao api` 的 JSON body 使用 `data`、`result` 或 `body` 包装实际结果
- **THEN** 系统继续按现有解包规则返回实际结果

### Requirement: CLI 请求必须保持原有 API 语义
系统 SHALL 保持现有 OpenAPI 方法、查询参数、JSON 字段别名及响应解析语义，并 SHALL 使用当前资源 selector 解析出的 organization 构造 Codeup 和 Flow 路径。

#### Scenario: 构造 Codeup 请求
- **WHEN** 系统为已解析的 MR 执行详情、patchset、评论、diff、compare、commit status 或评审请求
- **THEN** API 路径中的 organization 来自该 MR 的 selector
- **THEN** 路径中的 repository 使用 selector 的剩余 repository 部分

#### Scenario: 构造 Flow 补充请求
- **WHEN** 系统为 MR checks 请求显式或从 target URL 解析出的 Flow run
- **THEN** Flow 路径使用同一 MR selector 的 organization

#### Scenario: 带查询参数的请求
- **WHEN** 现有请求模型包含查询参数
- **THEN** 系统使用标准 URL 编码把参数附加到传给 `yunxiao api` 的 path

#### Scenario: 带请求体的请求
- **WHEN** 现有请求模型包含 JSON body
- **THEN** 系统使用现有字段别名和排除规则序列化 body
- **THEN** 系统通过单个 argv 值把 JSON 传给 `--body`

### Requirement: CLI 故障必须产生可操作且脱敏的错误
系统 SHALL 在统一执行边界处理 CLI 缺失、非零退出、空响应和无效 JSON，并转换为现有结构化错误输出且不得泄露凭据。缺失 organization 或 repository SHALL 在 selector 边界失败，而不是通过配置预检补全或报告。

#### Scenario: yunxiao CLI 未安装
- **WHEN** 系统无法在可执行路径中找到 `yunxiao`
- **THEN** 命令失败并提示安装 `gouzil/yunxiao-cli`

#### Scenario: yunxiao CLI 未登录
- **WHEN** `yunxiao api` 或 `doctor` 的登录 probe 表明没有活动登录
- **THEN** 命令返回 authentication 类别错误并提示执行 `yunxiao auth login`

#### Scenario: organization 缺失
- **WHEN** 用户提供的仓库或 MR selector 无法解析 organization
- **THEN** 系统在执行 `yunxiao api` 前返回 selector 类别错误和带 organization 的示例格式

#### Scenario: CLI 请求失败
- **WHEN** `yunxiao api` 以非零状态退出
- **THEN** 系统把已知认证、权限或网络/API 失败映射到相应错误类别
- **THEN** 无法可靠细分的失败归为 api 类别并包含脱敏后的 stderr 摘要

#### Scenario: CLI 返回无效 JSON
- **WHEN** `yunxiao api` 成功退出但 stdout 为空或不是有效 JSON
- **THEN** 系统返回 api 类别错误且不继续规范化数据

### Requirement: doctor 必须诊断 yunxiao CLI 依赖
`doctor` SHALL 检查 `yunxiao` CLI 是否可用及是否存在活动登录，并在提供带 organization 的 repo/MR selector 时继续执行可选远端探测。`doctor` SHALL NOT 把默认 organization、默认仓库或 endpoint 视为必要上下文。

#### Scenario: 本地依赖健康
- **WHEN** `yunxiao` CLI 可执行且存在活动登录
- **THEN** `doctor` 报告 CLI 与认证 probe 成功
- **THEN** 输出不得显示或请求 token、默认 organization、默认仓库或 endpoint

#### Scenario: 显式远端探测
- **WHEN** 用户提供带 organization 的 repo selector 和可选 MR local ID
- **THEN** `doctor` 使用该 selector 执行远端探测并报告结果

#### Scenario: 本地依赖不健康
- **WHEN** CLI 缺失或未登录
- **THEN** `doctor` 返回 unhealthy 并给出对应安装或登录命令
