## 1. 扩展入口

- [x] 1.1 在仓库根目录增加可执行的 `yunxiao-llm` 薄入口，使用扩展目录启动现有 `yx-llm` 并原样传递参数与退出状态

## 2. Yunxiao CLI 冒烟任务

- [x] 2.1 增加一个可执行脚本：检查 `yunxiao`/`uv`，用临时 `YUNXIAO_CONFIG_DIR` 安装当前仓库，验证扩展列表和 `yunxiao llm --help`，并通过 `trap` 清理状态
- [x] 2.2 在同一脚本中临时创建 PAT 探针扩展：父进程设置哨兵 `YUNXIAO_TOKEN`，通过 `yunxiao-cli` 安装并执行探针，断言扩展环境中不存在该变量
- [x] 2.3 在 README 增加扩展使用说明：本地安装、`yx-llm` 到 `yunxiao llm` 的命令映射、`doctor`/`mr` 示例、完整 repo selector 要求及 `yunxiao extension exec llm` 冲突兜底
- [x] 2.4 在 README 的开发检查中记录冒烟任务、本机依赖、本地链接安装无需重复安装，以及准确安全边界：宿主不通过环境变量传递 PAT，但扩展未被沙箱隔离

## 3. 验证

- [ ] 3.1 使用哨兵 `YUNXIAO_TOKEN` 运行扩展冒烟任务，确认 PAT 泄漏会使任务失败、修复后的宿主可通过，并确认用户默认 Yunxiao CLI 扩展目录未被修改
- [x] 3.2 使用已登录的本机 `yunxiao` CLI，通过 `yunxiao llm doctor` 和至少一个 `yunxiao llm mr` 只读命令验证真实凭据桥接、完整 selector 和模型友好输出
- [x] 3.3 运行 `uv run pytest -q` 和 `uv run prek run --all-files`，确认现有 `yx-llm` 行为无回归
