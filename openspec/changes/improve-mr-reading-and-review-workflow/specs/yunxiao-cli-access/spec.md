## MODIFIED Requirements

### Requirement: 云效访问必须经由 yunxiao CLI

系统 SHALL 通过系统可执行路径中的 `yunxiao` CLI 完成所有云效远端读写。云效认证和凭据存储由宿主管理，扩展禁止直接访问云效 HTTP API 或读取宿主的凭据存储。

#### Scenario: 执行只读云效请求

- **WHEN** 用户执行需要读取 MR、diff、评论、commit status 或流水线信息的 yx-llm 命令
- **THEN** 系统通过 `yunxiao api <METHOD> <PATH> --plain` 获取原始 JSON
- **AND** 复用现有规范化和渲染。显式原生 CI 明细读取使用配套宿主的 `mr checks` 结构化输出

#### Scenario: 执行普通写入云效请求

- **WHEN** 用户发布普通评论、行内评论或评审意见
- **THEN** 系统通过宿主 API 的单个 JSON body 参数发起请求，或按现有图片附件契约调用宿主评论命令
- **AND** 所有 argv 采用结构化子进程参数传递

#### Scenario: 调用新增宿主原生命令

- **WHEN** 用户读取原生 CI 明细或执行评论编辑、解决、重新开启操作
- **THEN** 系统调用 `yunxiao mr checks/comment-edit/resolve-comment/unresolve-comment`，显式传 organization、解析后的 repository、local ID、对应 patchset 或评论 ID，并请求稳定 JSON 字段

### Requirement: 保持 yx-llm 命令与输出兼容

系统 SHALL 维持现有 doctor、MR 读取、评审写操作及带 organization selector 的业务语义，依据本次明确约定的简览输出、读取能力和新增写入契约演进。规范化 MR 引用保留从 selector 解析出的 organization_id，引用字段来源为 selector 和目标资源，不包含仅来自预加载宿主配置的 endpoint。

#### Scenario: 读取 MR 上下文

- **WHEN** 用户以 Codeup MR URL 或 local ID 加带 organization 的 repo 执行 MR view、comments、files、diff-start 或 checks
- **THEN** 系统依据所选范围返回真实业务数据、分页及后续动作，输出引用中的 organization_id 等于 selector 中的 organization
- **AND** 需要既有完整 view 区块时可选择 `--show all`，机器完整快照使用原 version 1 JSON

#### Scenario: 写入评论与评审

- **WHEN** 用户以有效 selector 执行 `mr comment`、`mr review-comment` 或 `mr review`
- **THEN** 系统使用原有正文校验、目标定位、写入语义及结果模型，包括已支持的图片评论流程

#### Scenario: CLI 返回带包装的 API 数据

- **WHEN** `yunxiao api` 的 JSON body 使用 data、result 或 body 包装实际数据
- **THEN** 系统继续按现有解包规则提取数据，对新索引及目标读取执行完整性检查

## ADDED Requirements

### Requirement: P1 宿主能力兼容与结构化结果

系统 SHALL 将 P0 渐进式读取建立在现有宿主的 raw API 能力之上，依照关联的宿主变更契约接入原生 CI 详情与评论更新。

#### Scenario: 当前宿主尚未升级

- **WHEN** 用户在已支持 raw API 的宿主上使用 P0 概览、讨论索引、批量 ID 读取或既有 snapshot
- **THEN** 系统执行该读取并返回正常结果

#### Scenario: 新宿主提供原生检查

- **WHEN** 扩展执行原生 CI 查询
- **THEN** argv 明确包含 `--organization`、`--repo`、`--patch-set` 与 `--json patchSetBizId,latest,status,itemCount,checkList,checkRuns,checkStatInfo,commitStatuses,displayType`
- **AND** 系统验证结果对应请求版本，并把缺失或旧版本检查证据标识为未知或过期

#### Scenario: 调用评论更新宿主能力

- **WHEN** 扩展准备执行新评论更新入口
- **THEN** 系统先检查配套宿主的 `mr comment-edit` 命令能力，缺失时在写入前报告升级指引
- **AND** 支持时显式指定目标，取得 mergeRequestId、commentId、action、result、resolved 结构化回执
- **AND** 编辑正文通过宿主 `--body-file -` 的标准输入完整传递，结果验证沿用按 ID 读回流程

#### Scenario: 诊断配套功能

- **WHEN** 用户运行 doctor
- **THEN** 系统在原有 CLI、登录及可选远端探测之外报告 P1 原生命令能力，并将其与 P0 所需基础能力状态区分
