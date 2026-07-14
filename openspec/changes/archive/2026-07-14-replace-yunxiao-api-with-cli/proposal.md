## Why

`yx-llm` 当前自行读取 token、组织和 endpoint 配置并直接调用云效 OpenAPI，既重复了 `yunxiao` CLI 已有的认证与配置能力，也要求用户维护第二套环境变量和配置文件。改为统一通过 `yunxiao` CLI 访问云效后，用户只需完成一次 `yunxiao auth login`，`yx-llm` 即可复用同一套登录状态与上下文。

## What Changes

- **BREAKING**：移除 `YUNXIAO_TOKEN`、`YUNXIAO_ORG_ID`、`YUNXIAO_ENDPOINT` 和 `.yx-llm.toml` 等 `yx-llm` 专属云效认证/连接配置入口。
- **BREAKING**：运行时要求系统可执行路径中存在已登录的 `yunxiao` CLI。
- 所有云效读写操作统一通过 `yunxiao` 子进程执行，不再由 Python 代码直接发送 OpenAPI HTTP 请求或接触访问令牌。
- 通过 `yunxiao api` 执行现有 OpenAPI 请求，复用原始响应结构，避免重写上层规范化和输出逻辑。
- 保持现有 `yx-llm` 命令、结构化输出、MR 上下文组装和写操作语义不变，并把 CLI 缺失、未登录、权限、请求失败和无效 JSON 转换为现有错误模型。
- 更新 `doctor`、文档和测试，使其验证 `yunxiao` CLI 可用性与登录状态，而不是检查环境变量和自有 token。
- 删除不再使用的直接 HTTP 客户端依赖与认证头处理代码。

## Capabilities

### New Capabilities

- `yunxiao-cli-access`：规定 `yx-llm` 如何仅通过 `yunxiao` CLI 访问云效、复用其认证与上下文，并保持现有命令行为和错误边界。

### Modified Capabilities

无。

## Impact

- 主要影响 `src/yx_llm/api.py`、`config.py`、`service.py`、`cli.py`、`models.py`、相关测试和 README。
- Python 运行时不再直接依赖 `httpx`，新增外部运行时依赖 `yunxiao` CLI（来源：`gouzil/yunxiao-cli`）。
- 用户需要从旧的 `yx-llm` 环境变量/配置迁移到 `yunxiao auth login` 与 `yunxiao config`；现有 `yx-llm mr ...` 命令接口保持不变。
- 云效 API 路径和响应模型继续作为 `yunxiao api` 的输入输出契约，但认证、重试、endpoint 和 organization 解析由 `yunxiao` CLI 负责。
