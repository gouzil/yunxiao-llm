## 1. 锁定 CLI 进程边界

- [x] 1.1 为 `yunxiao auth status --json active,endpoint,user`、`yunxiao config get repo` 的成功、CLI 缺失、未登录和 organization 缺失场景添加失败优先测试
- [x] 1.2 实现仅通过公开 `yunxiao` 命令加载 endpoint、organization 和可选默认仓库的运行时上下文，并确认旧环境变量/TOML 不再参与加载
- [x] 1.3 为 `yunxiao api <METHOD> <PATH> --plain` 的 argv、查询参数编码、JSON body、成功解包、非零退出、空输出和无效 JSON 添加失败优先测试
- [x] 1.4 使用标准库 `subprocess`、`json` 和 URL 编码实现统一 CLI 执行边界，禁止 shell 执行并转换脱敏后的 `YxLlmError`

## 2. 切换现有云效访问链路

- [x] 2.1 将 `YunxiaoApiClient` 的全部 Codeup/Flow 请求切换到 CLI 执行边界，同时保留现有方法、请求模型、路径和 `unwrap_data` 语义
- [x] 2.2 调整服务构建、selector 所需上下文和配置模型，移除 token、认证头、环境变量及 `.yx-llm.toml` 读取路径
- [x] 2.3 更新 `doctor` 及其测试，使其报告 `yunxiao` CLI、活动登录、organization 和可选 repo/MR 远端探测状态
- [x] 2.4 运行现有 CLI、service、normalization 测试并修正兼容性差异，确保 `mr view/comments/files/diff-start/checks/comment/review-comment/review` 的参数和输出模型不变

## 3. 清理依赖与迁移文档

- [x] 3.1 从项目依赖和源码中删除不再使用的 `httpx`、认证头及旧配置辅助代码，并更新锁文件（如存在）
- [x] 3.2 更新 README 的安装、配置、doctor、权限和真实冒烟测试说明，改为 `yunxiao auth login`、`yunxiao auth status` 与可选 `yunxiao config set repo`
- [x] 3.3 在迁移说明中明确旧 `YUNXIAO_*`/`.yx-llm.toml` 不再生效、`yunxiao` CLI 是必需运行时依赖及回滚方式

## 4. 验证

- [x] 4.1 运行 `uv run pytest -q` 和 `uv run prek run --all-files`，修复所有回归与静态检查问题
- [x] 4.2 使用已登录的本机 `yunxiao` CLI 执行 `yx-llm doctor` 和至少一个只读 MR 命令冒烟测试，确认无需设置 `yx-llm` 专属环境变量
- [x] 4.3 搜索源码和文档，确认除迁移说明/测试断言外不存在直接 `httpx` 云效请求、token 读取或旧配置入口
