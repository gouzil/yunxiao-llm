from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from .config import auth_headers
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
    YunxiaoConfig,
    dump_request,
)


class YunxiaoApiClient:
    def __init__(
        self,
        config: YunxiaoConfig,
        *,
        client: httpx.Client | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.config = config
        self._owns_client = client is None
        self.client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def codeup_base(self, repository_id: str) -> str:
        org = quote(self.config.organization_id, safe="")
        return f"/oapi/v1/codeup/organizations/{org}/repositories/{repository_id}"

    def flow_base(self) -> str:
        org = quote(self.config.organization_id, safe="")
        return f"/oapi/v1/flow/organizations/{org}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.config.endpoint}{path}"
        last_error: Exception | None = None
        for _ in range(2):
            try:
                response = self.client.request(
                    method,
                    url,
                    params=params,
                    json=json,
                    headers=auth_headers(self.config),
                )
                break
            except httpx.HTTPError as exc:
                last_error = exc
        else:
            raise YxLlmError(
                f"network error while requesting Yunxiao API: {last_error}",
                category="network",
                command="api",
            )
        if response.status_code == 401:
            raise YxLlmError(
                "Yunxiao authentication failed", category="authentication", command="api"
            )
        if response.status_code == 403:
            raise YxLlmError("Yunxiao permission denied", category="permission", command="api")
        if 300 <= response.status_code < 400:
            location = response.headers.get("location")
            suffix = f" redirect location: {location}" if location else ""
            raise YxLlmError(
                f"Yunxiao API returned HTTP {response.status_code}.{suffix}",
                category="api",
                command="api",
            )
        if response.status_code >= 400:
            raise YxLlmError(
                f"Yunxiao API returned HTTP {response.status_code}: {response.text[:300]}",
                category="api",
                command="api",
            )
        if not response.content:
            return {}
        try:
            payload = response.json()
        except ValueError as exc:
            raise YxLlmError(
                f"Yunxiao API returned invalid JSON: {exc}", category="api", command="api"
            ) from exc
        return unwrap_data(payload)

    def get_change_request(self, req: GetChangeRequestRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}"
        return self._request("GET", path)

    def list_change_request_patchsets(self, req: ListChangeRequestPatchSetsRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}/diffs/patches"
        return self._request("GET", path)

    def list_merge_request_comments(self, req: ListMergeRequestCommentsRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}/comments/list"
        body = dump_request(req, exclude={"repository_id", "local_id"})
        return self._request("POST", path, json=body)

    def get_change_request_tree(self, req: GetChangeRequestTreeRequest) -> Any:
        path = (
            f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}/diffs/changeTree"
        )
        params = dump_request(req, exclude={"repository_id", "local_id"})
        return self._request("GET", path, params=params)

    def get_compare(self, req: GetCompareRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/compares"
        params = dump_request(req, exclude={"repository_id"})
        return self._request("GET", path, params=params)

    def list_commit_statuses(self, req: ListCommitStatusesRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/commits/{req.sha}/statuses"
        params = dump_request(req, exclude={"repository_id", "sha"})
        return self._request("GET", path, params=params)

    def create_change_request_comment(self, req: CreateChangeRequestCommentRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}/comments"
        body = dump_request(req, exclude={"repository_id", "local_id"})
        return self._request("POST", path, json=body)

    def review_change_request(self, req: ReviewChangeRequestRequest) -> Any:
        path = f"{self.codeup_base(req.repository_id)}/changeRequests/{req.local_id}/review"
        body = dump_request(req, exclude={"repository_id", "local_id"})
        return self._request("POST", path, json=body)

    def get_pipeline_run(self, req: GetPipelineRunRequest) -> Any:
        path = f"{self.flow_base()}/pipelines/{req.pipeline_id}/runs/{req.pipeline_run_id}"
        return self._request("GET", path)

    def list_pipeline_runs(self, req: ListPipelineRunsRequest) -> Any:
        path = f"{self.flow_base()}/pipelines/{req.pipeline_id}/runs"
        params = dump_request(req, exclude={"pipeline_id"})
        return self._request("GET", path, params=params)


def unwrap_data(payload: Any) -> Any:
    if not isinstance(payload, dict):
        return payload
    for key in ("data", "result", "body"):
        value = payload.get(key)
        if value is not None:
            return value
    return payload
