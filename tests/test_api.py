from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from typing import Any

import pytest

from yx_llm import config
from yx_llm.api import YunxiaoApiClient
from yx_llm.errors import YxLlmError
from yx_llm.models import (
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


def test_api_client_serializes_query_body_and_unwraps_data(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, '{"data":{"ok":true}}', "")

    monkeypatch.setattr(config.subprocess, "run", run)
    client = YunxiaoApiClient()

    result = client.list_merge_request_comments(
        ListMergeRequestCommentsRequest(
            organization_id="org-1",
            repository_id="7123450",
            local_id=128,
            comment_biz_id_list=["CRMC_1"],
            comment_type="GLOBAL_COMMENT",
        )
    )
    client.get_change_request_tree(
        GetChangeRequestTreeRequest(
            organization_id="org-1",
            repository_id="7123450",
            local_id=128,
            from_patchset_id="PS target",
            to_patchset_id="PS/source",
        )
    )

    assert result == {"ok": True}
    assert calls == [
        [
            "yunxiao",
            "api",
            "POST",
            "/oapi/v1/codeup/organizations/org-1/repositories/"
            "7123450/changeRequests/128/comments/list",
            "--plain",
            "--body",
            '{"commentBizIdList":["CRMC_1"],"commentType":"GLOBAL_COMMENT"}',
        ],
        [
            "yunxiao",
            "api",
            "GET",
            "/oapi/v1/codeup/organizations/org-1/repositories/"
            "7123450/changeRequests/128/diffs/changeTree?"
            "fromPatchSetId=PS+target&toPatchSetId=PS%2Fsource",
            "--plain",
        ],
    ]


def test_create_comment_sends_unresolved_by_default(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "{}", "")

    monkeypatch.setattr(config.subprocess, "run", run)

    YunxiaoApiClient().create_change_request_comment(
        CreateChangeRequestCommentRequest(
            organization_id="org-1",
            repository_id="7123450",
            local_id=128,
            comment_type="INLINE_COMMENT",
            content="needs a fix",
        )
    )

    assert json.loads(calls[0][-1])["resolved"] is False


def test_api_client_resolves_nested_repository_path_to_id(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 1:
            return subprocess.CompletedProcess(
                argv,
                0,
                '[{"id":5460192,"pathWithNamespace":"org-1/cro/api"}]',
                "",
            )
        return subprocess.CompletedProcess(argv, 0, '{"localId":1363}', "")

    monkeypatch.setattr(config.subprocess, "run", run)

    result = YunxiaoApiClient().get_change_request(
        GetChangeRequestRequest(
            organization_id="org-1",
            repository_id="cro%2Fapi",
            local_id=1363,
        )
    )

    assert result == {"localId": 1363}
    assert calls == [
        [
            "yunxiao",
            "api",
            "GET",
            "/oapi/v1/codeup/organizations/org-1/repositories?search=cro%2Fapi&perPage=100",
            "--plain",
        ],
        [
            "yunxiao",
            "api",
            "GET",
            "/oapi/v1/codeup/organizations/org-1/repositories/5460192/changeRequests/1363",
            "--plain",
        ],
    ]


def test_api_client_caches_nested_repository_resolution(monkeypatch) -> None:
    lookup_count = 0

    def run(argv, **kwargs):
        nonlocal lookup_count
        if argv[3].endswith("/repositories?search=cro%2Fapi&perPage=100"):
            lookup_count += 1
            return subprocess.CompletedProcess(
                argv,
                0,
                '[{"id":5460192,"pathWithNamespace":"org-1/cro/api"}]',
                "",
            )
        return subprocess.CompletedProcess(argv, 0, '{"localId":1363}', "")

    monkeypatch.setattr(config.subprocess, "run", run)
    client = YunxiaoApiClient()
    request = GetChangeRequestRequest(
        organization_id="org-1",
        repository_id="cro%2Fapi",
        local_id=1363,
    )

    client.get_change_request(request)
    client.get_change_request(request)

    assert lookup_count == 1


def test_all_api_paths_use_the_current_request_organization(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "{}", "")

    monkeypatch.setattr(config.subprocess, "run", run)
    client = YunxiaoApiClient()

    requests: list[tuple[Callable[[Any], Any], Any]] = [
        (
            client.get_change_request,
            GetChangeRequestRequest(organization_id="org-1", repository_id="repo", local_id=1),
        ),
        (
            client.list_change_request_patchsets,
            ListChangeRequestPatchSetsRequest(
                organization_id="org-2", repository_id="repo", local_id=1
            ),
        ),
        (
            client.list_merge_request_comments,
            ListMergeRequestCommentsRequest(
                organization_id="org-3", repository_id="repo", local_id=1
            ),
        ),
        (
            client.get_change_request_tree,
            GetChangeRequestTreeRequest(
                organization_id="org-4",
                repository_id="repo",
                local_id=1,
                from_patchset_id="from",
                to_patchset_id="to",
            ),
        ),
        (
            client.get_compare,
            GetCompareRequest(
                organization_id="org-5", repository_id="repo", from_ref="a", to_ref="b"
            ),
        ),
        (
            client.list_commit_statuses,
            ListCommitStatusesRequest(organization_id="org-6", repository_id="repo", sha="abc"),
        ),
        (
            client.create_change_request_comment,
            CreateChangeRequestCommentRequest(
                organization_id="org-7",
                repository_id="repo",
                local_id=1,
                comment_type="GLOBAL_COMMENT",
                content="ok",
            ),
        ),
        (
            client.review_change_request,
            ReviewChangeRequestRequest(
                organization_id="org-8",
                repository_id="repo",
                local_id=1,
                review_opinion="PASS",
            ),
        ),
        (
            client.get_pipeline_run,
            GetPipelineRunRequest(
                organization_id="org-9", pipeline_id="pipeline", pipeline_run_id="run"
            ),
        ),
        (
            client.list_pipeline_runs,
            ListPipelineRunsRequest(organization_id="org-10", pipeline_id="pipeline"),
        ),
    ]

    for method, request in requests:
        method(request)

    assert [call[3].split("/organizations/", 1)[1].split("/", 1)[0] for call in calls] == [
        f"org-{index}" for index in range(1, 11)
    ]


@pytest.mark.parametrize(
    ("stderr", "category"),
    [
        ("authentication failed; run yunxiao auth login", "authentication"),
        ("HTTP status: 401; invalid token", "authentication"),
        ("403 permission denied", "permission"),
        ("dial tcp: no such host", "network"),
        ("context deadline exceeded", "network"),
        ("author lookup failed", "api"),
        ("oauth provider unavailable", "api"),
        ("unexpected CLI failure", "api"),
    ],
)
def test_api_client_classifies_cli_error(monkeypatch, stderr: str, category: str) -> None:
    monkeypatch.setattr(
        config.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 1, "", stderr),
    )

    with pytest.raises(YxLlmError) as exc:
        YunxiaoApiClient(command="yx-llm mr comments").list_merge_request_comments(
            ListMergeRequestCommentsRequest(organization_id="org-1", repository_id="r", local_id=1)
        )

    assert exc.value.category == category
    assert exc.value.command == "yx-llm mr comments"
    assert "secret" not in exc.value.message


@pytest.mark.parametrize(
    ("stderr", "secret"),
    [
        ('{"token":"supersecret"}', "supersecret"),
        ('{"x-yunxiao-token":"headersecret"}', "headersecret"),
        ('{"accessToken":"camelsecret"}', "camelsecret"),
        ('{"authorization":"Bearer hidden"}', "hidden"),
        ("access_token=private", "private"),
        ("accessToken=plaincamel", "plaincamel"),
        ("Authorization: Bearer concealed", "concealed"),
    ],
)
def test_api_client_redacts_cli_error(monkeypatch, stderr: str, secret: str) -> None:
    monkeypatch.setattr(
        config.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 1, "", stderr),
    )

    with pytest.raises(YxLlmError) as exc:
        YunxiaoApiClient().list_merge_request_comments(
            ListMergeRequestCommentsRequest(organization_id="org-1", repository_id="r", local_id=1)
        )

    assert secret not in exc.value.message


def test_api_client_encodes_boolean_query_lowercase(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "{}", "")

    monkeypatch.setattr(config.subprocess, "run", run)

    YunxiaoApiClient().get_compare(
        GetCompareRequest(
            organization_id="org-1", repository_id="r", from_ref="a", to_ref="b", straight=True
        )
    )

    assert calls[0][3].endswith("?from=a&to=b&straight=true")


@pytest.mark.parametrize("stdout", ["", "not-json"])
def test_api_client_rejects_empty_or_invalid_json(monkeypatch, stdout: str) -> None:
    monkeypatch.setattr(
        config.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, stdout, ""),
    )

    with pytest.raises(YxLlmError) as exc:
        YunxiaoApiClient().list_merge_request_comments(
            ListMergeRequestCommentsRequest(organization_id="org-1", repository_id="r", local_id=1)
        )

    assert exc.value.category == "api"


def test_change_tree_request_uses_patch_set_query_names() -> None:
    req = GetChangeRequestTreeRequest(
        organization_id="org-1",
        repository_id="r",
        local_id=1,
        from_patchset_id="PS_TARGET",
        to_patchset_id="PS_SOURCE",
    )

    assert dump_request(req, exclude={"organization_id", "repository_id", "local_id"}) == {
        "fromPatchSetId": "PS_TARGET",
        "toPatchSetId": "PS_SOURCE",
    }
