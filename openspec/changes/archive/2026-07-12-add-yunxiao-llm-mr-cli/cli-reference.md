# CLI Command Reference

本文档只定义 `yx-llm` 第一版 CLI 命令清单和输出结构。API 请求接口单独见 `api-reference.md`。

## 1. 全局约定

### 1.1 Executable

第一版只提供一个命令名：

```text
yx-llm
```

不提供 `yunxiao-llm` 并行别名。

### 1.2 实现语言

第一版使用 Python 3.12+ 实现，CLI package 建议使用：

```text
package: yx_llm
entrypoint: yx-llm = yx_llm.cli:main
```

### 1.3 Selector 规则

命令里的 `<localId-or-url>` 支持：

- MR local ID，例如 `123`
- Codeup MR web URL

命令语法中的 `[--repo <repo>]` 表示：

- 当 subject 是 local ID 时，`--repo` 必填
- 当 subject 是可解析的 MR web URL 时，`--repo` 可省略

`--repo` 支持：

- Codeup MR 或仓库 web URL
- `project/repo` path

### 1.4 输出风格

默认输出是 Markdown-like text，面向 LLM 阅读和人工复制。第一版不以 JSON 输出为主目标，但内部渲染模型使用 Pydantic v2 `BaseModel` 定义，便于校验、序列化和测试。

错误输出统一包含：

```python
from typing import Literal

from pydantic import BaseModel, Field


class CommandTarget(BaseModel):
    repo: str | None = None
    local_id: int | None = None
    comment_biz_id: str | None = None


class CommandError(BaseModel):
    error: str
    category: Literal[
        "configuration",
        "selector",
        "authentication",
        "permission",
        "network",
        "api",
        "validation",
    ]
    command: str
    target: CommandTarget | None = None
    next_commands: list[str] = Field(default_factory=list)
```

## 2. 共享输出模型

```python
from typing import Literal

from pydantic import BaseModel, Field


class UserSummary(BaseModel):
    user_id: str | None = None
    username: str | None = None
    name: str | None = None
    email: str | None = None
    avatar: str | None = None
    state: str | None = None


class ReviewerSummary(UserSummary):
    has_reviewed: bool | None = None
    has_commented: bool | None = None
    review_opinion_status: str | None = None
    review_time: str | None = None


class NormalizedRepo(BaseModel):
    repository_id: str
    display: str
    source: Literal["web_url", "path"]


class NormalizedMrRef(BaseModel):
    local_id: int
    repo: NormalizedRepo
    organization_id: str
    endpoint: str


class MrOverview(BaseModel):
    ref: NormalizedMrRef
    title: str
    web_url: str | None = None
    author: UserSummary | None = None
    status: str
    source_branch: str | None = None
    target_branch: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    description: str = ""
    total_comments: int | None = None
    unresolved_comments: int | None = None
    changed_files: int | None = None
    total_add_lines: int | None = None
    total_del_lines: int | None = None
    conflict_check_status: str | None = None
    ahead: int | None = None
    behind: int | None = None
    reviewers: list[ReviewerSummary] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    index: int
    source: Literal["comment", "patchset", "commit_status"]
    timestamp: str | None = None
    actor: UserSummary | None = None
    summary: str
    source_id: str
    body_preview: str | None = None
    hidden_reason: Literal["large_body", "large_diff", "filtered"] | None = None
    expand_command: str | None = None


class ChangedFile(BaseModel):
    old_path: str | None = None
    new_path: str
    new_file: bool = False
    renamed_file: bool = False
    deleted_file: bool = False
    binary_file: bool | None = None
    add_lines: int = 0
    del_lines: int = 0


class MrComment(BaseModel):
    comment_biz_id: str
    root_comment_biz_id: str | None = None
    parent_comment_biz_id: str | None = None
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"]
    state: Literal["OPENED", "DRAFT"] | None = None
    resolved: bool | None = None
    content: str
    author: UserSummary | None = None
    comment_time: str | None = None
    last_edit_time: str | None = None
    file_path: str | None = None
    line_number: int | None = None
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
    patchset_biz_id: str | None = None
    outdated: bool | None = None
    children: list["MrComment"] = Field(default_factory=list)


class FlowRunDetail(BaseModel):
    pipeline_id: str
    pipeline_run_id: str
    status: str | None = None
    trigger_mode: int | None = None
    start_time: int | None = None
    end_time: int | None = None
    web_url: str | None = None


class CheckItem(BaseModel):
    source: Literal["commit_status"] = "commit_status"
    sha: str
    context: str
    state: str
    description: str | None = None
    target_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    flow: FlowRunDetail | None = None
```

## 3. 命令清单与输出

### 3.1 `yx-llm doctor`

用途：检查本地配置和可选远端 API 可达性。

```text
yx-llm doctor [--repo <repo>] [--mr <localId>]
```

输出：

```python
class DoctorProbe(BaseModel):
    name: str | None = None
    ok: bool | None = None
    command_or_api: str | None = None
    detail: str | None = None


class DoctorOutput(BaseModel):
    entrypoint: Literal["yx-llm"]
    endpoint: str
    organization_id: str
    token_source: Literal["YUNXIAO_TOKEN"]
    token_redacted: bool
    probes: list[DoctorProbe] = Field(default_factory=list)
    status: Literal["ok", "unhealthy"]
```

文本输出 sections：

- `## Entrypoint`
- `## Configuration`
- `## Probes`
- `## Summary`

### 3.2 `yx-llm mr view`

用途：渲染 MR 总览、comments/patchsets timeline、changed files 摘要、checks 摘要和后续命令。

```text
yx-llm mr view <localId-or-url> [--repo <repo>]
  [--show meta,description,timeline,files,checks,actions,all]
  [--page-size <n>]
  [--flow-pipeline-id <id>]
  [--flow-run-id <id>]
```

输出：

```python
class MrViewFrontmatter(BaseModel):
    mr: int | None = None
    repo: str | None = None
    title: str | None = None
    url: str | None = None
    state: str | None = None
    fetched_at: str | None = None
    timeline_kind: Literal["comments_patchsets_synthetic"] = "comments_patchsets_synthetic"
    head_commit: str | None = None


class MrViewTimeline(BaseModel):
    shown: list[TimelineEvent] = Field(default_factory=list)
    hidden_count: int
    expand_commands: list[str] = Field(default_factory=list)


class MrViewFiles(BaseModel):
    total: int | None = None
    total_add_lines: int | None = None
    total_del_lines: int | None = None
    shown: list[ChangedFile] = Field(default_factory=list)
    expand_commands: list[str] = Field(default_factory=list)


class MrViewChecks(BaseModel):
    head_commit: str | None = None
    items: list[CheckItem] = Field(default_factory=list)
    flow_enrichment: Literal["none", "target_url", "explicit_ids"] = "none"


class MrViewOutput(BaseModel):
    frontmatter: MrViewFrontmatter
    overview: MrOverview
    timeline: MrViewTimeline
    files: MrViewFiles
    checks: MrViewChecks
    actions: list[str] = Field(default_factory=list)
```

文本输出 sections：

- YAML-like frontmatter
- `## Description`
- `## Current Status`
- `## Timeline`
- `## Changed Files`
- `## Checks`
- `## Actions`

### 3.3 `yx-llm mr comments`

用途：列出或展开 MR 评论。

```text
yx-llm mr comments <localId-or-url> [--repo <repo>]
  [--comment <commentBizId>]
  [--type GLOBAL_COMMENT|INLINE_COMMENT|all]
  [--resolved true|false]
  [--state OPENED|DRAFT]
  [--path <filePath>]
```

输出：

```python
class MrCommentsOutput(BaseModel):
    ref: NormalizedMrRef
    comments: list[MrComment] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
```

文本输出 sections：

- YAML-like frontmatter
- `## Comments`
- `## Actions`

### 3.4 `yx-llm mr files`

用途：查看 MR 变更文件树和统计信息。

```text
yx-llm mr files <localId-or-url> [--repo <repo>]
  [--page <n>]
  [--page-size <n>]
  [--from-patchset <patchSetBizId>]
  [--to-patchset <patchSetBizId>]
```

输出：

```python
class MrFilesOutput(BaseModel):
    ref: NormalizedMrRef | None = None
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
    total_files: int | None = None
    total_add_lines: int | None = None
    total_del_lines: int | None = None
    files: list[ChangedFile] = Field(default_factory=list)
    previous_command: str | None = None
    next_command: str | None = None
```

文本输出 sections：

- YAML-like frontmatter
- `## Changed Files`
- `## Pagination`

### 3.5 `yx-llm mr diff-start`

用途：输出适合评审的 diff hunk 预览，并生成行内评论命令模板。

```text
yx-llm mr diff-start <localId-or-url> [--repo <repo>]
  [--path <path>]
  [--hunks <range>]
  [--context-lines <n>]
  [--from-patchset <patchSetBizId>]
  [--to-patchset <patchSetBizId>]
```

输出：

```python
class DiffCommentable(BaseModel):
    from_patchset_biz_id: str
    to_patchset_biz_id: str
    patchset_biz_id: str
    file_path: str
    line_number: int


class DiffFile(ChangedFile):
    diff: str | None = None
    old_id: str | None = None
    new_id: str | None = None
    commentable: DiffCommentable | None = None


class DiffStartCommands(BaseModel):
    focus_file: list[str] = Field(default_factory=list)
    comment_inline: list[str] = Field(default_factory=list)


class MrDiffStartOutput(BaseModel):
    ref: NormalizedMrRef
    from_patchset_biz_id: str
    to_patchset_biz_id: str
    files: list[DiffFile] = Field(default_factory=list)
    commands: DiffStartCommands
```

文本输出 sections：

- YAML-like frontmatter
- `## Changed Files`
- `## Diff Hunks`
- `## Commentable Lines`
- `## Actions`

### 3.6 `yx-llm mr checks`

用途：查看 MR head commit 的 Codeup commit status/checks，并可选展示 Flow run 详情。

```text
yx-llm mr checks <localId-or-url> [--repo <repo>]
  [--flow-pipeline-id <id>]
  [--flow-run-id <id>]
```

输出：

```python
class MrChecksOutput(BaseModel):
    ref: NormalizedMrRef | None = None
    head_commit: str | None = None
    items: list[CheckItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
```

文本输出 sections：

- YAML-like frontmatter
- `## Checks`
- `## Notes`

### 3.7 `yx-llm mr comment`

用途：创建普通评论或回复。

```text
yx-llm mr comment <localId-or-url> [--repo <repo>]
  (--body <text> | --body-file <path-or->)
  [--reply-to <commentBizId>]
  [--draft]
  [--resolved true|false]
```

输出：

```python
class MrCommentOutput(BaseModel):
    ref: NormalizedMrRef
    action: Literal["create_global_comment"]
    comment: MrComment
```

文本输出 sections：

- `comment: <commentBizId>`
- `action: create_global_comment`
- optional URL or next command

### 3.8 `yx-llm mr review-comment`

用途：创建单行行内评论。第一版要求参数来自 `mr diff-start` 输出，不做未验证坐标猜测。云效创建评论 API 只暴露 `line_number`，未看到 start/end line 或 range 参数，因此多行代码评论不作为第一版能力；需要对多行代码反馈时，锚定到其中一行并在正文中说明范围，或创建多条单行评论。

```text
yx-llm mr review-comment <localId-or-url> [--repo <repo>]
  --path <filePath>
  --line <lineNumber>
  --patchset <patchSetBizId>
  --from-patchset <fromPatchSetBizId>
  --to-patchset <toPatchSetBizId>
  (--body <text> | --body-file <path-or->)
  [--draft]
  [--resolved true|false]
```

输出：

```python
class MrReviewCommentOutput(BaseModel):
    ref: NormalizedMrRef
    action: Literal["create_inline_comment"]
    comment: MrComment
```

文本输出 sections：

- `comment: <commentBizId>`
- `action: create_inline_comment`
- optional URL or next command

### 3.9 `yx-llm mr review`

用途：提交 PASS/NOT_PASS 评审意见。

```text
yx-llm mr review <localId-or-url> [--repo <repo>]
  --opinion PASS|NOT_PASS
  [--body <text> | --body-file <path-or->]
  [--submit-draft-comment <commentBizId>]...
```

输出：

```python
class MrReviewOutput(BaseModel):
    ref: NormalizedMrRef
    action: Literal["submit_review"]
    review_opinion: Literal["PASS", "NOT_PASS"]
    result: bool
```

文本输出 sections：

- `action: submit_review`
- `review_opinion: PASS|NOT_PASS`
- `result: true|false`

## 4. CLI 文本输出示例

本节给出默认 Markdown-like 输出的具体形状。示例中的 ID、URL、分支和用户均为占位数据。

### 4.1 `yx-llm doctor`

命令：

```text
yx-llm doctor --repo platform/order-service --mr 128
```

输出示例：

```text
## Entrypoint
- command: yx-llm
- package: yx_llm
- python: 3.12.8

## Configuration
- endpoint: https://devops.example.com
- organization_id: 64f0c2a9
- token_source: YUNXIAO_TOKEN
- token: <redacted>
- default_repo: (not set)

## Probes
- config: ok
- auth header: ok
- repository selector (`platform/order-service`): ok
- merge request (`128`): ok

## Summary
status: ok
```

失败输出示例：

```text
error: missing required Yunxiao configuration.
Category: configuration
Command: yx-llm doctor
Missing: YUNXIAO_TOKEN

Try next:
- export YUNXIAO_TOKEN='<your_token>'
- yx-llm doctor
```

### 4.2 `yx-llm mr view`

命令：

```text
yx-llm mr view 128 --repo platform/order-service
```

输出示例：

```text
---
mr: 128
repo: platform/order-service
title: "fix: prevent duplicate order submission"
url: https://codeup.example.com/platform/order-service/merge_request/128
state: UNDER_REVIEW
source_branch: fix/order-dedup
target_branch: main
author: alice
updated_at: 2026-05-31T09:20:14+08:00
fetched_at: 2026-05-31T10:15:42+08:00
timeline_kind: comments_patchsets_synthetic
head_commit: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
---

## Description
修复重复提交订单时幂等 key 没有覆盖重试路径的问题。

## Current Status
- state: UNDER_REVIEW
- author: alice
- source: fix/order-dedup
- target: main
- changed_files: 6
- additions: 148
- deletions: 37
- conflict_check_status: PASS
- reviewers:
  - bob: PASS at 2026-05-31T09:12:03+08:00
  - carol: pending

## Timeline
1. [patchset] 2026-05-31T08:45:10+08:00 patchset #1 `8d91c7b` created from source branch
2. [comment] 2026-05-31T09:02:44+08:00 @bob: 幂等 key 的过期时间需要和支付回调窗口一致。
   comment: CRMC_9f4a21
   expand: `yx-llm mr comments 128 --repo platform/order-service --comment CRMC_9f4a21`
3. [commit_status] 2026-05-31T09:08:12+08:00 unit-test: SUCCESS
   details: https://flow.example.com/pipelines/42/runs/10086

Timeline is synthetic and includes only comments, patchsets, and commit statuses.
MR state history is not reconstructed from current status.

## Changed Files
1. src/orders/service.py (+61 -12)
2. src/orders/idempotency.py (+42 -0)
3. tests/test_order_submit.py (+45 -9)
3 more files hidden.

Expand:
- `yx-llm mr files 128 --repo platform/order-service --page 1 --page-size 20`
- `yx-llm mr diff-start 128 --repo platform/order-service --path src/orders/service.py`

## Checks
Head commit: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
1. [SUCCESS] unit-test
   description: pytest passed
   details: https://flow.example.com/pipelines/42/runs/10086
2. [RUNNING] integration-test
   description: running on alinux3

## Actions
- Comment: `yx-llm mr comment 128 --repo platform/order-service --body '<comment_body>'`
- Start review: `yx-llm mr diff-start 128 --repo platform/order-service`
- Approve: `yx-llm mr review 128 --repo platform/order-service --opinion PASS --body '<review_summary>'`
- Request changes: `yx-llm mr review 128 --repo platform/order-service --opinion NOT_PASS --body '<review_summary>'`
```

### 4.3 `yx-llm mr comments`

命令：

```text
yx-llm mr comments 128 --repo platform/order-service --comment CRMC_9f4a21
```

输出示例：

```text
---
mr: 128
repo: platform/order-service
comment: CRMC_9f4a21
fetched_at: 2026-05-31T10:18:02+08:00
---

## Comments
### CRMC_9f4a21
- type: GLOBAL_COMMENT
- state: OPENED
- resolved: false
- author: bob
- created_at: 2026-05-31T09:02:44+08:00

幂等 key 的过期时间需要和支付回调窗口一致。

Replies:
1. CRMC_a8317c by alice at 2026-05-31T09:18:10+08:00
   已改成跟支付回调窗口共用配置。

## Actions
- Reply: `yx-llm mr comment 128 --repo platform/order-service --reply-to CRMC_9f4a21 --body '<reply_body>'`
```

### 4.4 `yx-llm mr files`

命令：

```text
yx-llm mr files 128 --repo platform/order-service --page 1 --page-size 5
```

输出示例：

```text
---
mr: 128
repo: platform/order-service
from_patchset: PS_TARGET_7a10
to_patchset: PS_SOURCE_8d91
page: 1
page_size: 5
total_files: 6
---

## Changed Files
1. src/orders/service.py
   status: modified
   lines: +61 -12

2. src/orders/idempotency.py
   status: added
   lines: +42 -0

3. tests/test_order_submit.py
   status: modified
   lines: +45 -9

4. docs/order-idempotency.md
   status: added
   lines: +18 -0

5. pyproject.toml
   status: modified
   lines: +2 -1

## Pagination
- next: `yx-llm mr files 128 --repo platform/order-service --page 2 --page-size 5`
```

### 4.5 `yx-llm mr diff-start`

命令：

```text
yx-llm mr diff-start 128 --repo platform/order-service --path src/orders/service.py --context-lines 2
```

输出示例：

````text
---
mr: 128
repo: platform/order-service
path: src/orders/service.py
from_patchset: PS_TARGET_7a10
to_patchset: PS_SOURCE_8d91
head_commit: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
---

## Changed Files
1. src/orders/service.py (+61 -12)

## Diff Hunks
### src/orders/service.py hunk 1
RIGHT commentable lines: 88-112
LEFT commentable lines: 84-91

```diff
@@ -84,8 +84,16 @@ def submit_order(request: SubmitOrderRequest) -> Order:
     user = current_user()
-    order = create_order(request)
-    charge(order)
+    key = idempotency_key(user.id, request.client_token)
+    existing = find_order_by_idempotency_key(key)
+    if existing is not None:
+        return existing
+
+    order = create_order(request, idempotency_key=key)
+    charge(order)
     return order
```

## Commentable Lines
- RIGHT 88: `key = idempotency_key(user.id, request.client_token)`
- RIGHT 90: `if existing is not None:`
- RIGHT 94: `charge(order)`

## Actions
- Comment line 90:
  `yx-llm mr review-comment 128 --repo platform/order-service --path src/orders/service.py --line 90 --patchset PS_SOURCE_8d91 --from-patchset PS_TARGET_7a10 --to-patchset PS_SOURCE_8d91 --body '<comment_body>'`
- Focus hunk 1:
  `yx-llm mr diff-start 128 --repo platform/order-service --path src/orders/service.py --hunks 1 --context-lines 2`
````

### 4.6 `yx-llm mr checks`

命令：

```text
yx-llm mr checks 128 --repo platform/order-service
```

输出示例：

```text
---
mr: 128
repo: platform/order-service
head_commit: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
fetched_at: 2026-05-31T10:20:31+08:00
---

## Checks
1. [SUCCESS] unit-test
   sha: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
   description: pytest passed
   updated_at: 2026-05-31T09:08:12+08:00
   details: https://flow.example.com/pipelines/42/runs/10086

2. [RUNNING] integration-test
   sha: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
   description: running on alinux3
   updated_at: 2026-05-31T09:11:30+08:00

## Notes
- checks source: Codeup commit status
- Flow details are best-effort and only loaded from targetUrl or explicit pipeline ids.
```

无 commit status 输出示例：

```text
---
mr: 128
repo: platform/order-service
head_commit: 8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2
---

## Checks
(no commit status found for head commit)

## Notes
- This does not mean the pipeline did not run. It only means Codeup has no status records for this commit.
```

### 4.7 `yx-llm mr comment`

命令：

```text
yx-llm mr comment 128 --repo platform/order-service --body '已补充幂等 key 的过期时间说明。'
```

输出示例：

```text
action: create_global_comment
mr: 128
repo: platform/order-service
comment: CRMC_b7e91a
state: OPENED
resolved: false

Next:
- view comment: `yx-llm mr comments 128 --repo platform/order-service --comment CRMC_b7e91a`
```

### 4.8 `yx-llm mr review-comment`

命令：

```text
yx-llm mr review-comment 128 --repo platform/order-service \
  --path src/orders/service.py \
  --line 90 \
  --patchset PS_SOURCE_8d91 \
  --from-patchset PS_TARGET_7a10 \
  --to-patchset PS_SOURCE_8d91 \
  --body '这里返回 existing 前需要确认状态不是 CANCELLED。'
```

输出示例：

```text
action: create_inline_comment
mr: 128
repo: platform/order-service
comment: CRMC_c4ad22
path: src/orders/service.py
line: 90
patchset: PS_SOURCE_8d91
resolved: false

Next:
- view comment: `yx-llm mr comments 128 --repo platform/order-service --comment CRMC_c4ad22`
- reply: `yx-llm mr comment 128 --repo platform/order-service --reply-to CRMC_c4ad22 --body '<reply_body>'`
```

### 4.9 `yx-llm mr review`

命令：

```text
yx-llm mr review 128 --repo platform/order-service --opinion NOT_PASS --body '需要先处理 CANCELLED 订单复用的问题。'
```

输出示例：

```text
action: submit_review
mr: 128
repo: platform/order-service
review_opinion: NOT_PASS
result: true

Next:
- refresh: `yx-llm mr view 128 --repo platform/order-service --show meta,timeline,checks`
```
