from __future__ import annotations

import re
from datetime import UTC, datetime
from shlex import quote
from typing import Literal

from .api import YunxiaoApiClient, host_has_mr_command, missing_host_command
from .config import run_yunxiao
from .errors import YxLlmError
from .models import (
    CheckItem,
    CommandTarget,
    CreateChangeRequestCommentRequest,
    DiffStartCommands,
    DoctorOutput,
    DoctorProbe,
    FlowRunDetail,
    GetChangeRequestRequest,
    GetChangeRequestTreeRequest,
    GetCompareRequest,
    GetPipelineRunRequest,
    ListChangeRequestPatchSetsRequest,
    ListCommitStatusesRequest,
    ListMergeRequestCommentsRequest,
    MrChecksOutput,
    MrComment,
    MrCommentOutput,
    MrCommentsOutput,
    MrCommentUpdateOutput,
    MrDiffStartOutput,
    MrFilesOutput,
    MrOverview,
    MrReviewCommentOutput,
    MrReviewOutput,
    MrSnapshotOutput,
    MrViewChecks,
    MrViewFiles,
    MrViewFrontmatter,
    MrViewOutput,
    MrViewTimeline,
    NormalizedMrRef,
    PatchSet,
    ReviewChangeRequestRequest,
)
from .normalization import (
    build_thread_index,
    build_timeline,
    flow_ids_from_url,
    normalize_changed_files,
    normalize_check_items,
    normalize_comment_tree,
    normalize_comments,
    normalize_diff_files,
    normalize_flow_run,
    normalize_overview,
    normalize_patchsets,
    select_base_patchset,
    select_head_patchset,
    timeline_selection,
    walk_comments,
)
from .review_checks import attach_native_statuses, merge_conditions
from .selectors import parse_repo_selector, resolve_mr_ref


class YunxiaoService:
    def __init__(
        self,
        client: YunxiaoApiClient | None = None,
        *,
        command: str = "api",
    ) -> None:
        self.client = client or YunxiaoApiClient(command=command)

    def close(self) -> None:
        close = getattr(self.client, "close", None)
        if close:
            close()

    def doctor(self, *, repo: str | None = None, mr: int | None = None) -> DoctorOutput:
        login = run_yunxiao(
            ["auth", "status", "--json", "active"],
            command="yx-llm doctor",
        )
        if not isinstance(login, dict) or login.get("active") is not True:
            raise YxLlmError(
                "yunxiao CLI has no active login",
                category="authentication",
                command="yx-llm doctor",
                next_commands=["yunxiao auth login"],
            )
        probes = [
            DoctorProbe(name="yunxiao CLI", ok=True, detail="available"),
            DoctorProbe(name="active login", ok=True, detail="authenticated"),
        ]
        if repo:
            try:
                parsed = parse_repo_selector(repo)
                probes.append(
                    DoctorProbe(
                        name=f"repository selector (`{repo}`)",
                        ok=True,
                        detail=parsed.repo.repository_id,
                    )
                )
                if mr is not None:
                    self.client.get_change_request(
                        GetChangeRequestRequest(
                            organization_id=parsed.organization_id,
                            repository_id=parsed.repo.repository_id,
                            local_id=mr,
                        )
                    )
                    probes.append(
                        DoctorProbe(
                            name=f"merge request (`{mr}`)",
                            ok=True,
                            command_or_api="GetChangeRequest",
                        )
                    )
            except YxLlmError as exc:
                probes.append(DoctorProbe(name="remote probe", ok=False, detail=exc.message))
        status = "ok" if all(probe.ok for probe in probes) else "unhealthy"
        capable = host_has_mr_command("comment-edit", command="yx-llm doctor")
        checks_capable = host_has_mr_command("checks", command="yx-llm doctor")
        probes.extend(
            [
                DoctorProbe(
                    name="P1 comment update",
                    ok=True if capable else None,
                    detail="available" if capable else "optional; upgrade yunxiao-cli",
                ),
                DoctorProbe(
                    name="P1 native checks",
                    ok=True if checks_capable else None,
                    detail="available" if checks_capable else "optional; upgrade yunxiao-cli",
                ),
            ]
        )
        return DoctorOutput(probes=probes, status=status)  # type: ignore[arg-type]

    def _overview(self, ref: NormalizedMrRef):
        return normalize_overview(
            self.client.get_change_request(
                GetChangeRequestRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                )
            ),
            ref,
        )

    def view(
        self,
        subject: str,
        *,
        repo: str | None,
        page_size: int = 20,
        flow_pipeline_id: str | None = None,
        flow_run_id: str | None = None,
        sections: set[str] | None = None,
        include_resolved: bool = False,
        after: datetime | None = None,
        before: datetime | None = None,
        timeline_page: int | None = None,
        timeline_page_size: int | None = None,
    ) -> MrViewOutput:
        command = "yx-llm mr view"
        fetched_at = now_iso()
        ref = resolve_mr_ref(subject, repo=repo, command=command)
        sections = sections if sections is not None else {"overview"}
        compact = "overview" in sections
        selected = {"meta", "description", "timeline", "checks", "threads"} if compact else sections
        overview = self._overview(ref) if selected & {"meta", "description", "checks"} else None
        patchsets, base_patchset, head_patchset = (
            self._patchset_context(ref)
            if selected & {"meta", "timeline", "checks", "files", "threads"}
            else ([], None, None)
        )
        comments = (
            self._read_comment_tree(
                ref, command=command, mr_biz_id=overview.mr_biz_id if overview else None
            )
            if selected & {"timeline", "threads"}
            else []
        )
        ended = overview is not None and overview.status.upper() in {"CLOSED", "MERGED"}
        explicit_flow = flow_pipeline_id is not None or flow_run_id is not None
        read_checks = bool(selected & {"checks", "timeline"}) and (
            not compact or not ended or explicit_flow
        )
        checks = (
            self._checks_for_head(
                ref,
                head_patchset,
                flow_pipeline_id=flow_pipeline_id,
                flow_run_id=flow_run_id,
                enrich_flow=("checks" in selected and not compact) or explicit_flow,
            )
            if read_checks
            else []
        )
        files = (
            self._changed_files(ref, base_patchset, head_patchset) if "files" in selected else []
        )
        shown_files = files[:page_size]
        events = (
            build_timeline(ref=ref, patchsets=patchsets, comments=comments, checks=checks)
            if "timeline" in selected
            else []
        )
        events = timeline_selection(events, after=after, before=before, recent=compact)
        index = (
            build_thread_index(
                ref, head_patchset, comments, fetched_at, include_resolved=include_resolved
            )
            if "threads" in selected
            else None
        )
        repo_arg = quote(ref.repo.display)
        prefix = f"yx-llm mr view {ref.local_id} --repo {repo_arg}"
        file_patch_args = (
            f" --from-patchset {quote(base_patchset.patchset_biz_id)}"
            f" --to-patchset {quote(head_patchset.patchset_biz_id)}"
            if base_patchset and head_patchset
            else None
        )
        timeline = MrViewTimeline(total=len(events))
        if after is not None:
            timeline.after = after.isoformat()
        if before is not None:
            timeline.before = before.isoformat()
        if after is not None or before is not None:
            timeline.notes.append(
                "Only observable timestamps and current content are available. "
                "Events without a known original time are included."
            )
        if compact:
            timeline.shown = events[-8:]
        elif timeline_page is not None or timeline_page_size is not None:
            timeline.page = timeline_page or 1
            timeline.page_size = timeline_page_size or 20
            start = (timeline.page - 1) * timeline.page_size
            timeline.shown = events[start : start + timeline.page_size]
            window = (f" --after {timeline.after}" if timeline.after else "") + (
                f" --before {timeline.before}" if timeline.before else ""
            )
            for page in ([timeline.page - 1] if timeline.page > 1 else []) + (
                [timeline.page + 1] if start + timeline.page_size < len(events) else []
            ):
                timeline.expand_commands.append(
                    f"{prefix} --show timeline{window} "
                    f"--timeline-page {page} --timeline-page-size {timeline.page_size}"
                )
        else:
            timeline.shown = events
        timeline.hidden_count = len(events) - len(timeline.shown)
        check_output = (
            self._view_checks(
                ref,
                overview,
                head_patchset,
                checks,
                native_requested="checks" in selected and not compact,
                flow_pipeline_id=flow_pipeline_id,
                flow_run_id=flow_run_id,
            )
            if "checks" in selected
            else MrViewChecks()
        )
        return MrViewOutput(
            frontmatter=MrViewFrontmatter(
                mr=ref.local_id,
                repo=ref.repo.display,
                title=overview.title if overview else None,
                url=overview.web_url if overview else None,
                state=overview.status if overview else None,
                source_branch=overview.source_branch if overview else None,
                target_branch=overview.target_branch if overview else None,
                author=overview.author.display_name if overview and overview.author else None,
                updated_at=overview.updated_at if overview else None,
                fetched_at=fetched_at,
                head_commit=head_patchset.commit_id if head_patchset else None,
                head_patchset=head_patchset.patchset_biz_id if head_patchset else None,
            ),
            overview=overview,
            timeline=timeline,
            threads=index,
            files=MrViewFiles(
                from_patchset_biz_id=base_patchset.patchset_biz_id if base_patchset else None,
                to_patchset_biz_id=head_patchset.patchset_biz_id if head_patchset else None,
                total=len(files) if file_patch_args else None,
                total_add_lines=sum(file.add_lines for file in files) if file_patch_args else None,
                total_del_lines=sum(file.del_lines for file in files) if file_patch_args else None,
                shown=shown_files,
                expand_commands=[
                    f"yx-llm mr files {ref.local_id} --repo {repo_arg} --page 1 --page-size 20"
                    f"{file_patch_args}",
                    *(
                        [
                            f"yx-llm mr diff-start {ref.local_id} --repo {repo_arg} "
                            f"--path {quote(shown_files[0].new_path)}{file_patch_args}"
                        ]
                        if shown_files
                        else []
                    ),
                ]
                if "files" in selected and file_patch_args is not None
                else [],
            ),
            checks=check_output,
            sections=sections,
            next_commands=(
                [
                    f"{prefix} --show description",
                    f"{prefix} --show timeline",
                    f"{prefix} --show threads",
                    f"{prefix} --show checks",
                    f"{prefix} --show files",
                    f"yx-llm mr diff-start {ref.local_id} --repo {repo_arg}",
                ]
                if compact
                else []
            ),
            actions=self._actions(ref) if "actions" in selected else [],
        )

    def _read_comment_tree(
        self,
        ref: NormalizedMrRef,
        *,
        command: str,
        mr_biz_id: str | None = None,
        ids: list[str] | None = None,
        comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] | None = None,
        resolved: bool | None = None,
        state: Literal["OPENED", "DRAFT"] | None = None,
        path: str | None = None,
    ) -> list[MrComment]:
        return normalize_comment_tree(
            self.client.list_merge_request_comments(
                ListMergeRequestCommentsRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                    comment_biz_id_list=ids or [],
                    comment_type=comment_type,
                    resolved=resolved,
                    state=state,
                    file_path=path,
                )
            ),
            command=command,
            mr_biz_id=mr_biz_id,
        )

    def snapshot(self, subject: str, *, repo: str | None) -> MrSnapshotOutput:
        return self._snapshot(subject, repo=repo, command="yx-llm mr snapshot")

    def _snapshot(
        self,
        subject: str,
        *,
        repo: str | None,
        command: str,
        flow_pipeline_id: str | None = None,
        flow_run_id: str | None = None,
    ) -> MrSnapshotOutput:
        ref = resolve_mr_ref(subject, repo=repo, command=command)
        overview = normalize_overview(
            self.client.get_change_request(
                GetChangeRequestRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                )
            ),
            ref,
        )
        patchsets, base_patchset, head_patchset = self._patchset_context(ref, legacy=True)
        comments = normalize_comments(
            self.client.list_merge_request_comments(
                ListMergeRequestCommentsRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                )
            )
        )
        checks = self._checks_for_head(
            ref,
            head_patchset,
            flow_pipeline_id=flow_pipeline_id,
            flow_run_id=flow_run_id,
        )
        return MrSnapshotOutput(
            overview=overview.model_copy(
                update={
                    "reviewers": sorted(
                        overview.reviewers,
                        key=lambda item: (
                            item.user_id or item.username or item.email or item.name or "",
                            item.model_dump_json(exclude_none=True),
                        ),
                    )
                }
            ),
            patchsets=patchsets,
            base_patchset=base_patchset,
            head_patchset=head_patchset,
            comments=_sorted_comments(comments),
            checks=sorted(
                checks,
                key=lambda item: (
                    item.context,
                    item.sha,
                    item.model_dump_json(exclude_none=True),
                ),
            ),
        )

    def comments(
        self,
        subject: str,
        *,
        repo: str | None,
        comment: str | list[str] | None = None,
        comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] | None = None,
        resolved: bool | None = None,
        state: Literal["OPENED", "DRAFT"] | None = None,
        path: str | None = None,
    ) -> MrCommentsOutput:
        command = "yx-llm mr comments"
        fetched_at = now_iso()
        ids = [comment] if isinstance(comment, str) else (comment or [])
        ids = list(dict.fromkeys(identifier.strip() for identifier in ids))
        if "" in ids:
            raise YxLlmError("comment ID cannot be empty", category="validation", command=command)
        ref = resolve_mr_ref(subject, repo=repo, command=command)
        comments = self._read_comment_tree(
            ref,
            command=command,
            ids=ids,
            comment_type=comment_type,
            resolved=resolved,
            state=state,
            path=path,
        )
        if ids:
            by_id = {node.comment_biz_id: root for root in comments for node in walk_comments(root)}
            missing = [identifier for identifier in ids if identifier not in by_id]
            if missing:
                raise YxLlmError(
                    f"requested comment IDs not found: {', '.join(missing)}",
                    category="api",
                    command=command,
                    target=CommandTarget(repo=ref.repo.display, local_id=ref.local_id),
                )
            selected = {by_id[identifier].comment_biz_id: by_id[identifier] for identifier in ids}
            comments = list(selected.values())
        return MrCommentsOutput(
            ref=ref,
            comments=comments,
            comment_filter=ids[0] if len(ids) == 1 else None,
            comment_ids=ids,
            fetched_at=fetched_at,
            actions=[
                f"yx-llm mr comment {ref.local_id} --repo {quote(ref.repo.display)} "
                "--reply-to <commentBizId> --body '<reply_body>'"
            ],
        )

    def files(
        self,
        subject: str,
        *,
        repo: str | None,
        page: int,
        page_size: int,
        from_patchset: str | None = None,
        to_patchset: str | None = None,
    ) -> MrFilesOutput:
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr files")
        _, base_patchset, head_patchset = self._patchset_context(ref)
        from_id = from_patchset or (base_patchset.patchset_biz_id if base_patchset else None)
        to_id = to_patchset or (head_patchset.patchset_biz_id if head_patchset else None)
        if not from_id or not to_id:
            raise YxLlmError(
                "cannot determine source and target patchsets for files",
                category="validation",
                command="yx-llm mr files",
                target=CommandTarget(repo=ref.repo.display, local_id=ref.local_id),
            )
        files = self._changed_files_by_ids(ref, from_id, to_id)
        start = max(page - 1, 0) * page_size
        shown = files[start : start + page_size]
        previous_command = None
        next_command = None
        if page > 1:
            previous_command = (
                f"yx-llm mr files {ref.local_id} --repo {quote(ref.repo.display)} "
                f"--page {page - 1} --page-size {page_size} "
                f"--from-patchset {quote(from_id)} --to-patchset {quote(to_id)}"
            )
        if start + page_size < len(files):
            next_command = (
                f"yx-llm mr files {ref.local_id} --repo {quote(ref.repo.display)} "
                f"--page {page + 1} --page-size {page_size} "
                f"--from-patchset {quote(from_id)} --to-patchset {quote(to_id)}"
            )
        return MrFilesOutput(
            ref=ref,
            from_patchset_biz_id=from_id,
            to_patchset_biz_id=to_id,
            total_files=len(files),
            total_add_lines=sum(file.add_lines for file in files),
            total_del_lines=sum(file.del_lines for file in files),
            files=shown,
            page=page,
            page_size=page_size,
            previous_command=previous_command,
            next_command=next_command,
        )

    def diff_start(
        self,
        subject: str,
        *,
        repo: str | None,
        path: str | None = None,
        hunks: str | None = None,
        context_lines: int = 3,
        from_patchset: str | None = None,
        to_patchset: str | None = None,
    ) -> MrDiffStartOutput:
        del hunks, context_lines
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr diff-start")
        patchsets, base_patchset, head_patchset = self._patchset_context(ref)
        from_id = from_patchset or (base_patchset.patchset_biz_id if base_patchset else None)
        to_id = to_patchset or (head_patchset.patchset_biz_id if head_patchset else None)
        if not from_id or not to_id:
            raise YxLlmError(
                "cannot determine patchset context for diff",
                category="validation",
                command="yx-llm mr diff-start",
                target=CommandTarget(repo=ref.repo.display, local_id=ref.local_id),
            )
        from_commits = {item.commit_id for item in patchsets if item.patchset_biz_id == from_id}
        to_commits = {item.commit_id for item in patchsets if item.patchset_biz_id == to_id}
        from_commit = from_commits.pop() if len(from_commits) == 1 else None
        to_commit = to_commits.pop() if len(to_commits) == 1 else None
        if not from_commit or not to_commit:
            raise YxLlmError(
                "cannot determine commit context for diff",
                category="validation",
                command="yx-llm mr diff-start",
                target=CommandTarget(repo=ref.repo.display, local_id=ref.local_id),
            )
        files = self._changed_files_by_ids(ref, from_id, to_id)
        compare = self.client.get_compare(
            GetCompareRequest(
                organization_id=ref.organization_id,
                repository_id=ref.repo.repository_id,
                from_ref=from_commit,
                to_ref=to_commit,
            )
        )
        diff_files = normalize_diff_files(
            compare,
            changed_files=files,
            from_patchset_biz_id=from_id,
            to_patchset_biz_id=to_id,
            path_filter=path,
        )
        return MrDiffStartOutput(
            ref=ref,
            from_patchset_biz_id=from_id,
            to_patchset_biz_id=to_id,
            from_commit=from_commit,
            to_commit=to_commit,
            current_head_patchset_biz_id=head_patchset.patchset_biz_id if head_patchset else None,
            head_commit=head_patchset.commit_id if head_patchset else None,
            files=diff_files,
            path=path,
            commands=DiffStartCommands(
                focus_file=[
                    f"yx-llm mr diff-start {ref.local_id} --repo {quote(ref.repo.display)} "
                    f"--path {quote(file.new_path)} --from-patchset {quote(from_id)} "
                    f"--to-patchset {quote(to_id)}"
                    for file in diff_files
                ],
                comment_inline=[
                    "yx-llm mr review-comment "
                    f"{ref.local_id} --repo {quote(ref.repo.display)} "
                    f"--path {quote(file.commentable.file_path)} "
                    f"--line {file.commentable.line_numbers[0]} "
                    f"--patchset {quote(file.commentable.patchset_biz_id)} "
                    f"--from-patchset {quote(file.commentable.from_patchset_biz_id)} "
                    f"--to-patchset {quote(file.commentable.to_patchset_biz_id)} "
                    "--body '<comment_body>'"
                    for file in diff_files
                    if file.commentable is not None
                ],
            ),
        )

    def _view_checks(
        self,
        ref: NormalizedMrRef,
        overview: MrOverview | None,
        head: PatchSet | None,
        checks: list[CheckItem],
        *,
        native_requested: bool,
        flow_pipeline_id: str | None,
        flow_run_id: str | None,
    ) -> MrViewChecks:
        output = MrViewChecks(
            head_commit=head.commit_id if head else None,
            head_patchset=head.patchset_biz_id if head else None,
            items=checks,
            flow_enrichment=_flow_enrichment(checks, flow_pipeline_id, flow_run_id),
        )
        if native_requested:
            if head is None or not head.commit_id:
                output.native_state = "unknown_head"
            else:
                try:
                    output.native = self.client.native_checks(ref, head.patchset_biz_id)
                    output.native_state = "available"
                    output.items, output.unmatched_native_statuses = attach_native_statuses(
                        checks, output.native, head.commit_id
                    )
                except YxLlmError as exc:
                    if missing_host_command(exc, "checks"):
                        output.native_state = "unsupported_host"
                    else:
                        output.native_state = "unavailable"
                        output.native_error = exc.to_command_error()
        output.conditions = merge_conditions(
            overview,
            native_state=output.native_state,
            native=output.native,
            head_commit=output.head_commit,
        )
        return output

    def checks(
        self,
        subject: str,
        *,
        repo: str | None,
        flow_pipeline_id: str | None = None,
        flow_run_id: str | None = None,
    ) -> MrChecksOutput:
        fetched_at = now_iso()
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr checks")
        overview = self._overview(ref)
        _, _, head_patchset = self._patchset_context(ref)
        checks = self._checks_for_head(
            ref,
            head_patchset,
            flow_pipeline_id=flow_pipeline_id,
            flow_run_id=flow_run_id,
        )
        evidence = self._view_checks(
            ref,
            overview,
            head_patchset,
            checks,
            native_requested=True,
            flow_pipeline_id=flow_pipeline_id,
            flow_run_id=flow_run_id,
        )
        notes = [
            "checks source: Codeup commit status",
            "Flow details are best-effort and only loaded from targetUrl or explicit pipeline ids.",
        ]
        if not checks and head_patchset and head_patchset.commit_id:
            notes.append(
                "This does not mean the pipeline did not run. It only means Codeup has "
                "no status records for this commit."
            )
        return MrChecksOutput(
            ref=ref,
            head_commit=evidence.head_commit,
            head_patchset=evidence.head_patchset,
            items=evidence.items,
            flow_enrichment=evidence.flow_enrichment,
            native=evidence.native,
            native_state=evidence.native_state,
            native_error=evidence.native_error,
            unmatched_native_statuses=evidence.unmatched_native_statuses,
            conditions=evidence.conditions,
            notes=notes,
            fetched_at=fetched_at,
        )

    def update_comment(
        self,
        subject: str,
        *,
        repo: str | None,
        comment_id: str,
        action: Literal["edit", "resolve", "unresolve"],
        body: str | None = None,
    ) -> MrCommentUpdateOutput:
        command = f"yx-llm mr {'comment-edit' if action == 'edit' else action + '-comment'}"
        identifier = comment_id.strip()
        if not identifier or (action == "edit" and (body is None or not body.strip())):
            raise YxLlmError(
                "comment ID and nonempty edit body required", category="validation", command=command
            )
        ref = resolve_mr_ref(subject, repo=repo, command=command)
        target = CommandTarget(
            repo=ref.repo.display, local_id=ref.local_id, comment_biz_id=identifier
        )
        read = (
            f"yx-llm mr comments {ref.local_id} --repo {quote(ref.repo.display)} "
            f"--comment {quote(identifier)}"
        )
        if not host_has_mr_command("comment-edit", command=command):
            raise YxLlmError(
                "P1 comment update requires a yunxiao-cli build supporting mr comment-edit",
                category="configuration",
                command=command,
                target=target,
                next_commands=["go install github.com/gouzil/yunxiao-cli/cmd/yunxiao@latest"],
            )
        previous_body = None
        if action != "edit":
            trees = self._read_comment_tree(ref, command=command, ids=[identifier])
            root = next(
                (
                    tree
                    for tree in trees
                    if any(item.comment_biz_id == identifier for item in walk_comments(tree))
                ),
                None,
            )
            if root is None:
                raise YxLlmError(
                    "comment ID not found",
                    category="api",
                    command=command,
                    target=target,
                    next_commands=[read],
                )
            if root.comment_biz_id != identifier:
                correct = (
                    f"{command} {ref.local_id} --repo {quote(ref.repo.display)} "
                    f"--comment {quote(root.comment_biz_id)}"
                )
                raise YxLlmError(
                    f"resolve/unresolve requires root comment ID {root.comment_biz_id}",
                    category="validation",
                    command=command,
                    target=target,
                    next_commands=[correct],
                )
            previous_body = root.content
        try:
            receipt = self.client.update_comment(ref, identifier, action, body=body)
        except YxLlmError as exc:
            status = re.search(r"\bHTTP status:\s*(4\d{2})\b", exc.message)
            explicit_failure = (
                exc.category
                in {"permission", "authentication", "configuration", "selector", "validation"}
                or "update rejected" in exc.message
                or (status is not None and status.group(1) != "408")
            )
            description = (
                "comment update failed" if explicit_failure else "comment update outcome unverified"
            )
            raise YxLlmError(
                f"{description}: {exc.message}",
                category=exc.category,
                command=command,
                target=target,
                next_commands=[read],
            ) from exc
        expected_resolved = None if action == "edit" else action == "resolve"
        if (
            isinstance(receipt, dict)
            and str(receipt.get("mergeRequestId")) == str(ref.local_id)
            and receipt.get("commentId") == identifier
            and receipt.get("action") == action
            and receipt.get("result") is False
        ):
            raise YxLlmError(
                "comment update rejected (result=false)",
                category="api",
                command=command,
                target=target,
                next_commands=[read],
            )
        if (
            not isinstance(receipt, dict)
            or str(receipt.get("mergeRequestId")) != str(ref.local_id)
            or receipt.get("commentId") != identifier
            or receipt.get("action") != action
            or receipt.get("result") is not True
            or "resolved" not in receipt
            or receipt["resolved"] is not expected_resolved
        ):
            raise YxLlmError(
                "comment update outcome unverified: unexpected host receipt",
                category="api",
                command=command,
                target=target,
                next_commands=[read],
            )
        observed = None
        note = None
        try:
            trees = self._read_comment_tree(ref, command=command, ids=[identifier])
            observed = next(
                (
                    item
                    for root in trees
                    for item in walk_comments(root)
                    if item.comment_biz_id == identifier
                ),
                None,
            )
            verified = observed is not None and (
                observed.content == body
                if action == "edit"
                else observed.root_comment_biz_id == identifier
                and observed.resolved is expected_resolved
                and observed.content == previous_body
            )
            if not verified:
                note = "API acknowledged the update, but the observed comment does not confirm it"
                if (
                    action == "edit"
                    and body is not None
                    and observed is not None
                    and body.rstrip("\r\n") == observed.content
                    and body != observed.content
                ):
                    note = (
                        "API acknowledged the update, but the read-back body "
                        "lost trailing line endings"
                    )
        except YxLlmError as exc:
            verified = False
            note = f"API acknowledged the update, but read-back failed: {exc.message}"
        return MrCommentUpdateOutput(
            ref=ref,
            comment_biz_id=identifier,
            action=action,
            verified=verified,
            observed=observed,
            note=note,
        )

    def comment(
        self,
        subject: str,
        *,
        repo: str | None,
        body: str,
        images: list[str] | None = None,
        image_branch: str | None = None,
        reply_to: str | None = None,
        draft: bool | None = None,
        resolved: bool | None = None,
    ) -> MrCommentOutput:
        if not images and image_branch is None and not body.strip():
            raise YxLlmError(
                "comment body cannot be empty", category="validation", command="yx-llm mr comment"
            )
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr comment")
        raw = self.client.create_change_request_comment(
            CreateChangeRequestCommentRequest(
                organization_id=ref.organization_id,
                repository_id=ref.repo.repository_id,
                local_id=ref.local_id,
                comment_type="GLOBAL_COMMENT",
                content=body,
                images=images or [],
                image_branch=image_branch,
                draft=draft,
                resolved=resolved,
                parent_comment_biz_id=reply_to,
                root_comment_biz_id=reply_to,
            )
        )
        comment = normalize_comments([raw])[0]
        return MrCommentOutput(ref=ref, action="create_global_comment", comment=comment)

    def review_comment(
        self,
        subject: str,
        *,
        repo: str | None,
        path: str,
        line: int,
        patchset: str,
        from_patchset: str,
        to_patchset: str,
        body: str,
        images: list[str] | None = None,
        image_branch: str | None = None,
        draft: bool | None = None,
        resolved: bool | None = None,
    ) -> MrReviewCommentOutput:
        if line < 1:
            raise YxLlmError(
                "inline comment line must be a positive integer",
                category="validation",
                command="yx-llm mr review-comment",
            )
        if not all([path, patchset, from_patchset, to_patchset]):
            raise YxLlmError(
                "inline comment requires path, line, patchset, from-patchset and to-patchset",
                category="validation",
                command="yx-llm mr review-comment",
                next_commands=["yx-llm mr diff-start <mr> --repo <repo>"],
            )
        if not images and image_branch is None and not body.strip():
            raise YxLlmError(
                "comment body cannot be empty",
                category="validation",
                command="yx-llm mr review-comment",
            )
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr review-comment")
        raw = self.client.create_change_request_comment(
            CreateChangeRequestCommentRequest(
                organization_id=ref.organization_id,
                repository_id=ref.repo.repository_id,
                local_id=ref.local_id,
                comment_type="INLINE_COMMENT",
                content=body,
                images=images or [],
                image_branch=image_branch,
                draft=draft,
                resolved=resolved,
                file_path=path,
                line_number=line,
                patchset_biz_id=patchset,
                from_patchset_biz_id=from_patchset,
                to_patchset_biz_id=to_patchset,
            )
        )
        comment = normalize_comments([raw])[0]
        return MrReviewCommentOutput(ref=ref, action="create_inline_comment", comment=comment)

    def review(
        self,
        subject: str,
        *,
        repo: str | None,
        opinion: Literal["PASS", "NOT_PASS"],
        body: str | None = None,
        submit_draft_comment_ids: list[str] | None = None,
    ) -> MrReviewOutput:
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr review")
        raw = self.client.review_change_request(
            ReviewChangeRequestRequest(
                organization_id=ref.organization_id,
                repository_id=ref.repo.repository_id,
                local_id=ref.local_id,
                review_opinion=opinion,
                review_comment=body,
                submit_draft_comment_ids=submit_draft_comment_ids or [],
            )
        )
        result = (
            bool(raw.get("result", raw.get("success", True)))
            if isinstance(raw, dict)
            else bool(raw)
        )
        return MrReviewOutput(ref=ref, review_opinion=opinion, result=result)

    def _patchset_context(self, ref, *, legacy: bool = False):
        patchsets = normalize_patchsets(
            self.client.list_change_request_patchsets(
                ListChangeRequestPatchSetsRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                )
            ),
            legacy=legacy,
        )
        head_patchset = select_head_patchset(patchsets, strict=not legacy)
        base_patchset = select_base_patchset(patchsets, head_patchset, strict=not legacy)
        return [item for item in patchsets if item.patchset_biz_id], base_patchset, head_patchset

    def _changed_files(self, ref, base_patchset, head_patchset):
        from_id = base_patchset.patchset_biz_id if base_patchset else None
        to_id = head_patchset.patchset_biz_id if head_patchset else None
        return self._changed_files_by_ids(ref, from_id, to_id)

    def _changed_files_by_ids(self, ref, from_id: str | None, to_id: str | None):
        if not from_id or not to_id:
            return []
        return normalize_changed_files(
            self.client.get_change_request_tree(
                GetChangeRequestTreeRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                    from_patchset_id=from_id,
                    to_patchset_id=to_id,
                )
            )
        )

    def _checks_for_head(
        self,
        ref,
        head_patchset,
        *,
        flow_pipeline_id: str | None,
        flow_run_id: str | None,
        enrich_flow: bool = True,
    ) -> list[CheckItem]:
        if not head_patchset or not head_patchset.commit_id:
            return []
        checks: list[CheckItem] = []
        per_page = 100
        page = 1
        seen_pages: set[tuple[str, ...]] = set()
        while True:
            page_checks = normalize_check_items(
                self.client.list_commit_statuses(
                    ListCommitStatusesRequest(
                        organization_id=ref.organization_id,
                        repository_id=ref.repo.repository_id,
                        sha=head_patchset.commit_id,
                        page=page,
                        per_page=per_page,
                    )
                ),
                sha=head_patchset.commit_id,
            )
            signature = tuple(
                sorted(
                    f"{item.status_id}:{item.model_dump_json(exclude_none=True)}"
                    for item in page_checks
                )
            )
            if len(page_checks) >= per_page and signature in seen_pages:
                raise YxLlmError(
                    "commit status pagination did not advance",
                    category="api",
                    command="yx-llm mr checks",
                )
            seen_pages.add(signature)
            checks.extend(page_checks)
            if len(page_checks) < per_page:
                break
            page += 1
        if enrich_flow:
            self._enrich_flow(
                checks,
                organization_id=ref.organization_id,
                flow_pipeline_id=flow_pipeline_id,
                flow_run_id=flow_run_id,
            )
        return checks

    def _enrich_flow(
        self,
        checks: list[CheckItem],
        *,
        organization_id: str,
        flow_pipeline_id: str | None,
        flow_run_id: str | None,
    ) -> None:
        explicit = (flow_pipeline_id, flow_run_id) if flow_pipeline_id and flow_run_id else None
        flow_by_ids: dict[tuple[str, str], FlowRunDetail | None] = {}
        for index, check in enumerate(checks):
            ids = explicit or flow_ids_from_url(check.target_url)
            if not ids:
                continue
            if ids not in flow_by_ids:
                try:
                    flow_by_ids[ids] = normalize_flow_run(
                        self.client.get_pipeline_run(
                            GetPipelineRunRequest(
                                organization_id=organization_id,
                                pipeline_id=ids[0],
                                pipeline_run_id=ids[1],
                            )
                        ),
                        pipeline_id=ids[0],
                        pipeline_run_id=ids[1],
                    )
                except YxLlmError:
                    flow_by_ids[ids] = None
            flow = flow_by_ids[ids]
            if flow is None:
                continue
            checks[index] = check.model_copy(update={"flow": flow})

    def _actions(self, ref) -> list[str]:
        return [
            f"Comment: `yx-llm mr comment {ref.local_id} --repo {quote(ref.repo.display)} "
            "--body '<comment_body>'`",
            f"Start review: `yx-llm mr diff-start {ref.local_id} --repo {quote(ref.repo.display)}`",
            f"Approve: `yx-llm mr review {ref.local_id} --repo {quote(ref.repo.display)} "
            "--opinion PASS --body '<review_summary>'`",
            f"Request changes: `yx-llm mr review {ref.local_id} --repo {quote(ref.repo.display)} "
            "--opinion NOT_PASS --body '<review_summary>'`",
        ]


def _sorted_comments(comments: list[MrComment]) -> list[MrComment]:
    comments = [
        comment.model_copy(update={"children": _sorted_comments(comment.children)})
        for comment in comments
    ]
    return sorted(
        comments,
        key=lambda item: (
            item.comment_time or item.last_edit_time or "",
            item.comment_biz_id,
            item.model_dump_json(exclude_none=True),
        ),
    )


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _flow_enrichment(checks: list[CheckItem], pipeline_id: str | None, run_id: str | None):
    if pipeline_id and run_id:
        return "explicit_ids"
    if any(check.flow is not None for check in checks):
        return "target_url"
    return "none"
