from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from shlex import quote
from typing import Any, Literal, cast, overload

from .api import unwrap_comment_collection, unwrap_data
from .errors import YxLlmError
from .models import (
    ChangedFile,
    CheckItem,
    CommentLocation,
    DiffCommentable,
    DiffFile,
    FlowRunDetail,
    MrComment,
    MrOverview,
    MrThreadIndex,
    NormalizedMrRef,
    PatchSet,
    ReviewerSummary,
    ThreadCounts,
    ThreadIndexItem,
    ThreadPreview,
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
    has_conflicts = _optional_bool(pick(data, "hasConflicts"))
    has_conflict = _optional_bool(pick(data, "hasConflict"))
    return MrOverview(
        ref=ref,
        title=_to_str(pick(data, "title", "name", default=f"MR !{ref.local_id}"))
        or f"MR !{ref.local_id}",
        web_url=_to_str(pick(data, "detailUrl")) or _to_str(pick(data, "webUrl", "url")),
        author=author,
        status=_to_str(pick(data, "status", "state", "mergeStatus", default="UNKNOWN"))
        or "UNKNOWN",
        source_branch=_to_str(pick(data, "sourceBranch", "source_branch", "sourceRef")),
        target_branch=_to_str(pick(data, "targetBranch", "target_branch", "targetRef")),
        created_at=_to_str(pick(data, "createdAt", "createTime", "created_at")),
        updated_at=_to_str(pick(data, "updatedAt", "updateTime", "updated_at")),
        description=_to_str(pick(data, "description", "desc", default="")) or "",
        total_comments=_to_int(
            pick(data, "totalComments", "totalCommentCount", "commentCount"), none=True
        ),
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
        mr_biz_id=_to_str(pick(data, "mrBizId")) or _to_str(pick(data, "bizId")),
        all_requirements_pass=_optional_bool(pick(data, "allRequirementsPass")),
        server_mergeable=_optional_bool(pick(data, "mergeable")),
        has_conflicts=True
        if has_conflict is True
        else (has_conflicts if has_conflicts is not None else has_conflict),
        labels=[
            str(label) if isinstance(label, str) else str(pick(label, "name", default=""))
            for label in _as_list(pick(data, "labels"))
        ],
    )


def normalize_patchsets(raw: Any, *, legacy: bool = False) -> list[PatchSet]:
    patchsets: list[PatchSet] = []
    for item in extract_items(raw, "patchSets", "patchsets", "items", "list"):
        if not isinstance(item, dict):
            continue
        patchset_id = _to_str(
            pick(item, "patchSetBizId", "patchsetBizId", "patchSetId", "bizId", "id")
        )
        kind = _to_str(pick(item, "relatedMergeItemType", "mergeItemType", "type"))
        if not legacy and patchset_id is not None:
            patchset_id = patchset_id.strip()
        if not patchset_id:
            if legacy or (kind or "").upper() not in {
                "MERGE_SOURCE",
                "SOURCE",
                "MERGE_TARGET",
                "TARGET",
            }:
                continue
            # Keep unidentified candidates for version selection, so an older known ID
            # cannot masquerade as the latest version when a newer ID is missing.
            patchset_id = ""
        patchsets.append(
            PatchSet(
                patchset_biz_id=patchset_id,
                commit_id=_to_str(pick(item, "commitId", "commit_id", "sha")),
                related_merge_item_type=kind,
                created_at=_to_str(pick(item, "createdAt", "createTime", "created_at")),
                updated_at=_to_str(pick(item, "updatedAt", "updateTime", "updated_at")),
                version=_to_int(
                    pick(
                        item,
                        *(
                            ("version", "patchSetNo")
                            if legacy
                            else ("versionNo", "version", "patchSetNo")
                        ),
                    ),
                    none=True,
                ),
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


def _latest_patchset(patchsets: list[PatchSet], kinds: set[str]) -> PatchSet | None:
    candidates = [
        item for item in patchsets if (item.related_merge_item_type or "").upper() in kinds
    ]
    if not candidates:
        return None
    seen: dict[str, str | None] = {}
    for item in candidates:
        if not item.patchset_biz_id:
            continue
        if item.patchset_biz_id in seen and seen[item.patchset_biz_id] != item.commit_id:
            return None
        seen[item.patchset_biz_id] = item.commit_id
    if all(item.version is not None for item in candidates):
        latest = max(item.version or 0 for item in candidates)
        candidates = [item for item in candidates if item.version == latest]
    if len(candidates) > 1:
        dated = [(parse_timestamp(item.created_at or item.updated_at), item) for item in candidates]
        if all(time is not None for time, _ in dated):
            recent = max(time for time, _ in dated if time is not None)
            candidates = [item for time, item in dated if time == recent]
    first = candidates[0]
    if not first.patchset_biz_id or any(
        (item.patchset_biz_id, item.commit_id) != (first.patchset_biz_id, first.commit_id)
        for item in candidates
    ):
        return None
    return first


def select_head_patchset(patchsets: list[PatchSet], *, strict: bool = False) -> PatchSet | None:
    if strict:
        return _latest_patchset(patchsets, {"MERGE_SOURCE", "SOURCE"})
    for patchset in reversed(patchsets):
        if (patchset.related_merge_item_type or "").upper() in {"MERGE_SOURCE", "SOURCE"}:
            return patchset
    return patchsets[-1] if patchsets else None


def select_base_patchset(
    patchsets: list[PatchSet], head: PatchSet | None, *, strict: bool = False
) -> PatchSet | None:
    if strict:
        return _latest_patchset(patchsets, {"MERGE_TARGET", "TARGET"})
    for patchset in reversed(patchsets):
        if (patchset.related_merge_item_type or "").upper() in {"MERGE_TARGET", "TARGET"}:
            return patchset
    for patchset in patchsets:
        if patchset != head:
            return patchset
    return head


def normalize_comments(raw: Any) -> list[MrComment]:
    return [_normalize_comment(item) for item in extract_items(raw, "comments", "items", "list")]


def normalize_comment_tree(
    raw: Any, *, command: str, mr_biz_id: str | None = None
) -> list[MrComment]:
    """Validate all identities before exposing a complete tree or discussion index."""
    raw = unwrap_comment_collection(raw, command=command)

    def invalid(message: str) -> YxLlmError:
        return YxLlmError(message, category="api", command=command)

    if isinstance(raw, dict):
        raw = pick(raw, "comments", "items", "list", "records")
    if not isinstance(raw, list):
        raise invalid("invalid comment collection: expected a list of roots")

    nodes: dict[str, MrComment] = {}
    children: dict[str, list[str]] = {}
    roots: list[str] = []

    def visit(item: Any, parent: str | None, root: str | None) -> str:
        nonlocal mr_biz_id
        if not isinstance(item, dict):
            raise invalid("invalid comment node")
        unwrap_comment_collection(item, command=command)
        raw_id = pick(item, "commentBizId", "id", "bizId")
        if not isinstance(raw_id, (str, int)) or isinstance(raw_id, bool):
            raise invalid("comment business ID is missing or invalid")
        identifier = str(raw_id).strip()
        if not identifier:
            raise invalid("comment business ID is missing or invalid")
        owner = _to_str(pick(item, "mrBizId"))
        if owner:
            if mr_biz_id and owner != mr_biz_id:
                raise invalid(f"comment {identifier} belongs to a different MR")
            mr_biz_id = owner
        root = root or identifier
        node = _normalize_comment(item, children=[], strict=True)
        if node.root_comment_biz_id not in (None, "", root) or node.parent_comment_biz_id not in (
            None,
            "",
            parent,
        ):
            raise invalid(f"comment {identifier} has inconsistent root or parent")
        node.comment_biz_id = identifier
        node.root_comment_biz_id = root
        node.parent_comment_biz_id = parent
        if identifier in nodes:
            if node != nodes[identifier]:
                raise invalid(f"conflicting duplicate comment {identifier}")
        else:
            nodes[identifier] = node
            children[identifier] = []
        replies = pick(
            item,
            "children",
            "replies",
            "childCommentsList",
            "childComments",
            "finalChildComments",
            default=[],
        )
        if not isinstance(replies, list):
            raise invalid(f"invalid replies for comment {identifier}")
        for reply in replies:
            child_id = visit(reply, identifier, root)
            if child_id not in children[identifier]:
                children[identifier].append(child_id)
        return identifier

    for item in raw:
        identifier = visit(item, None, None)
        if identifier not in roots:
            roots.append(identifier)

    def materialize(identifier: str) -> MrComment:
        return nodes[identifier].model_copy(
            update={"children": [materialize(child) for child in children[identifier]]}
        )

    return [materialize(identifier) for identifier in roots]


def walk_comments(root: MrComment) -> Iterable[MrComment]:
    yield root
    for child in root.children:
        yield from walk_comments(child)


def build_thread_index(
    ref: NormalizedMrRef,
    head: PatchSet | None,
    comments: list[MrComment],
    fetched_at: str,
    *,
    include_resolved: bool,
) -> MrThreadIndex:
    counts = ThreadCounts(total_roots=len(comments))
    threads: list[ThreadIndexItem] = []
    for root in comments:
        descendants = list(walk_comments(root))[1:]
        visible = [
            reply for reply in descendants if not reply.is_deleted and reply.state == "OPENED"
        ]
        if root.is_deleted:
            counts.deleted += 1
            if not visible:
                continue
        elif root.state == "DRAFT":
            counts.draft += 1
            continue
        elif root.state != "OPENED" or root.resolved is None:
            counts.unknown += 1
        elif root.resolved:
            counts.resolved += 1
            if not include_resolved:
                continue
        else:
            counts.unresolved += 1
        latest = max(
            visible,
            default=root,
            key=lambda item: (
                parse_timestamp(item.comment_time) or datetime.min.replace(tzinfo=UTC),
                item.comment_biz_id,
            ),
        )
        threads.append(
            ThreadIndexItem(
                root_comment_biz_id=root.comment_biz_id,
                comment_type=root.comment_type,
                state=root.state,
                resolved=root.resolved if not root.is_deleted else None,
                outdated=root.outdated,
                is_deleted=root.is_deleted,
                file_path=root.file_path,
                line_number=root.line_number,
                patchset_biz_id=root.patchset_biz_id,
                from_patchset_biz_id=root.from_patchset_biz_id,
                to_patchset_biz_id=root.to_patchset_biz_id,
                location=root.location,
                reply_count=len(descendants),
                first=_thread_preview(root),
                latest=_thread_preview(latest),
            )
        )
    return MrThreadIndex(
        ref=ref,
        head=head,
        fetched_at=fetched_at,
        include_resolved=include_resolved,
        counts=counts,
        threads=threads,
    )


def _thread_preview(comment: MrComment) -> ThreadPreview:
    return ThreadPreview(
        comment_biz_id=comment.comment_biz_id,
        preview="(deleted)" if comment.is_deleted else _preview(comment.content, 160),
        author=comment.author,
        comment_time=comment.comment_time,
        last_edit_time=comment.last_edit_time,
        state=comment.state,
    )


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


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
                status_id=_to_str(pick(item, "id", "statusId")),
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


def _event_time_key(value: str | None) -> datetime:
    return parse_timestamp(value) or datetime.min.replace(tzinfo=UTC)


def _comment_activity(comment: MrComment) -> list[str]:
    return [
        value
        for value in (
            comment.comment_time,
            comment.last_edit_time,
            comment.last_resolved_status_change_time,
        )
        if value is not None
    ]


def build_timeline(
    *,
    ref: NormalizedMrRef,
    patchsets: list[PatchSet],
    comments: list[MrComment],
    checks: list[CheckItem],
    body_limit: int = 240,
) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []
    command_prefix = f"yx-llm mr comments {ref.local_id} --repo {quote(ref.repo.display)}"
    for patchset in patchsets:
        summary = f"patchset #{patchset.version or '?'}"
        if patchset.short_commit:
            summary += f" `{patchset.short_commit}`"
        summary += f" ({patchset.related_merge_item_type or 'unknown type'})"
        events.append(
            TimelineEvent(
                index=0,
                source="patchset",
                timestamp=patchset.created_at,
                summary=summary,
                source_id=patchset.patchset_biz_id,
                event_id=f"patchset:{patchset.patchset_biz_id}",
                activity_times=[
                    value for value in (patchset.created_at, patchset.updated_at) if value
                ],
            )
        )
    for root in comments:
        tree = list(walk_comments(root))
        for comment in tree:
            preview = (
                "(deleted)"
                if comment.is_deleted
                else "(draft)"
                if comment.state == "DRAFT"
                else _preview(comment.content, body_limit)
            )
            activity_times = (
                [value for node in tree for value in _comment_activity(node)]
                if comment is root
                else _comment_activity(comment)
            )
            actor = comment.author
            actor_prefix = f"@{actor.display_name}: " if actor else ""
            events.append(
                TimelineEvent(
                    index=0,
                    source="comment",
                    timestamp=comment.comment_time,
                    actor=actor,
                    summary=f"{actor_prefix}{preview}",
                    source_id=comment.comment_biz_id,
                    event_id=f"comment:{comment.comment_biz_id}",
                    activity_times=activity_times,
                    body_preview=preview,
                    hidden_reason="large_body" if len(comment.content) > body_limit else None,
                    expand_command=f"{command_prefix} --comment {quote(comment.comment_biz_id)}",
                )
            )
    for check in checks:
        events.append(
            TimelineEvent(
                index=0,
                source="commit_status",
                timestamp=check.created_at,
                summary=f"{check.context}: {check.state}",
                source_id=check.context,
                event_id=f"commit_status:{check.sha}:{check.status_id or check.context}",
                activity_times=[value for value in (check.created_at, check.updated_at) if value],
            )
        )
    unique: dict[str, TimelineEvent] = {}
    for event in events:
        event.activity_at = max(
            (value for value in event.activity_times if parse_timestamp(value) is not None),
            key=_event_time_key,
            default=None,
        )
        identifier = event.event_id or event.source_id
        previous = unique.get(identifier)
        if previous is None or (_event_time_key(event.activity_at), event.summary) > (
            _event_time_key(previous.activity_at),
            previous.summary,
        ):
            unique[identifier] = event

    return sorted(
        unique.values(),
        key=lambda event: (
            parse_timestamp(event.timestamp) is None,
            _event_time_key(event.timestamp),
            event.source,
            event.event_id or event.source_id,
        ),
    )


def timeline_selection(
    events: list[TimelineEvent],
    *,
    after: datetime | None = None,
    before: datetime | None = None,
    recent: bool = False,
) -> list[TimelineEvent]:
    chosen: list[TimelineEvent] = []
    for event in events:
        original = parse_timestamp(event.timestamp)
        candidates = event.activity_times if after is not None else [event.timestamp]
        matches = [
            value
            for value in candidates
            if (time := parse_timestamp(value)) is not None
            and (after is None or time >= after)
            and (before is None or time < before)
        ]
        if after is None and before is None:
            chosen.append(event)
        elif matches or original is None:
            chosen.append(
                event.model_copy(
                    update={
                        "activity_at": max(matches, key=_event_time_key, default=None),
                    }
                )
            )
    chosen = [
        event.model_copy(update={"index": index}) for index, event in enumerate(chosen, start=1)
    ]
    if recent:
        return sorted(
            chosen,
            key=lambda event: (_event_time_key(event.activity_at), event.index),
        )
    return chosen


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


def _normalize_comment(
    item: Any, *, children: list[MrComment] | None = None, strict: bool = False
) -> MrComment:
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
    if children is None:
        children = [
            _normalize_comment(child)
            for child in _as_list(pick(item, "children", "replies", "childCommentsList"))
        ]
    bool_value = _optional_bool if strict else _to_bool
    location = pick(item, "location")
    patchset_id = pick(item, "patchsetBizId", "patchSetBizId")
    if strict and patchset_id is None:
        patchset_id = pick(pick(item, "relatedPatchset"), "patchSetBizId")
    return MrComment(
        comment_biz_id=_to_str(pick(item, "commentBizId", "id", "bizId", default="unknown"))
        or "unknown",
        root_comment_biz_id=_to_str(pick(item, "rootCommentBizId", "rootId")),
        parent_comment_biz_id=_to_str(pick(item, "parentCommentBizId", "parentId")),
        comment_type=comment_type,
        state=state,
        resolved=bool_value(pick(item, "resolved", "isResolved")),
        content=_to_str(pick(item, "content", "body", "text", default="")) or "",
        author=normalize_user(pick(item, "author", "createdBy", "creator", "user")),
        comment_time=_to_str(pick(item, "commentTime", "createdAt", "createTime")),
        last_edit_time=_to_str(pick(item, "lastEditTime", "updatedAt", "updateTime")),
        file_path=file_path,
        line_number=line_number,
        from_patchset_biz_id=_to_str(pick(item, "fromPatchsetBizId", "fromPatchSetBizId")),
        to_patchset_biz_id=_to_str(pick(item, "toPatchsetBizId", "toPatchSetBizId")),
        patchset_biz_id=_to_str(patchset_id),
        outdated=bool_value(pick(item, "outdated", "isOutdated")),
        children=children,
        is_deleted=_optional_bool(pick(item, "isDeleted", "deleted")),
        last_resolved_status_change_time=_to_str(pick(item, "lastResolvedStatusChangeTime")),
        location=(
            CommentLocation(
                can_located=_optional_bool(pick(location, "canLocated", "canLocate")),
                located_file_path=_to_str(pick(location, "locatedFilePath")),
                located_line_number=_to_int(pick(location, "locatedLineNumber"), none=True),
                located_patch_set_biz_id=_to_str(pick(location, "locatedPatchSetBizId")),
            )
            if isinstance(location, dict)
            else None
        ),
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


def _optional_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value in (1, "1", "true", "TRUE", "True"):
        return True
    if value in (0, "0", "false", "FALSE", "False"):
        return False
    return None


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
