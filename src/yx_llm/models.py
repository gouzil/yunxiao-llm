from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class YxBaseModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class CommandTarget(YxBaseModel):
    repo: str | None = None
    local_id: int | None = None
    comment_biz_id: str | None = None


class CommandError(YxBaseModel):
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


class UserSummary(YxBaseModel):
    user_id: str | None = None
    username: str | None = None
    name: str | None = None
    email: str | None = None
    avatar: str | None = None
    state: str | None = None

    @property
    def display_name(self) -> str:
        return self.name or self.username or self.email or self.user_id or "unknown"


class ReviewerSummary(UserSummary):
    has_reviewed: bool | None = None
    has_commented: bool | None = None
    review_opinion_status: str | None = None
    review_time: str | None = None


class NormalizedRepo(YxBaseModel):
    repository_id: str
    display: str
    source: Literal["web_url", "path"]


class NormalizedMrRef(YxBaseModel):
    local_id: int
    repo: NormalizedRepo
    organization_id: str


class MrOverview(YxBaseModel):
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
    # Additional live-view metadata is excluded from the version 1 snapshot.
    mr_biz_id: str | None = Field(default=None, exclude=True)
    all_requirements_pass: bool | None = Field(default=None, exclude=True)
    server_mergeable: bool | None = Field(default=None, exclude=True)
    has_conflicts: bool | None = Field(default=None, exclude=True)
    labels: list[str] = Field(default_factory=list, exclude=True)


class TimelineEvent(YxBaseModel):
    index: int
    source: Literal["comment", "patchset", "commit_status"]
    timestamp: str | None = None
    actor: UserSummary | None = None
    summary: str
    source_id: str
    event_id: str | None = None
    activity_times: list[str] = Field(default_factory=list, exclude=True)
    activity_at: str | None = None
    body_preview: str | None = None
    hidden_reason: Literal["large_body", "large_diff", "filtered"] | None = None
    expand_command: str | None = None


class ChangedFile(YxBaseModel):
    old_path: str | None = None
    new_path: str
    new_file: bool = False
    renamed_file: bool = False
    deleted_file: bool = False
    binary_file: bool | None = None
    add_lines: int = 0
    del_lines: int = 0


class CommentLocation(YxBaseModel):
    can_located: bool | None = None
    located_file_path: str | None = None
    located_line_number: int | None = None
    located_patch_set_biz_id: str | None = None


class MrComment(YxBaseModel):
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
    children: list[MrComment] = Field(default_factory=list)
    is_deleted: bool | None = Field(default=None, exclude=True)
    last_resolved_status_change_time: str | None = Field(default=None, exclude=True)
    location: CommentLocation | None = Field(default=None, exclude=True)


class ThreadPreview(YxBaseModel):
    comment_biz_id: str
    preview: str
    author: UserSummary | None = None
    comment_time: str | None = None
    last_edit_time: str | None = None
    state: Literal["OPENED", "DRAFT"] | None = None


class ThreadCounts(YxBaseModel):
    total_roots: int = 0
    unresolved: int = 0
    resolved: int = 0
    unknown: int = 0
    draft: int = 0
    deleted: int = 0


class ThreadIndexItem(YxBaseModel):
    root_comment_biz_id: str
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"]
    state: Literal["OPENED", "DRAFT"] | None = None
    resolved: bool | None = None
    outdated: bool | None = None
    is_deleted: bool | None = None
    file_path: str | None = None
    line_number: int | None = None
    patchset_biz_id: str | None = None
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
    location: CommentLocation | None = None
    reply_count: int
    first: ThreadPreview
    latest: ThreadPreview


class PatchSet(YxBaseModel):
    patchset_biz_id: str
    commit_id: str | None = None
    related_merge_item_type: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    version: int | None = None

    @property
    def short_commit(self) -> str:
        return (self.commit_id or "")[:8]


class MrThreadIndex(YxBaseModel):
    version: Literal[1] = 1
    ref: NormalizedMrRef
    head: PatchSet | None = None
    fetched_at: str
    complete: Literal[True] = True
    include_resolved: bool = False
    counts: ThreadCounts
    threads: list[ThreadIndexItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class FlowRunDetail(YxBaseModel):
    pipeline_id: str
    pipeline_run_id: str
    status: str | None = None
    trigger_mode: int | None = None
    start_time: int | None = None
    end_time: int | None = None
    web_url: str | None = None


class CheckItem(YxBaseModel):
    source: Literal["commit_status"] = "commit_status"
    sha: str
    context: str
    state: str
    description: str | None = None
    target_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    flow: FlowRunDetail | None = None
    status_id: str | None = Field(default=None, exclude=True)
    native_status: dict[str, Any] | None = Field(default=None, exclude=True)


class DiffCommentable(YxBaseModel):
    from_patchset_biz_id: str
    to_patchset_biz_id: str
    patchset_biz_id: str
    file_path: str
    line_numbers: list[int]


class DiffFile(ChangedFile):
    diff: str | None = None
    old_id: str | None = None
    new_id: str | None = None
    commentable: DiffCommentable | None = None


class DiffStartCommands(YxBaseModel):
    focus_file: list[str] = Field(default_factory=list)
    comment_inline: list[str] = Field(default_factory=list)


class DoctorProbe(YxBaseModel):
    name: str | None = None
    ok: bool | None = None
    command_or_api: str | None = None
    detail: str | None = None


class DoctorOutput(YxBaseModel):
    entrypoint: Literal["yx-llm"] = "yx-llm"
    probes: list[DoctorProbe] = Field(default_factory=list)
    status: Literal["ok", "unhealthy"] = "unhealthy"


class MrViewFrontmatter(YxBaseModel):
    mr: int | None = None
    repo: str | None = None
    title: str | None = None
    url: str | None = None
    state: str | None = None
    source_branch: str | None = None
    target_branch: str | None = None
    author: str | None = None
    updated_at: str | None = None
    fetched_at: str | None = None
    timeline_kind: Literal["comments_patchsets_synthetic"] = "comments_patchsets_synthetic"
    head_commit: str | None = None
    head_patchset: str | None = None


class MrViewTimeline(YxBaseModel):
    shown: list[TimelineEvent] = Field(default_factory=list)
    hidden_count: int = 0
    expand_commands: list[str] = Field(default_factory=list)
    total: int | None = None
    page: int | None = None
    page_size: int | None = None
    after: str | None = None
    before: str | None = None
    notes: list[str] = Field(default_factory=list)


class MrViewFiles(YxBaseModel):
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
    total: int | None = None
    total_add_lines: int | None = None
    total_del_lines: int | None = None
    shown: list[ChangedFile] = Field(default_factory=list)
    expand_commands: list[str] = Field(default_factory=list)


class NativeChecks(YxBaseModel):
    patchset_biz_id: str = Field(alias="patchSetBizId")
    latest: bool | None = None
    status: str | None = None
    item_count: int | None = Field(default=None, alias="itemCount")
    display_type: str | None = Field(default=None, alias="displayType")
    check_list: list[dict[str, Any]] | None = Field(default=None, alias="checkList")
    check_runs: dict[str, Any] | None = Field(default=None, alias="checkRuns")
    check_stat_info: dict[str, Any] | None = Field(default=None, alias="checkStatInfo")
    commit_statuses: list[dict[str, Any]] | None = Field(default=None, alias="commitStatuses")


class MergeConditions(YxBaseModel):
    status: Literal["ready", "blocked", "unknown", "closed"]
    reasons: list[str]
    evidence: str


class MrViewChecks(YxBaseModel):
    head_commit: str | None = None
    head_patchset: str | None = None
    items: list[CheckItem] = Field(default_factory=list)
    flow_enrichment: Literal["none", "target_url", "explicit_ids"] = "none"
    native: NativeChecks | None = None
    native_state: Literal[
        "not_requested", "available", "unsupported_host", "unknown_head", "unavailable"
    ] = "not_requested"
    unmatched_native_statuses: list[dict[str, Any]] = Field(default_factory=list)
    native_error: CommandError | None = None
    conditions: MergeConditions | None = None


class MrViewOutput(YxBaseModel):
    frontmatter: MrViewFrontmatter
    overview: MrOverview | None = None
    timeline: MrViewTimeline = Field(default_factory=MrViewTimeline)
    files: MrViewFiles = Field(default_factory=MrViewFiles)
    checks: MrViewChecks = Field(default_factory=MrViewChecks)
    threads: MrThreadIndex | None = None
    sections: set[str] = Field(default_factory=lambda: {"overview"})
    next_commands: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)


class MrSnapshotOutput(YxBaseModel):
    version: Literal[1] = 1
    overview: MrOverview
    patchsets: list[PatchSet] = Field(default_factory=list)
    base_patchset: PatchSet | None = None
    head_patchset: PatchSet | None = None
    comments: list[MrComment] = Field(default_factory=list)
    checks: list[CheckItem] = Field(default_factory=list)


class MrCommentsOutput(YxBaseModel):
    ref: NormalizedMrRef
    comments: list[MrComment] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
    comment_filter: str | None = None
    comment_ids: list[str] = Field(default_factory=list)
    fetched_at: str | None = None


class MrFilesOutput(YxBaseModel):
    ref: NormalizedMrRef
    from_patchset_biz_id: str | None = None
    to_patchset_biz_id: str | None = None
    total_files: int | None = None
    total_add_lines: int | None = None
    total_del_lines: int | None = None
    files: list[ChangedFile] = Field(default_factory=list)
    page: int = 1
    page_size: int = 20
    previous_command: str | None = None
    next_command: str | None = None


class MrDiffStartOutput(YxBaseModel):
    ref: NormalizedMrRef
    from_patchset_biz_id: str
    to_patchset_biz_id: str
    from_commit: str | None = None
    to_commit: str | None = None
    current_head_patchset_biz_id: str | None = None
    head_commit: str | None = None
    files: list[DiffFile] = Field(default_factory=list)
    commands: DiffStartCommands
    path: str | None = None


class MrChecksOutput(MrViewChecks):
    ref: NormalizedMrRef
    notes: list[str] = Field(default_factory=list)
    fetched_at: str | None = None


class MrCommentOutput(YxBaseModel):
    ref: NormalizedMrRef
    action: Literal["create_global_comment"]
    comment: MrComment


class MrReviewCommentOutput(YxBaseModel):
    ref: NormalizedMrRef
    action: Literal["create_inline_comment"]
    comment: MrComment


class MrReviewOutput(YxBaseModel):
    ref: NormalizedMrRef
    action: Literal["submit_review"] = "submit_review"
    review_opinion: Literal["PASS", "NOT_PASS"]
    result: bool


class MrCommentUpdateOutput(YxBaseModel):
    ref: NormalizedMrRef
    comment_biz_id: str
    action: Literal["edit", "resolve", "unresolve"]
    result: Literal[True] = True
    verified: bool
    observed: MrComment | None = None
    note: str | None = None


class GetChangeRequestRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")


class ListChangeRequestPatchSetsRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")


class ListMergeRequestCommentsRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")
    comment_biz_id_list: list[str] = Field(
        default_factory=list,
        serialization_alias="commentBizIdList",
    )
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] | None = Field(
        default=None,
        serialization_alias="commentType",
    )
    file_path: str | None = Field(default=None, serialization_alias="filePath")
    patchset_biz_id_list: list[str] = Field(
        default_factory=list,
        serialization_alias="patchsetBizIdList",
    )
    resolved: bool | None = None
    state: Literal["OPENED", "DRAFT"] | None = None


class GetChangeRequestTreeRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")
    from_patchset_id: str = Field(serialization_alias="fromPatchSetId")
    to_patchset_id: str = Field(serialization_alias="toPatchSetId")


class GetCompareRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    from_ref: str = Field(serialization_alias="from")
    to_ref: str = Field(serialization_alias="to")
    source_type: str | None = Field(default=None, serialization_alias="sourceType")
    target_type: str | None = Field(default=None, serialization_alias="targetType")
    straight: bool | None = None


class ListCommitStatusesRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    sha: str
    page: int | None = None
    per_page: int | None = Field(default=None, serialization_alias="perPage")


class CreateChangeRequestCommentRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")
    comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] = Field(
        serialization_alias="commentType"
    )
    content: str
    images: list[str] = Field(default_factory=list, exclude=True)
    image_branch: str | None = Field(default=None, exclude=True)
    draft: bool | None = None
    resolved: bool | None = None
    parent_comment_biz_id: str | None = Field(
        default=None,
        serialization_alias="parentCommentBizId",
    )
    root_comment_biz_id: str | None = Field(default=None, serialization_alias="rootCommentBizId")
    file_path: str | None = Field(default=None, serialization_alias="filePath")
    line_number: int | None = Field(default=None, serialization_alias="lineNumber")
    patchset_biz_id: str | None = Field(default=None, serialization_alias="patchsetBizId")
    from_patchset_biz_id: str | None = Field(
        default=None,
        serialization_alias="fromPatchsetBizId",
    )
    to_patchset_biz_id: str | None = Field(default=None, serialization_alias="toPatchsetBizId")


class ReviewChangeRequestRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    repository_id: str = Field(serialization_alias="repositoryId")
    local_id: int = Field(serialization_alias="localId")
    review_opinion: Literal["PASS", "NOT_PASS"] = Field(serialization_alias="reviewOpinion")
    review_comment: str | None = Field(default=None, serialization_alias="reviewComment")
    submit_draft_comment_ids: list[str] = Field(
        default_factory=list,
        serialization_alias="submitDraftCommentIds",
    )


class GetPipelineRunRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    pipeline_id: str = Field(serialization_alias="pipelineId")
    pipeline_run_id: str = Field(serialization_alias="pipelineRunId")


class ListPipelineRunsRequest(YxBaseModel):
    organization_id: str = Field(serialization_alias="organizationId")
    pipeline_id: str = Field(serialization_alias="pipelineId")
    page: int | None = None
    per_page: int | None = Field(default=None, serialization_alias="perPage")


def dump_request(model: YxBaseModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    data = model.model_dump(by_alias=True, exclude_none=True, exclude=exclude or set())
    return {key: value for key, value in data.items() if value != []}
