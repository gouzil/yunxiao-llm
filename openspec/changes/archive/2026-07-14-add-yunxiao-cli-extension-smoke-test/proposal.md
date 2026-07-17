## Why

`yx-llm` 尚未通过 `yunxiao-cli` 的真实扩展安装与命令分发路径验证，当前测试无法发现扩展入口命名、可执行权限、宿主参数透传或敏感环境变量泄漏等集成问题。尤其是宿主执行器当前继承完整父进程环境，不能据此声称 PAT 不会传给扩展；需要增加一个可重复运行的本地冒烟任务验证真实边界。

## What Changes

- 提供符合 `yunxiao-<name>` 约定的最小扩展入口，并继续复用现有 `yx-llm` CLI 实现。
- 增加一个通过 `yunxiao extension install <local-path> --yes` 安装本仓库、再由 `yunxiao llm` 分发命令的冒烟测试任务。
- 文档化扩展安装、`yx-llm` 到 `yunxiao llm` 的命令映射、完整 repo selector 要求，以及命令冲突时的 `yunxiao extension exec llm` 入口。
- 在父进程设置哨兵 `YUNXIAO_TOKEN`，通过临时探针扩展断言宿主没有把该变量传入扩展进程。
- 隔离测试使用的扩展状态，验证完成后清理，避免覆盖开发者已有的本地扩展。
- 不新增测试框架，也不在此任务中执行需要真实云效数据的写操作。

## Capabilities

### New Capabilities

- `yunxiao-extension-validation`: 规定 `yx-llm` 作为本地 `yunxiao-cli` 扩展时的入口、安装、现有命令映射、分发、敏感环境变量隔离和安全清理要求。

### Modified Capabilities

无。

## Impact

- 影响扩展入口、项目脚本配置、测试/检查命令和开发文档。
- 运行冒烟任务时依赖本机可执行的 `yunxiao` CLI；Python 运行时依赖保持不变。
- PAT 环境变量过滤必须在 `yunxiao-cli` 的共享扩展执行边界修复；当前 repo-local change 只负责提供会在泄漏时失败的验收任务。
- 不改变现有 `yx-llm` 命令参数、输出模型或云效 API 行为。
