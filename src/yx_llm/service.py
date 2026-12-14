from __future__ import annotations

from datetime import datetime
from typing import Literal

from .api import YunxiaoApiClient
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
    MrDiffStartOutput,
    MrFilesOutput,
    MrReviewCommentOutput,
    MrReviewOutput,
    MrSnapshotOutput,
    MrViewChecks,
    MrViewFiles,
    MrViewFrontmatter,
    MrViewOutput,
    MrViewTimeline,
    ReviewChangeRequestRequest,
)
from .normalization import (
    build_timeline,
    flow_ids_from_url,
    normalize_changed_files,
    normalize_check_items,
    normalize_comments,
    normalize_diff_files,
    normalize_flow_run,
    normalize_overview,
    normalize_patchsets,
    select_base_patchset,
    select_head_patchset,
)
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
        return DoctorOutput(probes=probes, status=status)  # type: ignore[arg-type]

    def view(
        self,
        subject: str,
        *,
        repo: str | None,
        page_size: int,
        flow_pipeline_id: str | None = None,
        flow_run_id: str | None = None,
    ) -> MrViewOutput:
        snapshot = self._snapshot(
            subject,
            repo=repo,
            command="yx-llm mr view",
            flow_pipeline_id=flow_pipeline_id,
            flow_run_id=flow_run_id,
        )
        overview = snapshot.overview
        ref = overview.ref
        patchsets = snapshot.patchsets
        head_patchset = snapshot.head_patchset
        comments = snapshot.comments
        files = self._changed_files(ref, snapshot.base_patchset, head_patchset)
        checks = snapshot.checks
        shown_files = files[:page_size]
        timeline = build_timeline(ref=ref, patchsets=patchsets, comments=comments, checks=checks)
        actions = self._actions(ref)
        return MrViewOutput(
            frontmatter=MrViewFrontmatter(
                mr=ref.local_id,
                repo=ref.repo.display,
                title=overview.title,
                url=overview.web_url,
                state=overview.status,
                source_branch=overview.source_branch,
                target_branch=overview.target_branch,
                author=overview.author.display_name if overview.author else None,
                updated_at=overview.updated_at,
                fetched_at=now_iso(),
                head_commit=head_patchset.commit_id if head_patchset else None,
            ),
            overview=overview,
            timeline=MrViewTimeline(shown=timeline, hidden_count=0),
            files=MrViewFiles(
                total=len(files),
                total_add_lines=sum(file.add_lines for file in files),
                total_del_lines=sum(file.del_lines for file in files),
                shown=shown_files,
                expand_commands=[
                    f"yx-llm mr files {ref.local_id} --repo {ref.repo.display} "
                    "--page 1 --page-size 20",
                    *(
                        [
                            f"yx-llm mr diff-start {ref.local_id} "
                            f"--repo {ref.repo.display} --path {shown_files[0].new_path}"
                        ]
                        if shown_files
                        else []
                    ),
                ],
            ),
            checks=MrViewChecks(
                head_commit=head_patchset.commit_id if head_patchset else None,
                items=checks,
                flow_enrichment=_flow_enrichment(checks, flow_pipeline_id, flow_run_id),
            ),
            actions=actions,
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
        patchsets, base_patchset, head_patchset = self._patchset_context(ref)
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
        comment: str | None = None,
        comment_type: Literal["GLOBAL_COMMENT", "INLINE_COMMENT"] | None = None,
        resolved: bool | None = None,
        state: Literal["OPENED", "DRAFT"] | None = None,
        path: str | None = None,
    ) -> MrCommentsOutput:
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr comments")
        comments = normalize_comments(
            self.client.list_merge_request_comments(
                ListMergeRequestCommentsRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                    comment_biz_id_list=[comment] if comment else [],
                    comment_type=comment_type,
                    resolved=resolved,
                    state=state,
                    file_path=path,
                )
            )
        )
        return MrCommentsOutput(
            ref=ref,
            comments=comments,
            comment_filter=comment,
            fetched_at=now_iso(),
            actions=[
                f"yx-llm mr comment {ref.local_id} --repo {ref.repo.display} "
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
        files = self._changed_files_by_ids(ref, from_id, to_id)
        start = max(page - 1, 0) * page_size
        shown = files[start : start + page_size]
        previous_command = None
        next_command = None
        if page > 1:
            previous_command = (
                f"yx-llm mr files {ref.local_id} --repo {ref.repo.display} "
                f"--page {page - 1} --page-size {page_size}"
            )
        if start + page_size < len(files):
            next_command = (
                f"yx-llm mr files {ref.local_id} --repo {ref.repo.display} "
                f"--page {page + 1} --page-size {page_size}"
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
        from_commit = next(
            (item.commit_id for item in patchsets if item.patchset_biz_id == from_id), None
        )
        to_commit = next(
            (item.commit_id for item in patchsets if item.patchset_biz_id == to_id), None
        )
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
            head_commit=head_patchset.commit_id if head_patchset else None,
            files=diff_files,
            path=path,
            commands=DiffStartCommands(
                focus_file=[
                    f"yx-llm mr diff-start {ref.local_id} --repo {ref.repo.display} "
                    f"--path {file.new_path}"
                    for file in diff_files
                ],
                comment_inline=[
                    "yx-llm mr review-comment "
                    f"{ref.local_id} --repo {ref.repo.display} --path {file.commentable.file_path} "
                    f"--line {file.commentable.line_numbers[0]} "
                    f"--patchset {file.commentable.patchset_biz_id} "
                    f"--from-patchset {file.commentable.from_patchset_biz_id} "
                    f"--to-patchset {file.commentable.to_patchset_biz_id} --body '<comment_body>'"
                    for file in diff_files
                    if file.commentable is not None
                ],
            ),
        )

    def checks(
        self,
        subject: str,
        *,
        repo: str | None,
        flow_pipeline_id: str | None = None,
        flow_run_id: str | None = None,
    ) -> MrChecksOutput:
        ref = resolve_mr_ref(subject, repo=repo, command="yx-llm mr checks")
        _, _, head_patchset = self._patchset_context(ref)
        checks = self._checks_for_head(
            ref,
            head_patchset,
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
            head_commit=head_patchset.commit_id if head_patchset else None,
            items=checks,
            notes=notes,
            fetched_at=now_iso(),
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

    def _patchset_context(self, ref):
        patchsets = normalize_patchsets(
            self.client.list_change_request_patchsets(
                ListChangeRequestPatchSetsRequest(
                    organization_id=ref.organization_id,
                    repository_id=ref.repo.repository_id,
                    local_id=ref.local_id,
                )
            )
        )
        head_patchset = select_head_patchset(patchsets)
        base_patchset = select_base_patchset(patchsets, head_patchset)
        return patchsets, base_patchset, head_patchset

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
    ) -> list[CheckItem]:
        if not head_patchset or not head_patchset.commit_id:
            return []
        checks: list[CheckItem] = []
        per_page = 100
        page = 1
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
            checks.extend(page_checks)
            if len(page_checks) < per_page:
                break
            page += 1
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
            f"Comment: `yx-llm mr comment {ref.local_id} --repo {ref.repo.display} "
            "--body '<comment_body>'`",
            f"Start review: `yx-llm mr diff-start {ref.local_id} --repo {ref.repo.display}`",
            f"Approve: `yx-llm mr review {ref.local_id} --repo {ref.repo.display} "
            "--opinion PASS --body '<review_summary>'`",
            f"Request changes: `yx-llm mr review {ref.local_id} --repo {ref.repo.display} "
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
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _flow_enrichment(checks: list[CheckItem], pipeline_id: str | None, run_id: str | None):
    if pipeline_id and run_id:
        return "explicit_ids"
    if any(check.flow is not None for check in checks):
        return "target_url"
    return "none"
