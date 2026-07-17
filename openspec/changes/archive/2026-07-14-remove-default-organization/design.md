## Context

当前 `build_service` 每次先调用 `load_config`：读取 `yunxiao auth status` 中的 endpoint 和登录用户 organization，缺失时回退到 `yunxiao config get organization`，再读取默认仓库。`YunxiaoConfig` 随后被 selector、service 和 API client 共享，所有 Codeup/Flow 路径都使用同一个 organization。

这个模型把会话属性误当成资源属性。真实环境中，一个凭证可以访问多个组织，而 repository、MR 和 pipeline 各自属于具体组织；使用登录用户 organization 会把合法 selector 发送到错误路径。当前 `yunxiao-cli` 已负责凭证、endpoint 和重试，因此 `yx-llm` 无需再建立第二套全局上下文。

本变更承接 `replace-yunxiao-api-with-cli`，保留其 `yunxiao api` 传输边界和现有规范化/渲染层。归档顺序必须先完成该前置变更。

## Goals / Non-Goals

**Goals:**

- 删除默认 organization 及其所有回退路径，并整体删除 `load_config`。
- 要求每个仓库/MR selector 自带 organization，在解析一次后贯穿同一命令的 Codeup 与 Flow 请求。
- 删除默认 repo 和 endpoint 预加载，让普通命令直接依赖 `yunxiao api` 的认证与连接行为。
- 保留规范化引用中的 `organization_id`，其来源改为 selector。
- 保持现有 MR 数据获取、写操作、规范化和文本渲染语义。

**Non-Goals:**

- 不自动遍历用户可见组织来猜测 repository 所属 organization。
- 不新增独立的 `--organization` 选项，也不保留旧默认值兼容期。
- 不把现有 raw API 调用改写成 `yunxiao mr`、`repo` 或 `run` 一等命令。
- 不重命名仅剩子进程执行与错误处理职责的 `config.py`；文件重命名不影响行为且会扩大 diff。
- 不改变云效 API 原始响应中的 organization 字段或现有数据解包规则。

## Decisions

### 1. 删除配置对象，服务与 API client 改为无全局资源上下文

删除 `load_config`、`YunxiaoConfig`、仅供其验证响应使用的用户 organization 模型，以及 endpoint/default repo 在诊断和规范化引用中的字段。`build_service` 直接创建只持有 command 名称的 `YunxiaoService`；`YunxiaoApiClient` 也只持有错误上下文所需的 command。

`run_yunxiao`、错误分类和凭据脱敏继续保留，因为它们是所有 `yunxiao api` 请求共用的安全边界，不属于默认配置概念。

备选方案是保留一个只含 endpoint/default repo 的配置对象。该对象没有必要：endpoint 已由 CLI 决定，而默认 repo 会继续允许缺失资源上下文，违背本变更目标。

### 2. selector 使用自包含的 organization/repository 地址

仓库地址统一为 `<organization>/<repository-id-or-full-path>`。首个 segment 是 organization，其余部分是传给 Codeup API 的 repository selector；`NormalizedRepo.display` 保留完整地址，便于错误输出和生成后续命令。Codeup URL 使用相同规则从 URL path 提取 organization、repository path 和可选 local MR ID。

`ParsedRepo` 承载解析出的 organization；`resolve_mr_ref` 不再接收配置对象，而是从 MR URL 或显式 `--repo` 构建 `NormalizedMrRef`。裸 repository ID 和仅有 local MR ID 的调用在 selector 边界失败。

备选方案包括保留默认 organization、在所有可见组织中搜索 repository、或新增独立 `--organization`。前两者会继续产生隐式路由或额外远端请求；独立 flag 会让 selector 和生成命令分裂。自包含地址是最小且可复现的契约。

### 3. organization 随请求模型传递，不存入 client

所有 Codeup 与 Flow request model 增加 `organization_id`，service 从当前 `NormalizedMrRef` 填入该值。API client 的 base-path helper 显式接收 request 中的 organization 并构造路径。

这样 client 保持无状态，同一 service 也不会因前一次请求污染下一次跨组织请求。Flow enrichment 继续使用当前 MR selector 的 organization，不根据登录用户或 pipeline ID 猜测。

备选方案是在解析后重建一个绑定 organization 的 client。它会增加 client 生命周期和测试注入分支，却没有减少实际传递点，因此不采用。

### 4. `doctor` 保留登录 probe，但删除配置完整性 probe

`doctor` 可以单独调用 `yunxiao auth status --json active` 验证 CLI 与活动登录；该调用只服务诊断，不参与普通命令构建。用户提供 repo/MR 时，`doctor` 先应用新 selector 规则，再执行现有远端详情 probe。

诊断输出移除 endpoint、organization 和 default repo 配置项。缺少这些默认值不再是不健康状态；缺少显式 selector 则只在确实需要定位资源时报告。

### 5. 破坏性迁移不提供兼容回退

README、仓库技能说明、错误提示、示例和生成命令全部改用带 organization 的 selector。测试删除 `load_config` 成功/回退场景，改为覆盖 URL、organization/path、organization/id、裸 ID 拒绝、local ID 缺少 repo、请求路径和跨组织隔离。

保留旧格式并尝试区分 `project/repo` 与 `organization/repo` 没有可靠依据；任何回退都会重新引入隐式组织。因此本次直接切断旧契约。

## Risks / Trade-offs

- [现有脚本使用裸 repository ID 或默认仓库后立即失败] → 以明确 selector 错误和带 organization 的替换示例完成迁移，不做静默猜测。
- [地址首段被用户误写成项目而不是 organization] → 错误输出始终回显完整解析目标；远端不可访问时保留 selector 与 local ID，便于纠正。
- [每个 request model 增加 organization 字段会产生机械修改] → 不引入继承层或 context factory；用一组聚焦路径测试锁定所有请求类型。
- [前置 OpenSpec 变更仍未归档，`yunxiao-cli-access` 尚未进入主 specs] → 先归档 `replace-yunxiao-api-with-cli`，再验证并归档本变更，避免能力契约顺序颠倒。
- [移除 endpoint 输出改变结构化引用] → 将其作为已声明的破坏性变更；organization 输出保留并改为真实资源来源。

## Migration Plan

1. 先归档已完成的 `replace-yunxiao-api-with-cli`，使 `yunxiao-cli-access` 成为主规格。
2. 按测试优先顺序修改 selector 契约，再把 organization 传入全部 request model 和 API path。
3. 删除 `load_config`、全局配置模型、默认 repo/endpoint 字段及对应诊断渲染。
4. 更新 README、仓库技能说明和生成命令示例。
5. 运行聚焦测试、完整测试、格式检查、严格 OpenSpec 校验和至少一个显式 organization 的只读 smoke。

回滚时整体回退本变更即可恢复默认上下文；不需要迁移或回滚持久化数据。

## Open Questions

无。
