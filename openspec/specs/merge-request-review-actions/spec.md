# merge-request-review-actions Specification

## Purpose
TBD - created by archiving change add-yunxiao-llm-mr-cli. Update Purpose after archive.
## Requirements
### Requirement: 普通合并请求评论
系统 SHALL 允许用户通过 inline text、文件或标准输入创建 Codeup 合并请求普通评论。

#### Scenario: 用户从文件创建普通评论
- **WHEN** 用户运行 `mr comment <localId> --repo <repo> --body-file <path>`
- **THEN** 系统把文件内容作为合并请求评论发布，并在可用时打印创建出的评论标识或 URL

#### Scenario: 评论正文为空
- **WHEN** 解析后的评论正文为空或只包含空白字符
- **THEN** 命令在发起写请求前失败，并告知用户正文不能为空

### Requirement: 评审意见提交
系统 SHALL 允许用户使用云效支持的评审结果提交 Codeup 合并请求评审意见。

#### Scenario: 用户通过合并请求
- **WHEN** 用户运行 `mr review <localId> --repo <repo> --opinion PASS --body-file <path>`
- **THEN** 系统使用提供的正文提交 PASS 评审意见，并在可用时打印 resulting review status

#### Scenario: 用户要求修改
- **WHEN** 用户运行 `mr review <localId> --repo <repo> --opinion NOT_PASS --body-file <path>`
- **THEN** 系统使用提供的正文提交 NOT_PASS 评审意见，并在可用时打印 resulting review status

### Requirement: 单行行内评论准备
系统 SHALL 要求行内评审评论使用由 diff review workflow 产出或验证过的单个行号和 patchset metadata；系统 SHALL NOT 声称支持单个 API 请求锚定多行代码范围。

#### Scenario: 用户请求行内评论命令模板
- **WHEN** 用户运行 `mr diff-start <localId> --repo <repo>` 且可评论行 metadata 可用
- **THEN** 输出包含单行行内评论命令模板，模板中带有仓库、合并请求 ID、文件路径、单个行号和 patchset identifiers

#### Scenario: 用户需要评论多行代码
- **WHEN** 用户需要反馈某个文件中的多行代码范围
- **THEN** 系统提示该 API 只支持单行锚点，并建议锚定到其中一行后在正文中描述范围，或创建多条单行行内评论

#### Scenario: 行内评论目标未验证
- **WHEN** 用户尝试创建行内评论，但缺少必要文件路径、行号或 patchset identifiers
- **THEN** 命令在发起写请求前失败，并提示用户刷新 diff review context

### Requirement: 写命令安全性
系统 SHALL 让写操作保持显式，并且在 API 失败时不隐藏目标合并请求或动作类型。

#### Scenario: 写 API 成功
- **WHEN** 评论、行内评论或评审意见命令成功
- **THEN** 命令打印已执行动作、目标合并请求 selector，以及可用时的 created 或 updated resource identifier

#### Scenario: 写 API 失败
- **WHEN** 云效拒绝评论或评审写请求
- **THEN** 命令报告动作类型、目标合并请求 selector、可识别时的失败分类，以及最安全的下一步诊断命令
