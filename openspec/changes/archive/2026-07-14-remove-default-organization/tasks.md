## 1. 锁定显式 organization selector 契约

- [x] 1.1 为 Codeup MR URL、`<organization>/<project>/<repo>`、`<organization>/<repository-id>`、裸 repository ID 拒绝和 local MR ID 缺少 `--repo` 添加失败优先测试，并断言生成命令保留完整 organization/repository 地址
- [x] 1.2 调整 `ParsedRepo`、`parse_repo_selector` 和 `resolve_mr_ref`，从 selector 解析 organization，删除裸 ID source、配置参数和默认仓库回退，并从规范化引用移除 endpoint

## 2. 将 organization 改为请求级上下文

- [x] 2.1 为全部 Codeup 请求及 Flow 补充请求添加路径测试，覆盖同一 service 连续访问不同 organization 时不会复用前一次上下文
- [x] 2.2 为现有 Codeup/Flow request model 增加 `organization_id`，让 API base-path helper 从当前 request 构造 organization 路径，并删除 API client 持有的全局配置
- [x] 2.3 更新 `YunxiaoService` 的全部请求构造点，使其从当前 `NormalizedMrRef` 传入 organization，同时保持现有查询参数、body alias、解包和规范化语义

## 3. 删除配置加载和默认上下文诊断

- [x] 3.1 添加失败优先测试，证明普通 MR 命令构建 service 时不调用 auth/config 预加载，并覆盖 `doctor` 的 CLI、活动登录、显式 repo/MR probe 和缺少默认值不失败场景
- [x] 3.2 删除 `load_config`、`YunxiaoConfig`、仅供其使用的认证用户模型，以及 default repo/endpoint/默认 organization 的输出字段；让 `build_service` 直接构建无状态 service/client
- [x] 3.3 调整 `doctor` 和渲染逻辑，仅保留 CLI、活动登录及可选显式资源 probe，同时继续复用统一的 CLI 缺失、错误分类和凭据脱敏边界

## 4. 更新调用契约文档

- [x] 4.1 更新 README 中的安装后配置、doctor、repo/MR selector、迁移说明和命令示例，删除 `config get/set organization`、默认 repo 与裸 repository ID 指引
- [x] 4.2 更新 `skills/yunxiao-conversation/SKILL.md`，要求代理传入带 organization 的 Codeup URL 或仓库地址，并保持生成的后续命令使用同一完整 selector

## 5. 验证与只读 smoke

- [x] 5.1 运行 selector/API/CLI 聚焦测试和完整 `pytest`，再运行现有格式检查与 `git diff --check`
- [x] 5.2 在先完成 `replace-yunxiao-api-with-cli` 归档的前提下，严格校验本 OpenSpec 变更及受影响主规格
- [x] 5.3 使用显式 `<organization>/<repository-id-or-full-path>` 或 Codeup MR URL 运行 `doctor` 和一个只读 MR 命令，确认未读取默认 organization/repo 且跨组织路径正确
