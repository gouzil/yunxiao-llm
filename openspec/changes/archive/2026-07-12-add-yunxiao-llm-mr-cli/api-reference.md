# API Request Reference

本文档只定义 `yx-llm` 第一版请求的云效 OpenAPI 接口清单、请求用途和命令到 API 的调用链。CLI 命令和输出结构单独见 `cli-reference.md`。

## 1. 全局请求约定

所有请求使用 Python HTTP client 实现。第一版不要求异步 client；同步请求足够，并通过 fixture 覆盖解析逻辑。

本文档里的 Python 类型片段默认使用：

```python
from typing import Literal

from pydantic import BaseModel, Field
```

请求模型优先用 Pydantic v2 `BaseModel` 表达。模型字段使用 Python 侧的 `snake_case` 命名；真正发 HTTP 请求时，request adapter 负责用 `model_dump(exclude_none=True, by_alias=True)` 或等价映射转换成云效 API 需要的 query/body 字段。除 HTTP 边界和未知扩展字段外，不把请求输入长期保留为裸 dict。

鉴权 header：

```text
x-yunxiao-token: <YUNXIAO_TOKEN>
```

Codeup base path：

```text
Center: https://{domain}/oapi/v1/codeup/organizations/{organizationId}/repositories/{repositoryId}
Region: https://{domain}/oapi/v1/codeup/repositories/{repositoryId}
```

Flow base path：

```text
Center: https://{domain}/oapi/v1/flow/organizations/{organizationId}
Region: https://{domain}/oapi/v1/flow
```

`repositoryId` 可为代码库 ID，或 URL-encoded 编码后的全路径。

## 2. Codeup API 接口清单

### 2.1 `GetChangeRequest`

```text
GET {repoBase}/changeRequests/{localId}
```

用途：

- 查询 MR 当前快照。
- 不用于重建 MR 状态历史。

请求输入：

```python
class GetChangeRequestRequest(BaseModel):
    repository_id: str
    local_id: int
```

输出映射：

- `MrOverview`
- current status snapshot
- reviewer snapshot

使用命令：

- `yx-llm doctor --repo <repo> --mr <localId>`
- `yx-llm mr view`

### 2.2 `ListChangeRequestPatchSets`

```text
GET {repoBase}/changeRequests/{localId}/diffs/patches
```

用途：

- 查询 MR patchset 列表。
- 定位最新 `relatedMergeItemType = MERGE_SOURCE` 的 `commitId`，作为 MR head commit。
- 定位 `patchSetBizId`，供 diff 和评论命令使用。

请求输入：

```python
class ListChangeRequestPatchSetsRequest(BaseModel):
    repository_id: str
    local_id: int
```

输出映射：

- `PatchSet`
- head commit selector

使用命令：

- `yx-llm mr view`
- `yx-llm mr files`
- `yx-llm mr diff-start`
- `yx-llm mr checks`
- `yx-llm mr comment`

### 2.3 `ListMergeRequestComments`

```text
POST {repoBase}/changeRequests/{localId}/comments/list
```

用途：

- 查询 MR 普通评论和行内评论。
- 按 comment id、类型、文件、patchset、resolved、state 做过滤。

请求输入：

```python
class ListMergeRequestCommentsRequest(BaseModel):
    repository_id: str
    local_id: int
    comment_biz_id_list: list[str] = Field(default_factory=list)
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] | None = None
    file_path: str | None = None
    patchset_biz_id_list: list[str] = Field(default_factory=list)
    resolved: bool | None = None
    state: Literal["OPENED", "DRAFT"] | None = None
```

输出映射：

- `MrComment`
- timeline comment events

使用命令：

- `yx-llm mr view`
- `yx-llm mr comments`

### 2.4 `GetChangeRequestTree`

```text
GET {repoBase}/changeRequests/{localId}/diffs/changeTree
```

用途：

- 查询 MR 变更文件树和行数统计。

请求输入：

```python
class GetChangeRequestTreeRequest(BaseModel):
    repository_id: str
    local_id: int
    from_patchset_id: str
    to_patchset_id: str
```

输出映射：

- `ChangedFile`
- changed files summary

使用命令：

- `yx-llm mr view`
- `yx-llm mr files`
- `yx-llm mr diff-start`

### 2.5 `GetCompare`

```text
GET {repoBase}/compares
```

用途：

- 查询两个版本之间的 diff 内容和 commits。
- 为 `diff-start` 提供 hunk 和 commentable line 解析材料。

请求输入：

```python
class GetCompareRequest(BaseModel):
    repository_id: str
    from_ref: str
    to_ref: str
    source_type: str | None = None
    target_type: str | None = None
    straight: bool | None = None
```

输出映射：

- `DiffFile`
- diff hunk preview
- commentable line candidates

使用命令：

- `yx-llm mr diff-start`

### 2.6 `ListCommitStatuses`

```text
GET {repoBase}/commits/{sha}/statuses
```

用途：

- 查询 MR head commit 上的 Codeup commit status/checks。
- 第一版 checks 的稳定来源。

请求输入：

```python
class ListCommitStatusesRequest(BaseModel):
    repository_id: str
    sha: str
    page: int | None = None
    per_page: int | None = None
```

输出映射：

- `CheckItem`
- optional Flow target URL candidate

使用命令：

- `yx-llm mr view`
- `yx-llm mr checks`

### 2.7 `CreateChangeRequestComment`

```text
POST {repoBase}/changeRequests/{localId}/comments
```

用途：

- 创建普通评论。
- 创建单行行内评论。
- 回复已有评论。

限制：

- 行内评论使用 `file_path` + `line_number` + patchset identifiers 定位。
- 官方参数没有 `start_line`、`end_line` 或 range 字段，因此不支持一个 API 请求锚定文件中的多行代码。
- 如果需要反馈多行代码，CLI 应锚定到一行并在正文中描述范围，或创建多条单行行内评论。

请求输入：

```python
class CreateChangeRequestCommentRequest(BaseModel):
    repository_id: str
    local_id: int
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"]
    content: str
    draft: bool | None = None
    resolved: bool | None = None
    parent_comment_biz_id: str | None = None
    root_comment_biz_id: str | None = None
    file_path: str | None = None
    line_number: int | None = None
    patchset_biz_id: str | None = None
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
```

输出映射：

- `MrComment`

使用命令：

- `yx-llm mr comment`
- `yx-llm mr review-comment`

### 2.8 `ReviewChangeRequest`

```text
POST {repoBase}/changeRequests/{localId}/review
```

用途：

- 提交 PASS/NOT_PASS 评审意见。

请求输入：

```python
class ReviewChangeRequestRequest(BaseModel):
    repository_id: str
    local_id: int
    review_opinion: Literal["PASS", "NOT_PASS"]
    review_comment: str | None = None
    submit_draft_comment_ids: list[str] = Field(default_factory=list)
```

输出映射：

- `MrReviewOutput`

使用命令：

- `yx-llm mr review`

## 3. Flow API 接口清单

Flow API 只做可选补充，不用于自动关联 MR head commit。

### 3.1 `GetPipelineRun`

```text
GET {flowBase}/pipelines/{pipelineId}/runs/{pipelineRunId}
```

用途：

- 展示 Flow run 详情。

约束：

- 仅当 commit status `targetUrl` 可解析出 Flow run，或用户显式提供 `pipelineId`/`pipelineRunId` 时调用。
- 不从 Flow run 的 branch、source、time window 反推 MR 关联。

请求输入：

```python
class GetPipelineRunRequest(BaseModel):
    pipeline_id: str
    pipeline_run_id: str
```

输出映射：

- `FlowRunDetail`

使用命令：

- `yx-llm mr view`
- `yx-llm mr checks`

### 3.2 `ListPipelineRuns`

```text
GET {flowBase}/pipelines/{pipelineId}/runs
```

用途：

- 当用户显式提供 `pipelineId` 时浏览 runs。

约束：

- 不用于自动关联 MR head commit。
- 第一版不是 `mr view` 的默认请求。

请求输入：

```python
class ListPipelineRunsRequest(BaseModel):
    pipeline_id: str
    page: int | None = None
    per_page: int | None = None
```

输出映射：

- `FlowRunDetail`

使用命令：

- reserved for future `yx-llm pipeline runs`

## 4. 命令到 API 调用链

```text
doctor --repo --mr
  -> GetChangeRequest

mr view
  -> GetChangeRequest
  -> ListChangeRequestPatchSets
  -> ListMergeRequestComments
  -> GetChangeRequestTree
  -> ListCommitStatuses(latest MERGE_SOURCE commitId)
  -> optional GetPipelineRun

mr comments
  -> ListMergeRequestComments

mr files
  -> ListChangeRequestPatchSets
  -> GetChangeRequestTree

mr diff-start
  -> ListChangeRequestPatchSets
  -> GetChangeRequestTree
  -> GetCompare

mr checks
  -> ListChangeRequestPatchSets
  -> ListCommitStatuses(latest MERGE_SOURCE commitId)
  -> optional GetPipelineRun

mr comment
  -> ListChangeRequestPatchSets
  -> CreateChangeRequestComment(GLOBAL_COMMENT)

mr review-comment
  -> CreateChangeRequestComment(INLINE_COMMENT)

mr review
  -> ReviewChangeRequest
```

## 5. 不做的自动推断

- 不从 Flow run 的 branch/source/time window 猜测 MR 关联。
- 不从 MR 当前状态伪造 open/close/reopen/merge 历史事件。
- 不在缺少 patchset coordinate 时创建行内评论。
- 不把 token 写入本地配置文件。

## 6. 官方文档来源

- GetChangeRequest: https://help.aliyun.com/zh/yunxiao/developer-reference/getchangerequest-query-merge-request
- ListChangeRequestPatchSets: https://help.aliyun.com/zh/yunxiao/developer-reference/listchangerequestpatchsets-query-the-list-of-merge-request-versions
- ListMergeRequestComments: https://help.aliyun.com/zh/yunxiao/developer-reference/listmergerequestcomments
- GetChangeRequestTree: https://help.aliyun.com/zh/yunxiao/developer-reference/getchangerequesttree-queries-the-change-file-tree-for-merge-requests
- GetCompare: https://help.aliyun.com/zh/yunxiao/developer-reference/getcompare
- ListCommitStatuses: https://help.aliyun.com/zh/yunxiao/developer-reference/listcommitstatuses-query-the-submission-status-list
- CreateChangeRequestComment: https://help.aliyun.com/zh/yunxiao/developer-reference/createchangerequestcomment
- ReviewChangeRequest: https://help.aliyun.com/zh/yunxiao/developer-reference/reviewchangerequest-review-merge-request
- GetPipelineRun: https://help.aliyun.com/zh/yunxiao/developer-reference/getpipelinerun
- ListPipelineRuns: https://help.aliyun.com/zh/yunxiao/developer-reference/listpipelineruns
