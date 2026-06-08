# yx-llm

`yx-llm` 是一个面向云效 Codeup 合并请求的 Python CLI。它把合并请求里的元信息、评论、patchset、变更文件、diff、commit status 和可选 Flow 运行详情整理成适合 LLM 阅读的结构化文本，并在输出中给出下一步可执行命令。

它借鉴 `gh-llm` 的交互方式，但不伪装成 GitHub CLI，也不做 GitHub 兼容层。第一版直接使用云效 OpenAPI，并保留云效自己的概念：MR local ID、Codeup 仓库 selector、patchset ID、commit status、PASS/NOT_PASS 评审意见。

## 安装

```bash
pip install -e .
```

安装后可用命令：

```bash
yx-llm
```

## 本地检查

项目使用 `prek` 运行常见提交前检查和 Ruff：

```bash
uv sync --extra test --extra dev
uv run prek run --all-files
uv run pytest -q
```

## 配置

访问 token 只从 `YUNXIAO_TOKEN` 环境变量读取，不写入本地配置文件。

```bash
export YUNXIAO_ENDPOINT='https://devops.example.com'
export YUNXIAO_ORG_ID='<organization-id>'
export YUNXIAO_TOKEN='<personal-access-token>'
```

非敏感默认值可以来自环境变量，也可以写在当前目录的 `.yx-llm.toml` 或 `~/.config/yx-llm/config.toml` 中：

```toml
endpoint = "https://devops.example.com"
organization_id = "64f0c2a9"
default_repo = "platform/order-service"
```

## 令牌权限

云效个人访问令牌需要按最小权限配置。云效文档说明，使用个人访问令牌调用 API 时，只能调用有对应权限点的接口；创建令牌时也建议按最小化原则选择权限。

只读使用建议勾选：

| CLI 能力 | 云效产品 | 资源 | 权限 |
| --- | --- | --- | --- |
| `doctor --repo --mr`、`mr view`、`mr comments`、`mr files` | 代码管理 | 合并请求 | 只读 |
| `mr diff-start` | 代码管理 | 代码比较 | 只读 |
| `mr view` / `mr checks` 的检查摘要 | 代码管理 | 提交状态 | 只读 |
| Flow 详情增强，可选 | 流水线 | 流水线运行实例 | 只读 |

如果需要发表评论、行内评论或提交评审意见，额外需要：

| CLI 能力 | 云效产品 | 资源 | 权限 |
| --- | --- | --- | --- |
| `mr comment`、`mr review-comment`、`mr review` | 代码管理 | 合并请求 | 读写 |

如果你的云效界面还是旧版 token 权限，文档中说明 `repo` 和 `group` 代表代码库或代码组下的全部资源。此时只读命令至少需要目标代码库的读权限；写评论和提交评审意见需要目标代码库的写权限。

参考官方文档：

- [个人访问令牌](https://help.aliyun.com/zh/yunxiao/user-guide/personal-access-token)
- [GetChangeRequest - 查询合并请求](https://help.aliyun.com/zh/yunxiao/developer-reference/getchangerequest-query-merge-request)
- [CreateChangeRequestComment - 创建合并请求评论](https://help.aliyun.com/zh/yunxiao/developer-reference/createchangerequestcomment)
- [ReviewChangeRequest - 评审合并请求](https://help.aliyun.com/zh/yunxiao/developer-reference/reviewchangerequest-review-merge-request)
- [GetCompare - 查询代码比较内容](https://help.aliyun.com/zh/yunxiao/developer-reference/getcompare)
- [ListCommitStatuses - 查询提交状态列表](https://help.aliyun.com/zh/yunxiao/developer-reference/listcommitstatuses-query-the-submission-status-list)
- [GetPipelineRun - 获取流水线运行实例](https://help.aliyun.com/zh/yunxiao/developer-reference/getpipelinerun)

## 命令

检查本地配置和可选远端连通性：

```bash
yx-llm doctor --repo platform/order-service --mr 128
```

渲染 MR 上下文：

```bash
yx-llm mr view 128 --repo platform/order-service
yx-llm mr view 'https://codeup.example.com/platform/order-service/merge_request/128'
```

加载评论、变更文件、检查结果和 diff review 上下文：

```bash
yx-llm mr comments 128 --repo platform/order-service
yx-llm mr files 128 --repo platform/order-service --page 1 --page-size 20
yx-llm mr checks 128 --repo platform/order-service
yx-llm mr diff-start 128 --repo platform/order-service --path src/orders/service.py
```

发表评论和评审意见：

```bash
yx-llm mr comment 128 --repo platform/order-service --body-file reply.md
yx-llm mr review 128 --repo platform/order-service --opinion PASS --body-file review.md
yx-llm mr review 128 --repo platform/order-service --opinion NOT_PASS --body '需要修改。'
```

行内评论必须使用 `mr diff-start` 输出的单行坐标和 patchset 标识：

```bash
yx-llm mr review-comment 128 \
  --repo platform/order-service \
  --path src/orders/service.py \
  --line 90 \
  --patchset PS_SOURCE_8d91 \
  --from-patchset PS_TARGET_7a10 \
  --to-patchset PS_SOURCE_8d91 \
  --body '这里返回 existing 前需要确认状态不是 CANCELLED。'
```

## 已知限制

- 时间线是合成时间线，只包含评论、patchset 和 commit status。
- MR 状态历史不会从当前 MR 状态快照中伪造出来。
- 检查结果来源是最新 `MERGE_SOURCE` patchset commit 上的 Codeup commit status。
- Flow 详情是尽力补充，只从 commit status `targetUrl` 或显式 pipeline IDs 加载。
- 云效行内评论 API 暴露的是单个 `line_number`；一个请求不能锚定多行范围。
- 令牌会被脱敏，不会出现在普通输出或诊断输出中。

## 可选真实环境冒烟测试

默认测试使用 fixture，不需要真实云效账号。要用真实测试 MR 手动验证，可以执行：

```bash
export YUNXIAO_ENDPOINT='https://devops.example.com'
export YUNXIAO_ORG_ID='<organization-id>'
export YUNXIAO_TOKEN='<personal-access-token>'
export YX_LLM_SMOKE_REPO='platform/order-service'
export YX_LLM_SMOKE_MR='128'

yx-llm doctor --repo "$YX_LLM_SMOKE_REPO" --mr "$YX_LLM_SMOKE_MR"
yx-llm mr view "$YX_LLM_SMOKE_MR" --repo "$YX_LLM_SMOKE_REPO"
yx-llm mr diff-start "$YX_LLM_SMOKE_MR" --repo "$YX_LLM_SMOKE_REPO"
```

验证行内评论时，请使用一次性测试 MR，并且只使用 `mr diff-start` 打印出的坐标。
