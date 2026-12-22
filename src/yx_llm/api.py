from __future__ import annotations

import json
import re
from typing import Any, Literal
from urllib.parse import quote, unquote, urlencode

from pydantic import ValidationError

from .config import run_yunxiao
from .errors import YxLlmError
from .models import (
    CreateChangeRequestCommentRequest,
    GetChangeRequestRequest,
    GetChangeRequestTreeRequest,
    GetCompareRequest,
    GetPipelineRunRequest,
    ListChangeRequestPatchSetsRequest,
    ListCommitStatusesRequest,
    ListMergeRequestCommentsRequest,
    ListPipelineRunsRequest,
    NativeChecks,
    NormalizedMrRef,
    ReviewChangeRequestRequest,
    dump_request,
)


class YunxiaoApiClient:
    def __init__(self, *, command: str = "api") -> None:
        self.command = command
        self._repository_ids: dict[tuple[str, str], str] = {}

    def close(self) -> None:
        pass

    def codeup_base(self, organization_id: str, repository_id: str) -> str:
        org = quote(organization_id, safe="")
        repository_id = self._resolve_repository_id(organization_id, repository_id)
        return f"/oapi/v1/codeup/organizations/{org}/repositories/{repository_id}"

    def _resolve_repository_id(self, organization_id: str, repository_id: str) -> str:
        if "%2F" not in repository_id.upper():
            return repository_id
        cache_key = (organization_id, repository_id)
        if cached := self._repository_ids.get(cache_key):
            return cached
        repository_path = unquote(repository_id)
        repositories = self._request(
            "GET",
            f"/oapi/v1/codeup/organizations/{quote(organization_id, safe='')}/repositories",
            params={"search": repository_path, "perPage": 100},
        )
        full_path = f"{organization_id}/{repository_path}"
        if isinstance(repositories, list):
            for repository in repositories:
                if not isinstance(repository, dict):
                    continue
                resolved_id = repository.get("id")
                if repository.get("pathWithNamespace") == full_path and resolved_id is not None:
                    value = str(resolved_id)
                    self._repository_ids[cache_key] = value
                    return value
        raise YxLlmError(
            f"repository `{full_path}` could not be resolved",
            category="selector",
            command=self.command,
        )

    def flow_base(self, organization_id: str) -> str:
        org = quote(organization_id, safe="")
        return f"/oapi/v1/flow/organizations/{org}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        collection: bool = False,
    ) -> Any:
        if params:
            params = {
                key: str(value).lower() if isinstance(value, bool) else value
                for key, value in params.items()
            }
            path = f"{path}?{urlencode(params, doseq=True)}"
        args = ["api", method, path, "--plain"]
        if json_body is not None:
            args.extend(["--body", json.dumps(json_body, separators=(",", ":"))])
        payload = run_yunxiao(args, command=self.command)
        if collection:
            return unwrap_comment_collection(payload, command=self.command)
        return unwrap_data(payload)

    def get_change_request(self, req: GetChangeRequestRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}"
        )
        return self._request("GET", path)

    def _native_mr_args(self, ref: NormalizedMrRef) -> list[str]:
        repository_id = self._resolve_repository_id(ref.organization_id, ref.repo.repository_id)
        return [
            "--organization",
            ref.organization_id,
            "--repo",
            repository_id,
            "--plain",
        ]

    def native_checks(self, ref: NormalizedMrRef, patchset_id: str) -> NativeChecks:
        if not host_has_mr_command("checks", command=self.command, strict=True):
            raise YxLlmError(
                'unknown command "checks" for yunxiao mr; upgrade yunxiao-cli',
                category="configuration",
                command=self.command,
            )
        payload = run_yunxiao(
            [
                "mr",
                "checks",
                str(ref.local_id),
                *self._native_mr_args(ref),
                "--patch-set",
                patchset_id,
                "--json",
                "patchSetBizId,latest,status,itemCount,checkList,checkRuns,"
                "checkStatInfo,commitStatuses,displayType",
            ],
            command=self.command,
        )
        if not isinstance(payload, dict) or not set(payload) & {
            "checkList",
            "checkRuns",
            "checkStatInfo",
            "commitStatuses",
            "status",
        }:
            raise YxLlmError("invalid native CI response", category="api", command=self.command)
        try:
            result = NativeChecks.model_validate(payload, strict=True)
        except ValidationError as exc:
            raise YxLlmError(
                "invalid native CI response fields", category="api", command=self.command
            ) from exc
        if result.patchset_biz_id != patchset_id:
            raise YxLlmError(
                "native CI response refers to another patchset",
                category="api",
                command=self.command,
            )
        return result

    def update_comment(
        self,
        ref: NormalizedMrRef,
        comment_id: str,
        action: Literal["edit", "resolve", "unresolve"],
        *,
        body: str | None = None,
    ) -> Any:
        native_command = {
            "edit": "comment-edit",
            "resolve": "resolve-comment",
            "unresolve": "unresolve-comment",
        }[action]
        argv = [
            "mr",
            native_command,
            str(ref.local_id),
            comment_id,
            *self._native_mr_args(ref),
            "--json",
            "mergeRequestId,commentId,action,result,resolved",
        ]
        if action == "edit":
            argv.extend(["--body-file", "-"])
        return run_yunxiao(argv, command=self.command, input_text=body)

    def list_change_request_patchsets(self, req: ListChangeRequestPatchSetsRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}/diffs/patches"
        )
        return self._request("GET", path)

    def list_merge_request_comments(self, req: ListMergeRequestCommentsRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}/comments/list"
        )
        body = dump_request(req, exclude={"organization_id", "repository_id", "local_id"})
        return self._request("POST", path, json_body=body, collection=True)

    def get_change_request_tree(self, req: GetChangeRequestTreeRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}/diffs/changeTree"
        )
        params = dump_request(req, exclude={"organization_id", "repository_id", "local_id"})
        return self._request("GET", path, params=params)

    def get_compare(self, req: GetCompareRequest) -> Any:
        path = f"{self.codeup_base(req.organization_id, req.repository_id)}/compares"
        params = dump_request(req, exclude={"organization_id", "repository_id"})
        return self._request("GET", path, params=params)

    def list_commit_statuses(self, req: ListCommitStatusesRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}/commits/{req.sha}/statuses"
        )
        params = dump_request(req, exclude={"organization_id", "repository_id", "sha"})
        return self._request("GET", path, params=params)

    def _comment_with_images(self, req: CreateChangeRequestCommentRequest) -> dict[str, Any]:
        if not req.images:
            raise YxLlmError(
                "--image-branch requires --image", category="validation", command=self.command
            )
        if not req.image_branch or not req.image_branch.strip():
            raise YxLlmError(
                "--image requires --image-branch", category="validation", command=self.command
            )
        if req.parent_comment_biz_id is not None or req.root_comment_biz_id is not None:
            raise YxLlmError(
                "--image cannot be used with --reply-to",
                category="validation",
                command=self.command,
            )

        repo = self._resolve_repository_id(req.organization_id, req.repository_id)
        args = [
            "mr",
            "comment",
            str(req.local_id),
            "--plain",
            "--organization",
            req.organization_id,
            "--repo",
            repo,
            "--image-branch",
            req.image_branch,
        ]
        for filename in req.images:
            args.extend(["--image", filename])
        if req.content:
            args.extend(["--body", req.content])
        if req.draft:
            args.append("--draft")
        if req.resolved:
            args.append("--resolved")
        if req.comment_type == "INLINE_COMMENT":
            args.extend(
                [
                    "--file",
                    str(req.file_path),
                    "--line",
                    str(req.line_number),
                    "--patch-set",
                    str(req.patchset_biz_id),
                    "--from-patch-set",
                    str(req.from_patchset_biz_id),
                    "--to-patch-set",
                    str(req.to_patchset_biz_id),
                ]
            )

        # The host prints a receipt only. Never retry a successful write to recover its ID.
        receipt = run_yunxiao(args, command=self.command, parse_json=False, allow_empty=True) or ""
        match = re.search(r"(?m)^- Comment ID:[ \t]*(\S+)", receipt)
        if not match:
            raise YxLlmError(
                "Comment submitted but ID unavailable. Check MR comments before retrying",
                category="api",
                command=self.command,
            )
        return {
            **dump_request(req, exclude={"organization_id", "repository_id", "local_id"}),
            "commentBizId": match[1],
            "state": "DRAFT" if req.draft else "OPENED",
            "resolved": bool(req.resolved),
        }

    def create_change_request_comment(self, req: CreateChangeRequestCommentRequest) -> Any:
        if req.images or req.image_branch is not None:
            return self._comment_with_images(req)
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}/comments"
        )
        body = dump_request(req, exclude={"organization_id", "repository_id", "local_id"})
        body["resolved"] = bool(req.resolved)
        return self._request("POST", path, json_body=body)

    def review_change_request(self, req: ReviewChangeRequestRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}/review"
        )
        body = dump_request(req, exclude={"organization_id", "repository_id", "local_id"})
        return self._request("POST", path, json_body=body)

    def get_pipeline_run(self, req: GetPipelineRunRequest) -> Any:
        path = (
            f"{self.flow_base(req.organization_id)}"
            f"/pipelines/{req.pipeline_id}/runs/{req.pipeline_run_id}"
        )
        return self._request("GET", path)

    def list_pipeline_runs(self, req: ListPipelineRunsRequest) -> Any:
        path = f"{self.flow_base(req.organization_id)}/pipelines/{req.pipeline_id}/runs"
        params = dump_request(req, exclude={"organization_id", "pipeline_id"})
        return self._request("GET", path, params=params)


def unwrap_data(payload: Any) -> Any:
    if not isinstance(payload, dict):
        return payload
    for key in ("data", "result", "body"):
        value = payload.get(key)
        if value is not None:
            return value
    return payload


def missing_host_command(exc: YxLlmError, name: str) -> bool:
    return "unknown command" in exc.message.lower() and name in exc.message


def host_has_mr_command(name: str, *, command: str, strict: bool = False) -> bool:
    try:
        help_text = run_yunxiao(["mr", name, "--help"], command=command, parse_json=False)
    except YxLlmError as exc:
        if strict and not missing_host_command(exc, name):
            raise
        return False
    return isinstance(help_text, str) and f"{name} <mr>" in help_text


def unwrap_comment_collection(payload: Any, *, command: str) -> Any:
    """Validate completeness before discarding comment response envelopes."""
    while isinstance(payload, dict):
        normalized = {
            re.sub(r"[^a-z0-9]", "", key.lower()): value for key, value in payload.items()
        }
        pagination = normalized.get("pagination")
        if isinstance(pagination, dict):
            unwrap_comment_collection(pagination, command=command)
        failure = normalized.get("success") is False or normalized.get("result") is False
        continuation = (
            any(
                str(normalized.get(key, "")).lower() in {"true", "1"}
                for key in (
                    "hasmore",
                    "hasnext",
                    "hasnextpage",
                    "truncated",
                    "istruncated",
                    "incomplete",
                    "partial",
                )
            )
            or any(
                str(normalized.get(key, "")).lower() in {"false", "0"}
                for key in ("complete", "iscomplete")
            )
            or any(
                normalized.get(key) not in (None, "", 0, False, "0")
                for key in ("nextpage", "nextcursor", "nextpagetoken", "nexttoken")
            )
        )
        for key in ("totalpages", "pages", "pagenumber", "currentpage"):
            value = normalized.get(key)
            if value is None:
                continue
            try:
                continuation |= int(value) > 1
            except (ValueError, TypeError):
                continuation = True
        if failure or continuation:
            raise YxLlmError(
                "comment collection failed or is incomplete; refresh the MR comments",
                category="api",
                command=command,
            )
        nested = next(
            (
                payload[key]
                for key in ("data", "result", "body")
                if isinstance(payload.get(key), (dict, list))
            ),
            None,
        )
        if nested is None:
            break
        payload = nested
    return payload
