from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, Literal, cast, overload

from .api import unwrap_data
from .models import (
    ChangedFile,
    CheckItem,
    DiffCommentable,
    DiffFile,
    FlowRunDetail,
    MrComment,
    MrOverview,
    NormalizedMrRef,
    PatchSet,
    ReviewerSummary,
    TimelineEvent,
    UserSummary,
)


def pick(raw: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(raw, dict):
        return default
    for key in keys:
        if key in raw and raw[key] is not None:
            return raw[key]
    normalized = {_normalize_key(key): value for key, value in raw.items()}
    for key in keys:
        value = normalized.get(_normalize_key(key))
        if value is not None:
            return value
    return default


def extract_items(raw: Any, *container_keys: str) -> list[Any]:
    data = unwrap_data(raw)
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    keys = container_keys or (
        "items",
        "list",
        "records",
        "comments",
        "patchSets",
        "patchsets",
        "files",
        "statuses",
        "runs",
    )
    for key in keys:
        value = pick(data, key)
        if isinstance(value, list):
            return value
    return []


def normalize_user(raw: Any) -> UserSummary | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        return UserSummary(username=raw, name=raw)
    if not isinstance(raw, dict):
        return None
    return UserSummary(
        user_id=_to_str(pick(raw, "userId", "id", "accountId")),
        username=_to_str(pick(raw, "username", "name", "login")),
        name=_to_str(pick(raw, "displayName", "realName", "nickName", "name")),
        email=_to_str(pick(raw, "email")),
        avatar=_to_str(pick(raw, "avatar", "avatarUrl")),
        state=_to_str(pick(raw, "state")),
    )


def normalize_reviewer(raw: Any) -> ReviewerSummary | None:
    user = normalize_user(raw)
    if user is None:
        return None
    if not isinstance(raw, dict):
        return ReviewerSummary(**user.model_dump())
    return ReviewerSummary(
        **user.model_dump(),
        has_reviewed=_to_bool(pick(raw, "hasReviewed", "reviewed")),
        has_commented=_to_bool(pick(raw, "hasCommented", "commented")),
        review_opinion_status=_to_str(pick(raw, "reviewOpinionStatus", "reviewStatus", "status")),
        review_time=_to_str(pick(raw, "reviewTime", "updatedAt")),
    )


def normalize_overview(raw: Any, ref: NormalizedMrRef) -> MrOverview:
    data = unwrap_data(raw)
    if not isinstance(data, dict):
        data = {}
    reviewers = [
        reviewer
        for reviewer in (
            normalize_reviewer(item) for item in _as_list(pick(data, "reviewers", "reviewerList"))
        )
        if reviewer is not None
    ]
    author = normalize_user(pick(data, "author", "createdBy", "creator", "submitter"))
    return MrOverview(
        ref=ref,
        title=_to_str(pick(data, "title", "name", default=f"MR !{ref.local_id}"))
        or f"MR !{ref.local_id}",
        web_url=_to_str(pick(data, "webUrl", "url", "detailUrl")),
        author=author,
        status=_to_str(pick(data, "status", "state", "mergeStatus", default="UNKNOWN"))
        or "UNKNOWN",
        source_branch=_to_str(pick(data, "sourceBranch", "source_branch", "sourceRef")),
        target_branch=_to_str(pick(data, "targetBranch", "target_branch", "targetRef")),
        created_at=_to_str(pick(data, "createdAt", "createTime", "created_at")),
        updated_at=_to_str(pick(data, "updatedAt", "updateTime", "updated_at")),
        description=_to_str(pick(data, "description", "desc", default="")) or "",
        total_comments=_to_int(pick(data, "totalComments", "commentCount"), none=True),
        unresolved_comments=_to_int(
            pick(data, "unresolvedComments", "unResolvedCommentCount"), none=True
        ),
        changed_files=_to_int(
            pick(data, "changedFiles", "changeFileCount", "fileCount"), none=True
        ),
        total_add_lines=_to_int(pick(data, "totalAddLines", "addLines", "additions"), none=True),
        total_del_lines=_to_int(pick(data, "totalDelLines", "delLines", "deletions"), none=True),
        conflict_check_status=_to_str(pick(data, "conflictCheckStatus", "conflictStatus")),
        ahead=_to_int(pick(data, "ahead"), none=True),
        behind=_to_int(pick(data, "behind"), none=True),
        reviewers=reviewers,
    )


def normalize_patchsets(raw: Any) -> list[PatchSet]:
    patchsets: list[PatchSet] = []
    for item in extract_items(raw, "patchSets", "patchsets", "items", "list"):
        if not isinstance(item, dict):
            continue
        patchset_id = _to_str(
            pick(item, "patchSetBizId", "patchsetBizId", "patchSetId", "bizId", "id")
        )
        if not patchset_id:
            continue
        patchsets.append(
            PatchSet(
                patchset_biz_id=patchset_id,
                commit_id=_to_str(pick(item, "commitId", "commit_id", "sha")),
                related_merge_item_type=_to_str(
                    pick(item, "relatedMergeItemType", "mergeItemType", "type")
                ),
                created_at=_to_str(pick(item, "createdAt", "createTime", "created_at")),
                updated_at=_to_str(pick(item, "updatedAt", "updateTime", "updated_at")),
                version=_to_int(pick(item, "version", "patchSetNo", "patchsetNo"), none=True),
            )
        )
    return sorted(
        patchsets,
        key=lambda item: (
            item.version is not None,
            item.version if item.version is not None else -1,
            item.created_at or item.updated_at or "",
            item.patchset_biz_id,
            item.model_dump_json(exclude_none=True),
        ),
    )


def select_head_patchset(patchsets: list[PatchSet]) -> PatchSet | None:
    for patchset in reversed(patchsets):
        if (patchset.related_merge_item_type or "").upper() in {"MERGE_SOURCE", "SOURCE"}:
            return patchset
    return patchsets[-1] if patchsets else None


def select_base_patchset(patchsets: list[PatchSet], head: PatchSet | None) -> PatchSet | None:
    for patchset in reversed(patchsets):
        if (patchset.related_merge_item_type or "").upper() in {"MERGE_TARGET", "TARGET"}:
            return patchset
    for patchset in patchsets:
        if patchset != head:
            return patchset
    return head


def normalize_comments(raw: Any) -> list[MrComment]:
    return [_normalize_comment(item) for item in extract_items(raw, "comments", "items", "list")]


def normalize_changed_files(raw: Any) -> list[ChangedFile]:
    files: list[ChangedFile] = []
    for item in _walk_file_nodes(unwrap_data(raw)):
        changed = _normalize_changed_file(item)
        if changed is not None:
            files.append(changed)
    return files


def normalize_diff_files(
    raw: Any,
    *,
    changed_files: list[ChangedFile],
    from_patchset_biz_id: str,
    to_patchset_biz_id: str,
    path_filter: str | None = None,
) -> list[DiffFile]:
    raw_items = extract_items(raw, "diffs", "files", "items", "list")
    if not raw_items:
        raw_items = [file.model_dump() for file in changed_files]
    files: list[DiffFile] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        changed = _normalize_changed_file(item)
        if changed is None:
            continue
        if path_filter and changed.new_path != path_filter and changed.old_path != path_filter:
            continue
        diff = _to_str(pick(item, "diff", "patch", "content", "text"))
        line_numbers = right_side_lines(diff)
        commentable = None
        if line_numbers:
            commentable = DiffCommentable(
                from_patchset_biz_id=from_patchset_biz_id,
                to_patchset_biz_id=to_patchset_biz_id,
                patchset_biz_id=to_patchset_biz_id,
                file_path=changed.new_path,
                line_numbers=line_numbers,
            )
        files.append(
            DiffFile(
                **changed.model_dump(),
                diff=diff,
                old_id=_to_str(pick(item, "oldId", "oldBlobId")),
                new_id=_to_str(pick(item, "newId", "newBlobId")),
                commentable=commentable,
            )
        )
    return files


def normalize_check_items(raw: Any, *, sha: str) -> list[CheckItem]:
    statuses: list[CheckItem] = []
    for item in extract_items(raw, "statuses", "items", "list"):
        if not isinstance(item, dict):
            continue
        context = (
            _to_str(pick(item, "context", "name", "pipelineName", default="status")) or "status"
        )
        state = _to_str(pick(item, "state", "status", "result", default="UNKNOWN")) or "UNKNOWN"
        statuses.append(
            CheckItem(
                sha=_to_str(pick(item, "sha", "commitId", default=sha)) or sha,
                context=context,
                state=state,
                description=_to_str(pick(item, "description", "desc", "message")),
                target_url=_to_str(pick(item, "targetUrl", "target_url", "url")),
                created_at=_to_str(pick(item, "createdAt", "createTime")),
                updated_at=_to_str(pick(item, "updatedAt", "updateTime")),
            )
        )
    return statuses


def normalize_flow_run(raw: Any, *, pipeline_id: str, pipeline_run_id: str) -> FlowRunDetail:
    data = unwrap_data(raw)
    if not isinstance(data, dict):
        data = {}
    return FlowRunDetail(
        pipeline_id=_to_str(pick(data, "pipelineId", default=pipeline_id)) or pipeline_id,
        pipeline_run_id=_to_str(pick(data, "pipelineRunId", "runId", default=pipeline_run_id))
        or pipeline_run_id,
        status=_to_str(pick(data, "status", "state")),
        trigger_mode=_to_int(pick(data, "triggerMode"), none=True),
        start_time=_to_int(pick(data, "startTime"), none=True),
        end_time=_to_int(pick(data, "endTime"), none=True),
        web_url=_to_str(pick(data, "webUrl", "url")),
    )


def flow_ids_from_url(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    match = re.search(r"/pipelines/([^/?#]+)/runs/([^/?#]+)", url)
    if match:
        return match.group(1), match.group(2)
    pipeline = re.search(r"[?&]pipelineId=([^&#]+)", url)
    run = re.search(r"[?&](?:pipelineRunId|runId)=([^&#]+)", url)
    if pipeline and run:
        return pipeline.group(1), run.group(1)
    return None


def build_timeline(
    *,
    ref: NormalizedMrRef,
    patchsets: list[PatchSet],
    comments: list[MrComment],
    checks: list[CheckItem],
    body_limit: int = 240,
) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []
    command_prefix = f"yx-llm mr comments {ref.local_id} --repo {ref.repo.display}"
    for patchset in patchsets:
        summary = f"patchset #{patchset.version or '?'}"
        if patchset.short_commit:
            summary += f" `{patchset.short_commit}`"
        summary += " created from source branch"
        events.append(
            TimelineEvent(
                index=0,
                source="patchset",
                timestamp=patchset.created_at or patchset.updated_at,
                summary=summary,
                source_id=patchset.patchset_biz_id,
            )
        )
    pending_comments = list(reversed(comments))
    while pending_comments:
        comment = pending_comments.pop()
        pending_comments.extend(reversed(comment.children))
        body_preview = _preview(comment.content, body_limit)
        hidden: Literal["large_body"] | None = (
            "large_body" if len(comment.content) > body_limit else None
        )
        actor = comment.author
        actor_prefix = f"@{actor.display_name}: " if actor else ""
        events.append(
            TimelineEvent(
                index=0,
                source="comment",
                timestamp=comment.comment_time or comment.last_edit_time,
                actor=actor,
                summary=f"{actor_prefix}{body_preview}",
                source_id=comment.comment_biz_id,
                body_preview=body_preview,
                hidden_reason=hidden,
                expand_command=f"{command_prefix} --comment {comment.comment_biz_id}",
            )
        )
    for check in checks:
        events.append(
            TimelineEvent(
                index=0,
                source="commit_status",
                timestamp=check.updated_at or check.created_at,
                summary=f"{check.context}: {check.state}",
                source_id=check.context,
            )
        )
    events.sort(key=lambda event: event.timestamp or "")
    return [
        event.model_copy(update={"index": index}) for index, event in enumerate(events, start=1)
    ]


def right_side_lines(diff: str | None) -> list[int]:
    if not diff:
        return []
    line_numbers: list[int] = []
    current_new_line: int | None = None
    for line in diff.splitlines():
        if line.startswith("@@"):
            match = re.fullmatch(
                r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@(?: .*)?",
                line,
            )
            if match is None:
                return []
            current_new_line = int(match.group(1))
            continue
        if current_new_line is None:
            continue
        if line == r"\ No newline at end of file":
            continue
        if line.startswith("-"):
            continue
        if line.startswith(("+", " ")) and current_new_line > 0:
            line_numbers.append(current_new_line)
            current_new_line += 1
            continue
        return []
    return line_numbers


def _normalize_comment(item: Any) -> MrComment:
    if not isinstance(item, dict):
        item = {}
    file_path = _to_str(pick(item, "filePath", "file_path", "path"))
    line_number = _to_int(pick(item, "lineNumber", "line", "newLine"), none=True)
    raw_comment_type = _to_str(pick(item, "commentType", "type"))
    comment_type = cast(
        Literal["GLOBAL_COMMENT", "INLINE_COMMENT"],
        raw_comment_type
        if raw_comment_type in {"GLOBAL_COMMENT", "INLINE_COMMENT"}
        else "INLINE_COMMENT"
        if file_path or line_number
        else "GLOBAL_COMMENT",
    )
    raw_state = _to_str(pick(item, "state", "status"))
    state = cast(
        Literal["OPENED", "DRAFT"] | None,
        raw_state if raw_state in {"OPENED", "DRAFT"} else None,
    )
    children = [
        _normalize_comment(child)
        for child in _as_list(pick(item, "children", "replies", "childCommentsList"))
    ]
    return MrComment(
        comment_biz_id=_to_str(pick(item, "commentBizId", "id", "bizId", default="unknown"))
        or "unknown",
        root_comment_biz_id=_to_str(pick(item, "rootCommentBizId", "rootId")),
        parent_comment_biz_id=_to_str(pick(item, "parentCommentBizId", "parentId")),
        comment_type=comment_type,
        state=state,
        resolved=_to_bool(pick(item, "resolved", "isResolved")),
        content=_to_str(pick(item, "content", "body", "text", default="")) or "",
        author=normalize_user(pick(item, "author", "createdBy", "creator", "user")),
        comment_time=_to_str(pick(item, "commentTime", "createdAt", "createTime")),
        last_edit_time=_to_str(pick(item, "lastEditTime", "updatedAt", "updateTime")),
        file_path=file_path,
        line_number=line_number,
        from_patchset_biz_id=_to_str(pick(item, "fromPatchsetBizId", "fromPatchSetBizId")),
        to_patchset_biz_id=_to_str(pick(item, "toPatchsetBizId", "toPatchSetBizId")),
        patchset_biz_id=_to_str(pick(item, "patchsetBizId", "patchSetBizId")),
        outdated=_to_bool(pick(item, "outdated", "isOutdated")),
        children=children,
    )


def _normalize_changed_file(item: Any) -> ChangedFile | None:
    if not isinstance(item, dict):
        return None
    new_path = _to_str(pick(item, "newPath", "new_path", "newFilePath", "filePath", "path", "name"))
    old_path = _to_str(pick(item, "oldPath", "old_path", "oldFilePath"))
    if not new_path and not old_path:
        return None
    return ChangedFile(
        old_path=old_path,
        new_path=new_path or old_path or "unknown",
        new_file=_to_bool(pick(item, "newFile", "isNew", "added")) or False,
        renamed_file=_to_bool(pick(item, "renamedFile", "isRenamed", "renamed")) or False,
        deleted_file=_to_bool(pick(item, "deletedFile", "isDeleted", "deleted")) or False,
        binary_file=_to_bool(pick(item, "binaryFile", "isBinary", "binary")),
        add_lines=_to_int(pick(item, "addLines", "additions", "addedLines"), default=0),
        del_lines=_to_int(pick(item, "delLines", "deletions", "deletedLines"), default=0),
    )


def _walk_file_nodes(raw: Any) -> Iterable[Any]:
    if isinstance(raw, list):
        for item in raw:
            yield from _walk_file_nodes(item)
        return
    if not isinstance(raw, dict):
        return
    if any(pick(raw, key) is not None for key in ("newPath", "new_path", "filePath", "path")):
        yield raw
    for key in ("children", "files", "items", "tree", "nodes", "changedTreeItems"):
        value = pick(raw, key)
        if isinstance(value, list):
            for item in value:
                yield from _walk_file_nodes(item)


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _to_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    return bool(value)


@overload
def _to_int(value: Any, default: int = 0, *, none: Literal[False] = False) -> int: ...


@overload
def _to_int(value: Any, default: int = 0, *, none: Literal[True]) -> int | None: ...


def _to_int(value: Any, default: int = 0, *, none: bool = False) -> int | None:
    if value is None:
        return None if none else default
    try:
        return int(value)
    except (TypeError, ValueError):
        return None if none else default


def _preview(value: str, limit: int) -> str:
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return compact[: max(0, limit - 3)] + "..."


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())
