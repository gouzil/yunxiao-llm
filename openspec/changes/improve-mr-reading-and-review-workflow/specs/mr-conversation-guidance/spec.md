## ADDED Requirements

### Requirement: 按需加载 Agent 评审指引

系统 SHALL 提供可独立安装的 `yunxiao-conversation` skill 入口及其同版本参考文档，覆盖阅读、评审、发布、CI 与合并流程。

#### Scenario: Agent 首次读取 MR

- **WHEN** Agent 使用当前 skill 检查 MR
- **THEN** 入口提供完整 selector、简览、全范围讨论索引和按 ID 读取的实际命令，按需链接相应的阅读/时间线参考
- **AND** 指引包含 snapshot version 1 的完整数据入口及旧 view 输出的迁移方式

#### Scenario: Agent 处理较早的评论或刷新

- **WHEN** Agent 需要旧讨论或前次读取以来的变化
- **THEN** 指引要求使用稳定根/回复 ID 查阅原文，使用抓取起点增量读取，明确未知状态和实时分页证据边界

#### Scenario: Agent 执行评审及发布

- **WHEN** Agent 经授权修改、回复、编辑或解决讨论
- **THEN** 相应参考文档描述正文保真、原始讨论、fresh diff/patchset 坐标、结构化回执和按 ID 读回，说明不确定结果的查询恢复路径
- **AND** 现有图片上传流程和关联文件、分支及部分成功回执的处理说明随 skill 提供

#### Scenario: Agent 读取合并条件或执行经授权合并

- **WHEN** Agent 需要评估或执行合并
- **THEN** 对应参考文档指明当前源 head、MR 卡点、必需 CI 检查及冲突状态的真实来源，以及宿主现有合并命令和最终 MR 状态验证

#### Scenario: Skill 安装和命令版本匹配

- **WHEN** 用户安装该版本 skill 并按示例执行
- **THEN** skill 提供有效的安装路径、与 CLI 一致的命令和全部所引用的文件，显示原生 P1 能力要求
