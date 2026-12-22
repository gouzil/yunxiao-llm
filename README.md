# yx-llm

`yx-llm` 是一个面向云效 Codeup 合并请求的 Python CLI。它把合并请求里的元信息、评论、patchset、变更文件、diff、commit status、原生 CI 卡点和可选 Flow 运行详情整理成适合 LLM 阅读的结构化文本，并在输出中给出下一步可执行命令。

它借鉴 `gh-llm` 的交互方式，但不伪装成 GitHub CLI，也不做 GitHub 兼容层。所有云效访问都通过 `yunxiao` CLI 完成，同时保留云效自己的概念：MR local ID、Codeup 仓库 selector、patchset ID、commit status、PASS/NOT_PASS 评审意见。

## 安装

```bash
go install github.com/gouzil/yunxiao-cli/cmd/yunxiao@latest
pip install -e .
```

安装后可用命令：

```bash
yx-llm
```

简览、讨论索引、批量评论读取和增量时间线沿用宿主的 raw API 能力。原生 CI 明细和评论更新要求宿主提供 `yunxiao mr checks`、`yunxiao mr comment-edit` 及解决/重开的 JSON 回执。可使用 `yx-llm doctor` 检查配套能力。

## 作为 Yunxiao CLI 扩展

在仓库根目录安装本地扩展：

```bash
yunxiao extension install . --yes
yunxiao llm --help
```

扩展入口原样复用现有命令契约：`yx-llm <args>` 对应 `yunxiao llm <args>`。例如：

```bash
yunxiao llm doctor --repo org-1/platform/order-service --mr 128
yunxiao llm mr view 128 --repo org-1/platform/order-service
yunxiao llm mr snapshot 128 --repo org-1/platform/order-service --json
```

需要仓库上下文时仍须传入 Codeup URL 或
`<organization>/<repository-id-or-full-path>`，不会从宿主默认配置补全。如果 `llm`
与核心命令或 alias 冲突，可改用 `yunxiao extension exec llm <args>`。本地安装使用链接跟随当前源码，修改后通常无需重新安装。

扩展运行依赖宿主过滤 PAT；在所用 `yunxiao` CLI 通过下方冒烟检查前，不要假设
`YUNXIAO_TOKEN` 已与扩展进程隔离。扩展仍以当前用户权限运行，并未被安全沙箱隔离；
只安装和运行可信源码。

## 安装 Agent Skill

快速安装本仓库的 MR 会话 skill：

```bash
npx skills add gouzil/yunxiao-llm --skill yunxiao-conversation
```

## 本地检查

项目使用 `prek` 运行常见提交前检查和 Ruff：

```bash
uv sync --extra test --extra dev
uv run prek run --all-files
uv run pytest -q
./scripts/smoke-extension.sh
```

扩展冒烟任务还需要本机可执行的 `yunxiao` 和 `uv`。它使用临时
`YUNXIAO_CONFIG_DIR` 安装本仓库和 PAT 探针，验证安装、发现、命令分发及
`YUNXIAO_TOKEN` 隔离，并在成功或失败后清理测试状态，不修改用户默认扩展目录。
如果 PAT 探针失败，说明当前宿主仍会把 `YUNXIAO_TOKEN` 传入扩展；升级
`yunxiao` CLI 后重试。

## 配置

`yx-llm` 复用 `yunxiao` CLI 的登录状态，不读取或保存 token。先完成登录并确认活动上下文：

```bash
yunxiao auth login
yunxiao auth status --json active
```

仓库 selector 必须显式携带 organization：使用 Codeup URL，或
`<organization>/<repository-id-or-full-path>`。`yx-llm` 不读取 CLI 中的默认
organization 或默认仓库。`yx-llm doctor` 会检查 CLI 和活动登录，并可继续探测显式指定的 repo/MR。

## 权限

`yunxiao auth login` 使用的云效身份需要按最小权限配置。凭据由 `yunxiao` CLI 管理，不会传入 `yx-llm` 进程。

只读使用建议勾选：

| CLI 能力 | 云效产品 | 资源 | 权限 |
| --- | --- | --- | --- |
| `doctor --repo --mr`、`mr view`、`mr snapshot`、`mr comments`、`mr files` | 代码管理 | 合并请求 | 只读 |
| `mr diff-start` | 代码管理 | 代码比较 | 只读 |
| `mr view` / `mr snapshot` / `mr checks` 的检查摘要 | 代码管理 | 提交状态 | 只读 |
| `mr checks` 的原生 CI 卡点 | 代码管理 | 合并请求 | 只读 |
| Flow 详情增强，可选 | 流水线 | 流水线运行实例 | 只读 |

如果需要发表评论、行内评论或提交评审意见，额外需要：

| CLI 能力 | 云效产品 | 资源 | 权限 |
| --- | --- | --- | --- |
| `mr comment`、`mr review-comment`、`mr review`、`mr comment-edit`、`mr resolve-comment`、`mr unresolve-comment` | 代码管理 | 合并请求 | 读写 |

如果你的云效界面还是旧版 token 权限，文档中说明 `repo` 和 `group` 代表代码库或代码组下的全部资源。此时只读命令至少需要目标代码库的读权限；写评论和提交评审意见需要目标代码库的写权限。

参考官方文档：

- [个人访问令牌](https://help.aliyun.com/zh/yunxiao/user-guide/personal-access-token)
- [GetChangeRequest - 查询合并请求](https://help.aliyun.com/zh/yunxiao/developer-reference/getchangerequest-query-merge-request)
- [CreateChangeRequestComment - 创建合并请求评论](https://help.aliyun.com/zh/yunxiao/developer-reference/createchangerequestcomment)
- [UpdateChangeRequestComment - 更新合并请求评论](https://help.aliyun.com/zh/yunxiao/developer-reference/updatechangerequestcomment)
- [ListChangeRequestCICheckList - 查询合并请求 CI 自动化检查列表](https://help.aliyun.com/zh/yunxiao/developer-reference/listchangerequestcichicklist-query-merge-request-ci-automated-check-list)
- [ReviewChangeRequest - 评审合并请求](https://help.aliyun.com/zh/yunxiao/developer-reference/reviewchangerequest-review-merge-request)
- [GetCompare - 查询代码比较内容](https://help.aliyun.com/zh/yunxiao/developer-reference/getcompare)
- [ListCommitStatuses - 查询提交状态列表](https://help.aliyun.com/zh/yunxiao/developer-reference/listcommitstatuses-query-the-submission-status-list)
- [GetPipelineRun - 获取流水线运行实例](https://help.aliyun.com/zh/yunxiao/developer-reference/getpipelinerun)

## 命令

检查 CLI、活动登录和可选远端连通性：

```bash
yx-llm doctor --repo org-1/platform/order-service --mr 128
```

默认读取 MR 简览，包括当前源版本、描述摘要、最近活动、检查状态和完整未解决讨论索引。按需指定区块获取更多信息：

```bash
yx-llm mr view 128 --repo org-1/platform/order-service
yx-llm mr view 'https://codeup.example.com/org-1/platform/order-service/change/128'
yx-llm mr view 128 --repo org-1/platform/order-service --show meta,description
yx-llm mr view 128 --repo org-1/platform/order-service --show threads --json
yx-llm mr view 128 --repo org-1/platform/order-service --show threads --include-resolved
yx-llm mr view 128 --repo org-1/platform/order-service --show all
```

一次读取 MR 概览、patchsets、完整评论和检查结果，不查询变更文件树。默认输出纯文本；
机器消费时显式使用 `--json`：

```bash
yx-llm mr snapshot 128 --repo org-1/platform/order-service
yx-llm mr snapshot 128 --repo org-1/platform/order-service --json
```

加载评论、变更文件、检查结果和 diff review 上下文：

```bash
yx-llm mr comments 128 --repo org-1/platform/order-service
yx-llm mr comments 128 --repo org-1/platform/order-service --comment ID1 --comment ID2
yx-llm mr files 128 --repo org-1/platform/order-service --page 1 --page-size 20
yx-llm mr checks 128 --repo org-1/platform/order-service
yx-llm mr diff-start 128 --repo org-1/platform/order-service --path src/orders/service.py
```

增量刷新与分页时间线：

```bash
yx-llm mr view 128 --repo org-1/platform/order-service --show timeline --after 2026-12-21T08:00:00Z
yx-llm mr view 128 --repo org-1/platform/order-service --show timeline --timeline-page 2 --timeline-page-size 20
```

使用前一次读取的 fetched_at 作为 after，边界包含该时刻，适合按稳定事件 ID 去重。
before 为排除的上界。增量时间线会纳入旧评论的编辑、后代回复及解决状态变化。

显式 checks 在支持 `mr checks` 的新宿主上补充对应源 patchset 的 CI 卡点、代码扫描
及必需检查项，旧宿主仍可读取 commit status。通过 `yx-llm doctor` 查看原生能力状态。

发表评论和评审意见：

```bash
yx-llm mr comment 128 --repo org-1/platform/order-service --body-file reply.md
yx-llm mr review 128 --repo org-1/platform/order-service --opinion PASS --body-file review.md
yx-llm mr review 128 --repo org-1/platform/order-service --opinion NOT_PASS --body '需要修改。'
```

配套宿主提供 `mr comment-edit` 时，可编辑已有评论、解决或重新开启根讨论。

```bash
yx-llm mr comment-edit 128 --repo org-1/platform/order-service --comment COMMENT_ID --body-file reply.md
yx-llm mr resolve-comment 128 --repo org-1/platform/order-service --comment ROOT_ID
yx-llm mr unresolve-comment 128 --repo org-1/platform/order-service --comment ROOT_ID
```

操作结果经过结构化回执和评论读回核对，`verified: true` 表示实际字段已匹配，
不确定时按照输出命令读取目标评论。编辑支持 `--body-file -` 读取标准输入。

全局评论和行内评论都支持附图。先确认 `yunxiao mr comment --help` 列出了 `--image`，并在目标仓库准备一个可写、长期保留的分支。上传需要创建文件的权限。

```bash
yx-llm mr comment 128 --repo org-1/platform/order-service \
  --image-branch review-images --image before.png --image after.png
```

可省略正文，也可以搭配 `--body` 或 `--body-file`。图片按参数顺序追加，支持 PNG、JPEG、GIF、WebP 和 SVG，每张最多 10 MiB。宿主暂不支持 `--reply-to` 附图。

**即使使用 `--draft`，每张图也会立即在指定分支的 `.yunxiao/mr-images/` 下产生一次提交，仓库读者可见。** 删除分支可能导致链接失效。部分上传成功后如遇失败，可从错误输出中复制已提交的链接，避免重复上传。

行内评论必须使用 `mr diff-start` 输出的单行坐标和 patchset 标识：

```bash
yx-llm mr review-comment 128 \
  --repo org-1/platform/order-service \
  --path src/orders/service.py \
  --line 90 \
  --patchset PS_SOURCE_8d91 \
  --from-patchset PS_TARGET_7a10 \
  --to-patchset PS_SOURCE_8d91 \
  --body '这里返回 existing 前需要确认状态不是 CANCELLED。'
```

## 阅读效率评测

使用固定数据离线重放 CLI 工作流并检查证据、请求数量及输出成本。

```bash
uv run python -m evals --strict
uv run python -m evals --strict --baseline 253aa63
uv run --with tiktoken==0.12.0 python -m evals --strict --baseline 253aa63 --tokens
```

参考[评测及跨仓库本地联调说明](evals/README.md)。

## 已知限制

- 时间线是合成时间线，只包含评论、patchset 和 commit status。
- MR 状态历史不会从当前 MR 状态快照中伪造出来。
- 默认简览读取最新 `MERGE_SOURCE` patchset commit 的 Codeup commit status。显式 checks 还会查询该 patchset 的原生 CI 数据，当前版本、失效项和未知状态依据返回字段标记。
- Flow 详情是尽力补充，只从 commit status `targetUrl` 或显式 pipeline IDs 加载。
- 云效行内评论 API 暴露的是单个 `line_number`；一个请求不能锚定多行范围。
- `yunxiao` CLI 是必需的运行时依赖；`yx-llm` 不读取或显示其凭据。

## 从旧配置迁移

当前版本不再读取 `YUNXIAO_TOKEN`、`YUNXIAO_ORG_ID`、`YUNXIAO_ENDPOINT`、`YUNXIAO_DEFAULT_REPO`、当前目录的 `.yx-llm.toml`、`~/.config/yx-llm/config.toml`，也不使用 `yunxiao config` 中的默认 organization 或 repo。升级后请安装 `yunxiao` CLI，执行 `yunxiao auth login`，并把旧的裸 repository ID 或默认仓库调用改为 Codeup URL 或 `<organization>/<repository-id-or-full-path>`。

如需回滚，请恢复到仍支持直接 OpenAPI 配置的上一版 `yx-llm`，再恢复旧环境变量或 TOML；当前版本不提供双路径开关。

## 可选真实环境冒烟测试

默认测试使用 fixture，不需要真实云效账号。要用真实测试 MR 手动验证，可以执行：

```bash
yunxiao auth status --json active
yx-llm doctor --repo org-1/platform/order-service --mr 128
yx-llm mr view 128 --repo org-1/platform/order-service
yx-llm mr diff-start 128 --repo org-1/platform/order-service
```

验证行内评论时，请使用一次性测试 MR，并且只使用 `mr diff-start` 打印出的坐标。
