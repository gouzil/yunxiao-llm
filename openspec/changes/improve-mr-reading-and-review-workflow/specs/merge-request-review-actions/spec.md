## MODIFIED Requirements

### Requirement: 写命令安全性

系统 SHALL 让写操作保持显式，并在 API 失败及写入结果无法确认时报告目标 MR 与动作。

#### Scenario: 写 API 成功

- **WHEN** 评论、行内评论、评审意见或显式的已有评论更新命令成功
- **THEN** 命令打印已执行动作、目标 MR selector，以及可用的 created 或 updated resource identifier

#### Scenario: 写 API 失败

- **WHEN** 云效拒绝评论、评论更新或评审写请求
- **THEN** 命令报告目标、动作和可识别的失败分类，以及可安全执行的下一步读取或诊断命令

#### Scenario: 写入结果未知

- **WHEN** 发出的写请求超时、业务回执缺失或读回无法验证修改
- **THEN** 系统报告目标和未验证的动作，给出读取对应资源的命令并以非零状态返回
- **AND** 该操作的写请求只执行一次

## ADDED Requirements

### Requirement: 编辑已有评论

系统 SHALL 支持以明确的 MR selector 和评论 ID 编辑已有评论的正文，保留请求正文内容。

#### Scenario: 从文件或标准输入编辑评论

- **WHEN** 用户运行 `mr comment-edit <mr> --repo <repo> --comment <id> --body-file <file>` 或 `--body-file -`
- **THEN** 系统读取完整多行正文并调用宿主更新指定评论的 content

#### Scenario: 通过文本参数编辑评论

- **WHEN** 用户运行 `mr comment-edit <mr> --repo <repo> --comment <id> --body <text>`
- **THEN** 系统保持正文内容，使用同一更新接口，仅传递 content 更新

#### Scenario: 评论编辑正文非法

- **WHEN** body 与 body-file 同时提供、正文只含空白、读取文件失败或目标 ID 缺失
- **THEN** 命令在写请求前失败并提供校验错误

### Requirement: 根讨论解决与重新开启

系统 SHALL 支持针对已确认根评论 ID 的 resolve/unresolve 显式写入，并依据读取的实际根状态展示结果。

#### Scenario: 解决或重开根讨论

- **WHEN** 用户执行 `mr resolve-comment <mr> --repo <repo> --comment <root-id>` 或 `mr unresolve-comment ...`
- **THEN** 系统先确认根 ID 属于该 MR，再使用宿主更新该根的 resolved 字段为 true 或 false
- **AND** 宿主按真实接口要求携带刚读取的原正文，扩展读回并核对正文及解决状态；位置和回复继续由服务端管理

#### Scenario: 用户提供子回复 ID

- **WHEN** 解决或重开命令收到当前 MR 中的子回复 ID
- **THEN** 系统在写入之前报告其根 ID 及针对根的显式命令

### Requirement: 评论更新结构化回执与读回

系统 SHALL 依据配套宿主的结构化更新回执和实际评论读回确认结果。

#### Scenario: 更新得到确认

- **WHEN** 宿主回执的 mergeRequestId、commentId、action、result 与请求相符，且读回确认目标属性已匹配
- **THEN** 命令输出目标 ID、动作和已验证的正文或解决状态

#### Scenario: 回执为业务失败或无法核对

- **WHEN** 宿主返回业务失败、回执目标/动作不符、写入超时、读回失败或属性不一致
- **THEN** 系统区分明确失败与结果未验证，以非零状态返回并提供按该 ID 重新读取的命令
- **AND** 不追加重复更新请求
