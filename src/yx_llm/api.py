from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote, unquote, urlencode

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
        return unwrap_data(payload)

    def get_change_request(self, req: GetChangeRequestRequest) -> Any:
        path = (
            f"{self.codeup_base(req.organization_id, req.repository_id)}"
            f"/changeRequests/{req.local_id}"
        )
        return self._request("GET", path)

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
        return self._request("POST", path, json_body=body)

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

    def create_change_request_comment(self, req: CreateChangeRequestCommentRequest) -> Any:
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
