# yunxiao-extension-validation Specification

## Purpose
TBD - created by archiving change add-yunxiao-cli-extension-smoke-test. Update Purpose after archive.
## Requirements
### Requirement: 仓库提供 Yunxiao CLI 扩展入口
仓库 MUST 在根目录提供符合 `yunxiao-<name>` 命名约定的可执行入口，并 MUST 将所有参数和退出状态交给现有 `yx-llm` CLI 处理。

#### Scenario: 本地安装扩展
- **WHEN** 用户通过 `yunxiao extension install <仓库路径> --yes` 安装本仓库
- **THEN** `yunxiao-cli` 成功识别并安装名为 `llm` 的本地扩展

#### Scenario: 宿主分发命令
- **WHEN** 用户执行 `yunxiao llm --help`
- **THEN** 宿主调用仓库的扩展入口并返回现有 `yx-llm` 帮助输出和成功退出状态

#### Scenario: 现有命令通过扩展入口执行
- **WHEN** 用户执行 `yunxiao llm doctor <参数>` 或 `yunxiao llm mr <子命令> <参数>`
- **THEN** 扩展 MUST 将参数、标准输入输出和退出状态交给对应的 `yx-llm` 命令，且 MUST NOT 引入第二套命令契约

#### Scenario: 扩展名称与核心命令或别名冲突
- **WHEN** `llm` 不能作为宿主顶层命令直接分发
- **THEN** 用户 MUST 能通过 `yunxiao extension exec llm <参数>` 显式执行相同扩展命令

#### Scenario: 仓库 selector 保持完整
- **WHEN** 用户通过扩展入口执行需要仓库上下文的 MR 命令
- **THEN** 命令 MUST 继续要求 Codeup URL 或 `<organization>/<repository-id-or-full-path>`，且 MUST NOT 从宿主默认 organization 或 repo 补全 selector

### Requirement: 扩展冒烟任务隔离本地状态
项目 MUST 提供一个使用真实 `yunxiao-cli` 完成本地安装、发现和分发验证的可执行冒烟任务，并 MUST 将扩展数据与状态限制在临时目录中。该任务 MUST 验证宿主不会通过扩展进程环境传递 `YUNXIAO_TOKEN`，但 MUST NOT 将此描述为扩展进程受到安全沙箱隔离。

#### Scenario: 冒烟任务成功
- **WHEN** 开发者在已安装 `yunxiao` 和 `uv` 的环境中运行扩展冒烟任务
- **THEN** 任务依次安装当前仓库、确认 `llm` 扩展可见、执行 `yunxiao llm --help`，并在结束时删除临时状态

#### Scenario: 缺少必要命令
- **WHEN** 扩展冒烟任务找不到 `yunxiao` 或 `uv`
- **THEN** 任务 MUST 在安装前失败并明确指出缺少的命令

#### Scenario: PAT 环境变量未传入扩展
- **WHEN** 冒烟任务在父进程设置哨兵 `YUNXIAO_TOKEN` 并通过 `yunxiao-cli` 执行临时探针扩展
- **THEN** 探针进程 MUST 观察不到 `YUNXIAO_TOKEN`，否则任务 MUST 返回非零状态

#### Scenario: 验证失败后的清理
- **WHEN** 安装、发现或命令分发中的任一步骤失败
- **THEN** 任务 MUST 返回非零状态并删除测试创建的临时扩展状态，且 MUST NOT 修改用户默认的 Yunxiao CLI 扩展目录
