## Context

`yunxiao-cli` 将扩展定义为源码目录中的 `yunxiao-<name>` 可执行文件。本仓库目录名符合 `yunxiao-llm` 约定，但当前只通过 Python 项目脚本暴露 `yx-llm`，因此无法直接走 `yunxiao extension install . --yes` 的本地扩展路径。现有 pytest 也只覆盖进程内 CLI 行为，没有覆盖宿主安装和未知命令分发。宿主的 `RealExecRunner` 当前使用 `append(os.Environ(), env...)`，因此父进程中的 `YUNXIAO_TOKEN` 会被扩展继承；“PAT 不会传给扩展”只能在过滤该变量后表述为“宿主不通过环境变量传递 PAT”，不能表述为扩展进程被安全沙箱隔离。

## Goals / Non-Goals

**Goals:**

- 让仓库根目录满足 `yunxiao-cli` 的本地扩展入口契约。
- 提供一个可重复运行的任务，验证本地安装、扩展发现和 `yunxiao llm` 参数分发。
- 让用户通过 `yunxiao llm` 使用全部现有 `doctor` 和 `mr` 命令，不产生第二套参数或输出契约。
- 验证父进程中的 `YUNXIAO_TOKEN` 不会出现在扩展进程环境中。
- 隔离并自动清理冒烟任务的扩展数据与状态。

**Non-Goals:**

- 不复制或重写现有 Typer 命令。
- 不增加新的测试框架、扩展清单格式或安装器。
- 不在本 repo-local change 内修改兄弟仓库 `yunxiao-cli` 的执行器，也不把扩展描述为无法访问同一用户的其他本地资源。
- 不把需要真实账号或写操作的云效端到端测试纳入默认冒烟任务。

## Decisions

1. 在仓库根目录增加一个可执行的 `yunxiao-llm` 薄入口，只负责从扩展目录调用现有 `yx-llm` 项目脚本并原样转发参数。直接新增同名 Python console script 不能满足 `yunxiao-cli` 在源码目录中查找入口的契约；复制 CLI 实现则会产生两套行为。
2. 用一个 shell 冒烟脚本串联真实 `yunxiao` 命令：设置临时 `YUNXIAO_CONFIG_DIR`，安装当前仓库，确认扩展列表，再执行 `yunxiao llm --help`。这覆盖宿主路径且不依赖网络或账号数据；只调用 `uv run yx-llm --help` 无法验证扩展分发。
3. 同一脚本临时创建并安装一个最小探针扩展，在父进程设置哨兵 `YUNXIAO_TOKEN` 后执行探针；探针发现该变量即返回非零状态。无需给生产 `yx-llm` 增加调试命令，也能直接验证 `yunxiao-cli` 的共享执行边界。
4. 冒烟脚本使用标准 shell、`mktemp` 和 `trap`，并在缺少 `yunxiao` 或 `uv` 时立即给出错误。测试状态始终落入临时目录，不读取或改写开发者的扩展安装记录。
5. 将冒烟脚本接入现有开发检查说明，但不自动加入每次 pytest；当 CI 安装了满足 PAT 环境隔离要求的 `yunxiao-cli` 后可直接复用同一任务。
6. README 将 `uv run yx-llm <args>` 映射为 `yunxiao llm <args>`，并说明：repo selector 仍须显式携带 organization；核心命令或 alias 冲突时使用 `yunxiao extension exec llm <args>`；本地安装通过链接跟随源码修改，通常无需重复安装。原生 `yunxiao mr` 与模型友好文本入口 `yunxiao llm mr` 保持不同职责。

## Risks / Trade-offs

- [根入口依赖 `uv`] → 在任务开始时显式检查 `uv`，沿用仓库已有的 `uv run` 工作流，不引入新的运行器。
- [不同 `yunxiao-cli` 版本的扩展契约发生变化] → 通过真实公开命令执行冒烟，使不兼容直接失败，而不是复制宿主内部逻辑。
- [当前 `yunxiao-cli` 会把哨兵 PAT 传给探针] → 让冒烟任务保持失败，直到兄弟仓库在 `RealExecRunner` 的共享环境构造处过滤 `YUNXIAO_TOKEN`；不在 `yx-llm` 入口绕过问题。
- [扩展仍与宿主运行在同一用户权限下] → 文档只承诺不经环境变量传递 PAT，并继续要求用户审查和信任扩展源码，不宣称存在沙箱。
- [异常退出遗留测试状态] → 使用 `trap` 删除临时配置目录；测试不触碰默认用户目录。
