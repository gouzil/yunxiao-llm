## Context

当前 `YunxiaoApiClient` 使用 `httpx` 直接请求 10 类 Codeup/Flow OpenAPI，上层 `YunxiaoService` 再把原始响应规范化为稳定的 `yx-llm` 输出。认证和连接上下文来自 `YUNXIAO_TOKEN`、`YUNXIAO_ORG_ID`、`YUNXIAO_ENDPOINT` 以及 `.yx-llm.toml`，与 `yunxiao` CLI 的 keyring 登录和配置形成两套状态。

本机 `yunxiao` CLI 已提供 `auth status`、`config get` 和 `api <method> <path>`。其中 `yunxiao api ... --plain` 会把 OpenAPI 原始 JSON body 输出到 stdout，并由 CLI 统一处理凭据、endpoint、重试和 API 错误，适合在不改动上层规范化逻辑的前提下替换现有 HTTP 层。

## Goals / Non-Goals

**Goals:**

- `yx-llm` 的所有云效网络访问都经由 `yunxiao` CLI，Python 进程不再读取或持有云效 token。
- 删除 `yx-llm` 专属的认证/连接配置，并从 `yunxiao auth status`、`yunxiao config get repo` 获取必要上下文。
- 保持现有 Typer 命令、业务编排、规范化模型和面向 LLM 的输出兼容。
- 对 CLI 缺失、未登录、权限/API 失败和非 JSON 输出提供可操作的结构化错误。

**Non-Goals:**

- 不把 `yx-llm` 的命令改造成 `yunxiao mr` 的别名，也不删除 `yx-llm` 特有的上下文组装能力。
- 不读取或解析 `yunxiao` CLI 的 keyring、凭据文件或内部配置文件。
- 不在本次变更中扩展新的云效功能、重做响应模型或改变 MR 评论/评审语义。
- 不保留旧环境变量和 `.yx-llm.toml` 的兼容回退；迁移方式是配置并登录 `yunxiao` CLI。

## Decisions

### 1. 在现有 API 边界内改用 `yunxiao api`

保留现有请求模型及 `YunxiaoApiClient` 对上层暴露的方法集合，把底层 `_request` 改为使用标准库 `subprocess.run` 执行：

```text
yunxiao api <METHOD> <PATH_WITH_QUERY> --plain [--body <JSON>]
```

参数以 argv 列表传入且不启用 shell。查询参数使用标准库 URL 编码后拼入 path；请求体使用现有 Pydantic alias 序列化结果编码为紧凑 JSON。成功时解析 stdout，并继续使用已有 `unwrap_data` 行为。

备选方案一是逐个改用 `yunxiao mr view/files/diff/comment/...` 等一等命令。该方案会引入不同的命令输出模型，且评论过滤、patchset、commit status 等现有细粒度请求无法一一对应，需要重写大量规范化逻辑，因此不采用。备选方案二是直接复用 CLI 的凭据文件并继续用 `httpx`，这会耦合私有存储格式且让 Python 再次接触 token，违背目标。

### 2. 通过公开 CLI 命令解析运行上下文

服务构建时执行 `yunxiao auth status --json active,endpoint,user`，验证 `active` 并从 `endpoint` 与 `user.organization` 建立运行时上下文；执行 `yunxiao config get repo` 获取可选默认仓库。显式 `--repo` 继续优先于默认仓库。

运行时可以继续复用现有配置数据结构承载这些非敏感值，但删除环境变量、TOML 和认证头加载逻辑。这样无需为迁移同时重写 selector 和输出中的 endpoint/organization 字段。

### 3. 让 `yunxiao` CLI 成为认证、连接和重试的唯一所有者

`yx-llm` 不向子进程传递 token、endpoint 或 organization 环境变量，也不自行重试 OpenAPI。CLI 根据自己的 flag/env/repo/global/keyring 优先级解析上下文；`yx-llm` 仅消费公开命令的 stdout/stderr 和退出码。

### 4. 在一个边界统一转换子进程错误

公共执行函数负责处理可执行文件不存在、非零退出码、空输出和无效 JSON。已知的未登录/认证、权限和网络/API 错误转换为现有 `YxLlmError` 类别；无法可靠细分的 CLI 失败归为 `api`，并保留脱敏后的 stderr 摘要和被调用的 `yx-llm` 命令上下文。错误内容不得包含 CLI 凭据或完整环境。

### 5. 只测试进程边界，复用现有上层测试

单元测试 monkeypatch `subprocess.run`，覆盖 argv/查询参数/JSON body、成功解析、缺失 CLI、未登录、非零退出和无效 JSON。现有 fixture 驱动的 service/normalization 测试继续验证输出兼容；不引入新的 runner 抽象或测试框架。可选真实冒烟测试改为先验证 `yunxiao auth status`，再执行只读 `yx-llm` 命令。

## Risks / Trade-offs

- [每次调用创建子进程，延迟高于进程内 HTTP] → `yx-llm` 本身是交互式 CLI，先接受该开销；只有实际测量表明明显影响体验时再考虑批量接口或长驻进程。
- [`yunxiao api --plain` 输出或错误文案变化可能破坏解析] → 只依赖 JSON stdout、退出码和少量稳定字段；用契约测试锁定调用格式及错误回退。
- [CLI 认证账号存在但 organization 为空] → 在发起远端请求前返回明确的配置错误，并提示使用 `yunxiao auth login` 或 `yunxiao config set organization` 修复。
- [移除旧配置会中断现有脚本] → 在 README 明确破坏性迁移步骤，并让 `doctor` 给出准确的安装/登录提示。
- [raw API 仍要求 `yx-llm` 维护路径和响应模型] → 本次目标是统一认证与传输而非消除 API 知识；等 `yunxiao` 一等命令提供稳定且完整的 JSON 契约后再评估迁移。

## Migration Plan

1. 先实现并测试 CLI 执行边界和公开上下文解析，再切换现有 API 方法。
2. 更新 `doctor`、配置加载、README 和冒烟测试说明，删除旧环境变量/TOML 路径及 `httpx` 依赖。
3. 运行现有测试、静态检查和只读真实冒烟测试，确认输出兼容且 Python 进程不再直接访问云效 HTTP。
4. 发布说明要求用户安装 `yunxiao`、执行 `yunxiao auth login`，并按需设置 `yunxiao config set repo ...`。
5. 若需要回滚，恢复上一版本并临时重新提供旧环境变量；不在新版本中维护双路径开关。

## Open Questions

无。实现以当前已验证的 `yunxiao auth status --json active,endpoint,user`、`yunxiao config get repo` 和 `yunxiao api ... --plain` 契约为准。
