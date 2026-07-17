## ADDED Requirements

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
系统 SHALL 使用 `yunxiao` 的公开命令验证登录状态并解析 endpoint、organization 和可选默认仓库，不得要求 `yx-llm` 专属的 token、endpoint 或 organization 环境变量和配置文件。

#### Scenario: 已登录且上下文完整
- **WHEN** `yunxiao auth status --json active,endpoint,user` 返回活动登录及 organization
- **THEN** 系统使用该非敏感上下文构建服务
- **THEN** 后续请求的认证、endpoint 选择和重试由 `yunxiao` CLI 负责

#### Scenario: 使用默认仓库
- **WHEN** 用户未向 `yx-llm` 命令传入 `--repo` 且 `yunxiao config get repo` 返回仓库
- **THEN** 系统使用该仓库作为默认 selector

#### Scenario: 显式仓库覆盖默认仓库
- **WHEN** 用户向 `yx-llm` 命令传入 `--repo`
- **THEN** 系统使用显式仓库而不是 `yunxiao` 配置中的默认仓库

#### Scenario: 旧专属配置存在
- **WHEN** 环境中存在 `YUNXIAO_TOKEN`、`YUNXIAO_ORG_ID`、`YUNXIAO_ENDPOINT` 或 `.yx-llm.toml`
- **THEN** 系统不得读取这些值作为云效认证或连接上下文

### Requirement: 保持 yx-llm 命令与输出兼容
系统 SHALL 保持现有 `doctor` 和 `mr` 子命令的参数、业务语义及结构化输出模型，除配置迁移所要求的诊断文本外不得要求调用者改变用法。

#### Scenario: 读取 MR 上下文
- **WHEN** 用户以原有参数执行 `mr view`、`mr comments`、`mr files`、`mr diff-start` 或 `mr checks`
- **THEN** 系统返回与迁移前相同结构的规范化结果和下一步命令

#### Scenario: 写入评论与评审
- **WHEN** 用户以原有参数执行 `mr comment`、`mr review-comment` 或 `mr review`
- **THEN** 系统保持原有校验、目标定位、写入语义和结果模型

#### Scenario: CLI 返回带包装的 API 数据
- **WHEN** `yunxiao api` 的 JSON body 使用 `data`、`result` 或 `body` 包装实际结果
- **THEN** 系统继续按现有解包规则返回实际结果

### Requirement: CLI 请求必须保持原有 API 语义
系统 SHALL 保持现有 OpenAPI 方法、路径、查询参数、JSON 字段别名及响应解析语义。

#### Scenario: 带查询参数的请求
- **WHEN** 现有请求模型包含查询参数
- **THEN** 系统使用标准 URL 编码把参数附加到传给 `yunxiao api` 的 path

#### Scenario: 带请求体的请求
- **WHEN** 现有请求模型包含 JSON body
- **THEN** 系统使用现有字段别名和排除规则序列化 body
- **THEN** 系统通过单个 argv 值把 JSON 传给 `--body`

### Requirement: CLI 故障必须产生可操作且脱敏的错误
系统 SHALL 在统一执行边界处理 CLI 缺失、未登录、上下文不完整、非零退出、空响应和无效 JSON，并转换为现有结构化错误输出且不得泄露凭据。

#### Scenario: yunxiao CLI 未安装
- **WHEN** 系统无法在可执行路径中找到 `yunxiao`
- **THEN** 命令失败并提示安装 `gouzil/yunxiao-cli`

#### Scenario: yunxiao CLI 未登录
- **WHEN** `yunxiao auth status` 表明没有活动登录
- **THEN** 命令返回 authentication 类别错误并提示执行 `yunxiao auth login`

#### Scenario: organization 缺失
- **WHEN** 活动登录未提供 organization 且 CLI 配置也无法解析 organization
- **THEN** 系统在发起远端请求前返回配置错误和可执行的修复提示

#### Scenario: CLI 请求失败
- **WHEN** `yunxiao api` 以非零状态退出
- **THEN** 系统把已知认证、权限或网络/API 失败映射到相应错误类别
- **THEN** 无法可靠细分的失败归为 api 类别并包含脱敏后的 stderr 摘要

#### Scenario: CLI 返回无效 JSON
- **WHEN** `yunxiao api` 成功退出但 stdout 为空或不是有效 JSON
- **THEN** 系统返回 api 类别错误且不继续规范化数据

### Requirement: doctor 必须诊断 yunxiao CLI 依赖
`doctor` SHALL 检查 `yunxiao` CLI 是否可用、是否存在活动登录以及必要上下文是否完整，并在提供 repo/MR 时继续执行可选远端探测。

#### Scenario: 本地依赖健康
- **WHEN** `yunxiao` CLI 可执行、已登录且 organization 可解析
- **THEN** `doctor` 报告 CLI、认证和上下文探测成功
- **THEN** 输出不得显示或请求 token

#### Scenario: 本地依赖不健康
- **WHEN** CLI 缺失、未登录或必要上下文缺失
- **THEN** `doctor` 返回 unhealthy 并给出对应安装、登录或配置命令
