from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from hashlib import sha256

from typer.testing import CliRunner

from yx_llm import cli, config
from yx_llm.api import YunxiaoApiClient
from yx_llm.errors import YxLlmError
from yx_llm.models import GetChangeRequestRequest
from yx_llm.normalization import (
    flow_ids_from_url,
    normalize_changed_files,
    normalize_comments,
    normalize_diff_files,
    right_side_lines,
)
from yx_llm.render import (
    VIEW_SECTIONS,
    render_checks,
    render_comments,
    render_diff_start,
    render_mr_view,
)
from yx_llm.service import YunxiaoService

NESTED_COMMENT_RESPONSE = {
    "data": {
        "comments": [
            {
                "comment_biz_id": "root-comment",
                "comment_type": "GLOBAL_COMMENT",
                "content": "Root comment",
                "comment_time": "2026-07-22T10:00:00+08:00",
                "author": {"username": "root-author"},
                "child_comments_list": [
                    {
                        "comment_biz_id": "child-comment",
                        "root_comment_biz_id": "root-comment",
                        "parent_comment_biz_id": "root-comment",
                        "comment_type": "GLOBAL_COMMENT",
                        "content": "First-level reply",
                        "comment_time": "2026-07-22T10:01:00+08:00",
                        "author": {"username": "child-author"},
                        "child_comments_list": [
                            {
                                "comment_biz_id": "grandchild-comment",
                                "root_comment_biz_id": "root-comment",
                                "parent_comment_biz_id": "child-comment",
                                "comment_type": "GLOBAL_COMMENT",
                                "content": "Second-level reply\n- follow-up detail",
                                "comment_time": "2026-07-22T10:02:00+08:00",
                                "author": {"username": "grandchild-author"},
                            }
                        ],
                    }
                ],
            }
        ]
    }
}
runner = CliRunner()


def test_service_renders_mr_view_snapshot(fixture_json) -> None:
    service = YunxiaoService(client=FakeClient(fixture_json))

    output = service.view("128", repo="platform/order-service", page_size=2, sections=VIEW_SECTIONS)
    text = render_mr_view(output)

    assert "timeline_kind: comments_patchsets_synthetic" in text
    assert "MR state history is not reconstructed from current status." in text
    assert "[commit_status]" in text
    assert "2 more files hidden." in text or "1 more files hidden." in text
    assert "Start review: `yx-llm mr diff-start 128 --repo platform/order-service`" in text


def test_service_snapshot_fetches_each_resource_once(fixture_json) -> None:
    client = FakeClient(fixture_json)
    service = YunxiaoService(client=client)

    output = service.snapshot("128", repo="platform/order-service")

    assert output.version == 1
    assert output.overview.ref.local_id == 128
    assert [patchset.patchset_biz_id for patchset in output.patchsets] == [
        "PS_TARGET_7a10",
        "PS_SOURCE_8d91",
    ]
    assert output.head_patchset is not None
    assert output.head_patchset.patchset_biz_id == "PS_SOURCE_8d91"
    assert output.comments[0].comment_biz_id == "CRMC_9f4a21"
    assert "files" not in output.model_dump(exclude_none=True)
    assert output.checks[0].context == "unit-test"
    assert client.calls == [
        "get_change_request",
        "list_change_request_patchsets",
        "list_merge_request_comments",
        "list_commit_statuses",
        "get_pipeline_run",
    ]


def test_snapshot_digest_is_stable_when_api_arrays_are_reordered(fixture_json) -> None:
    comments = fixture_json("comments.json")
    comment = comments["data"]["comments"][0]
    child = deepcopy(comment["children"][0])
    child["commentBizId"] = "CRMC_second_child"
    comment["children"].append(child)
    second_comment = deepcopy(comment)
    second_comment["commentBizId"] = "CRMC_second_root"
    comments["data"]["comments"].append(second_comment)

    statuses = fixture_json("statuses.json")
    second_status = deepcopy(statuses["data"]["statuses"][0])
    second_status["context"] = "lint"
    statuses["data"]["statuses"].append(second_status)

    class OrderedClient(FakeClient):
        def __init__(self, *, reverse: bool) -> None:
            super().__init__(
                fixture_json,
                comment_response=deepcopy(comments),
                status_response=deepcopy(statuses),
            )
            self.reverse = reverse

        def get_change_request(self, req):
            response = super().get_change_request(req)
            if self.reverse:
                response["data"]["reviewers"].reverse()
            return response

        def list_change_request_patchsets(self, req):
            response = super().list_change_request_patchsets(req)
            source = deepcopy(response["data"]["items"][-1])
            source.update(
                patchSetBizId="PS_SOURCE_latest",
                commitId="latest-source-commit",
                createdAt="2026-05-31T09:45:10+08:00",
            )
            response["data"]["items"].append(source)
            for item in response["data"]["items"]:
                item.pop("version", None)
            if self.reverse:
                response["data"]["items"].reverse()
            return response

        def list_merge_request_comments(self, req):
            response = super().list_merge_request_comments(req)
            if self.reverse:
                response["data"]["comments"].reverse()
                for item in response["data"]["comments"]:
                    item["children"].reverse()
            return response

        def list_commit_statuses(self, req):
            response = super().list_commit_statuses(req)
            if self.reverse:
                response["data"]["statuses"].reverse()
            return response

    payloads = [
        YunxiaoService(client=OrderedClient(reverse=reverse))
        .snapshot("128", repo="platform/order-service")
        .model_dump_json(exclude_none=True)
        for reverse in (False, True)
    ]

    assert sha256(payloads[0].encode()).digest() == sha256(payloads[1].encode()).digest()


def test_snapshot_reuses_flow_run_for_checks_with_same_target(fixture_json) -> None:
    statuses = fixture_json("statuses.json")
    duplicate = statuses["data"]["statuses"][0].copy()
    duplicate["context"] = "lint"
    statuses["data"]["statuses"].append(duplicate)
    client = FakeClient(fixture_json, status_response=statuses)

    output = YunxiaoService(client=client).snapshot("128", repo="platform/order-service")

    assert [item.context for item in output.checks] == ["lint", "unit-test"]
    assert all(item.flow is not None for item in output.checks)
    assert client.calls.count("get_pipeline_run") == 1


def test_snapshot_paginates_commit_statuses_at_api_limit(fixture_json) -> None:
    status = fixture_json("statuses.json")["data"]["statuses"][0]
    first_page = []
    for index in range(100):
        item = status.copy()
        item["context"] = f"check-{index}"
        item.pop("targetUrl")
        first_page.append(item)
    last = status.copy()
    last["context"] = "check-100"
    last.pop("targetUrl")

    class PagedStatusClient(FakeClient):
        def __init__(self) -> None:
            super().__init__(fixture_json)
            self.status_requests: list[tuple[int | None, int | None]] = []

        def list_commit_statuses(self, req):
            self.calls.append("list_commit_statuses")
            self.status_requests.append((req.page, req.per_page))
            statuses = first_page if (req.page or 1) == 1 else [last]
            return {"data": {"statuses": statuses}}

    client = PagedStatusClient()

    output = YunxiaoService(client=client).snapshot("128", repo="platform/order-service")

    assert len(output.checks) == 101
    assert client.status_requests == [(1, 100), (2, 100)]


def test_snapshot_cli_defaults_to_text(fixture_json, monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "build_service",
        lambda command: YunxiaoService(client=FakeClient(fixture_json)),
    )

    result = runner.invoke(
        cli.app,
        ["mr", "snapshot", "128", "--repo", "platform/order-service"],
    )

    assert result.exit_code == 0
    assert result.output.startswith("---\n")
    assert "snapshot_version: 1" in result.output
    assert "head_patchset: PS_SOURCE_8d91" in result.output
    assert "## Current Status" in result.output
    assert "- changed_files: 6" in result.output
    assert "- additions: 148" in result.output
    assert "- deletions: 37" in result.output
    assert "- conflict_check_status: PASS" in result.output
    assert "- bob: PASS at 2026-05-31T09:12:03+08:00" in result.output
    assert "- carol: pending" in result.output
    assert "## Comments" in result.output
    assert "Idempotency key TTL should match the payment callback window." in result.output
    assert "## Changed Files" not in result.output
    assert "## Checks" in result.output
    assert not result.output.lstrip().startswith("{")


def test_snapshot_cli_outputs_json_when_requested(fixture_json, monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "build_service",
        lambda command: YunxiaoService(client=FakeClient(fixture_json)),
    )

    result = runner.invoke(
        cli.app,
        ["mr", "snapshot", "128", "--repo", "platform/order-service", "--json"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["version"] == 1
    assert payload["overview"]["ref"]["local_id"] == 128
    assert payload["head_patchset"]["commit_id"] == ("8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2")
    assert payload["comments"][0]["comment_biz_id"] == "CRMC_9f4a21"
    assert "files" not in payload
    assert payload["checks"][0]["context"] == "unit-test"
    assert "fetched_at" not in result.output


def test_child_comments_list_tree_is_normalized() -> None:
    root = normalize_comments(NESTED_COMMENT_RESPONSE)[0]
    child = root.children[0]
    grandchild = child.children[0]

    assert [root.comment_biz_id, child.comment_biz_id, grandchild.comment_biz_id] == [
        "root-comment",
        "child-comment",
        "grandchild-comment",
    ]
    assert (child.root_comment_biz_id, child.parent_comment_biz_id) == (
        "root-comment",
        "root-comment",
    )
    assert (grandchild.root_comment_biz_id, grandchild.parent_comment_biz_id) == (
        "root-comment",
        "child-comment",
    )


def test_nested_comments_render_hierarchy(fixture_json) -> None:
    service = YunxiaoService(
        client=FakeClient(fixture_json, comment_response=NESTED_COMMENT_RESPONSE)
    )

    text = render_comments(
        service.comments(
            "128",
            repo="platform/order-service",
            comment="grandchild-comment",
        )
    )
    lines = text.splitlines()

    assert "comment: grandchild-comment" in text
    assert "### root-comment" in text
    assert "1. child-comment by child-author" in text
    assert "   1.1. grandchild-comment by grandchild-author" in text
    assert "   First-level reply" in lines
    assert "      Second-level reply" in lines
    assert "      - follow-up detail" in lines


def test_nested_comments_render_as_timeline_events(fixture_json) -> None:
    service = YunxiaoService(
        client=FakeClient(fixture_json, comment_response=NESTED_COMMENT_RESPONSE)
    )

    output = service.view("128", repo="platform/order-service", page_size=2, sections={"timeline"})
    comment_ids = [event.source_id for event in output.timeline.shown if event.source == "comment"]
    text = render_mr_view(output, show={"timeline"})

    assert comment_ids == ["root-comment", "child-comment", "grandchild-comment"]
    for comment_id in comment_ids:
        assert f"comment: {comment_id}" in text
        assert f"--comment {comment_id}`" in text


def test_doctor_reports_cli_context_and_remote_probe(fixture_json, monkeypatch) -> None:
    monkeypatch.setattr(
        config.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, '{"active":true}', ""),
    )
    service = YunxiaoService(client=FakeClient(fixture_json))

    output = service.doctor(repo="org-1/platform/order-service", mr=128)

    assert output.status == "ok"
    assert [probe.name for probe in output.probes] == [
        "yunxiao CLI",
        "active login",
        "repository selector (`org-1/platform/order-service`)",
        "merge request (`128`)",
        "P1 comment update",
        "P1 native checks",
    ]


def test_diff_start_renders_all_right_side_lines(fixture_json) -> None:
    service = YunxiaoService(client=FakeClient(fixture_json))

    output = service.diff_start("128", repo="platform/order-service", path="src/orders/service.py")
    text = render_diff_start(output)

    assert "--line 84" in text
    assert "--patchset PS_SOURCE_8d91" in text
    assert "RIGHT commentable lines: 84, 85, 86, 87, 88, 89, 90, 91, 92" in text
    assert "- RIGHT 92: src/orders/service.py" in text
    assert "## Commentable Lines" in text


def test_diff_start_compares_patchset_commit_ids(fixture_json) -> None:
    client = FakeClient(fixture_json)
    service = YunxiaoService(client=client)

    service.diff_start("128", repo="platform/order-service")

    request = client.compare_requests[0]
    assert (
        request.from_ref,
        request.to_ref,
        request.source_type,
        request.target_type,
    ) == (
        "7a10c0ffee",
        "8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2",
        None,
        None,
    )


def test_diff_start_maps_explicit_patchsets_to_their_commits(fixture_json) -> None:
    client = FakeClient(fixture_json)
    service = YunxiaoService(client=client)

    service.diff_start(
        "128",
        repo="platform/order-service",
        from_patchset="PS_SOURCE_8d91",
        to_patchset="PS_TARGET_7a10",
    )

    request = client.compare_requests[0]
    assert (request.from_ref, request.to_ref) == (
        "8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2",
        "7a10c0ffee",
    )


def test_checks_without_commit_status_still_renders(fixture_json) -> None:
    service = YunxiaoService(client=FakeClient(fixture_json, statuses="empty_statuses.json"))

    output = service.checks("128", repo="platform/order-service")
    text = render_checks(output)

    assert "(no commit status found for head commit)" in text
    assert "This does not mean the pipeline did not run." in text


def test_flow_target_url_parser() -> None:
    assert flow_ids_from_url("https://flow.example.com/pipelines/42/runs/10086") == (
        "42",
        "10086",
    )
    assert flow_ids_from_url("https://flow.example.com/runs?pipelineId=42&runId=10086") == (
        "42",
        "10086",
    )
    assert flow_ids_from_url(None) is None


def test_right_side_lines_from_unified_diff() -> None:
    diff = "@@ -1,2 +10,3 @@\n old\n+new\n more"

    assert right_side_lines(diff) == [10, 11, 12]


def test_diff_commentable_includes_new_side_context_lines() -> None:
    files = normalize_diff_files(
        {
            "diffs": [
                {
                    "newPath": "schedule/clawbot_schedule.py",
                    "diff": "@@ -768,4 +768,4 @@\n before\n-old\n+new\n target\n after",
                }
            ]
        },
        changed_files=[],
        from_patchset_biz_id="base",
        to_patchset_biz_id="head",
    )

    assert files[0].commentable is not None
    assert files[0].commentable.line_numbers == [768, 769, 770, 771]


def test_diff_commentable_fails_closed_on_malformed_hunk() -> None:
    files = normalize_diff_files(
        {
            "diffs": [
                {
                    "newPath": "broken.py",
                    "diff": "@@ -1 +1 @@\n+new\nmalformed",
                }
            ]
        },
        changed_files=[],
        from_patchset_biz_id="base",
        to_patchset_biz_id="head",
    )

    assert files[0].commentable is None


def test_changed_tree_items_are_normalized() -> None:
    files = normalize_changed_files(
        {
            "changedTreeItems": [
                {
                    "newPath": ".env.example",
                    "oldPath": ".env.example",
                    "addLines": 11,
                    "delLines": 0,
                    "newFile": False,
                }
            ],
            "count": 1,
        }
    )

    assert len(files) == 1
    assert files[0].new_path == ".env.example"
    assert files[0].add_lines == 11


def test_service_does_not_reuse_organization_between_requests(fixture_json, monkeypatch) -> None:
    monkeypatch.setattr(
        config.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, '{"active":true}', ""),
    )
    client = FakeClient(fixture_json)
    service = YunxiaoService(client=client)

    service.doctor(repo="org-a/repo", mr=1)
    service.doctor(repo="org-b/repo", mr=2)

    assert client.organizations == ["org-a", "org-b"]


class FakeClient(YunxiaoApiClient):
    def __init__(
        self,
        fixture_json,
        *,
        statuses: str = "statuses.json",
        status_response: dict | None = None,
        comment_response: dict | None = None,
    ) -> None:
        self.fixture_json = fixture_json
        self.statuses = statuses
        self.status_response = status_response
        self.comment_response = comment_response
        self.organizations: list[str] = []
        self.compare_requests: list = []
        self.calls: list[str] = []

    def close(self) -> None:
        pass

    def get_change_request(self, req: GetChangeRequestRequest):
        self.calls.append("get_change_request")
        self.organizations.append(req.organization_id)
        return self.fixture_json("mr_detail.json")

    def list_change_request_patchsets(self, req):
        self.calls.append("list_change_request_patchsets")
        return self.fixture_json("patchsets.json")

    def list_merge_request_comments(self, req):
        self.calls.append("list_merge_request_comments")
        return self.comment_response or self.fixture_json("comments.json")

    def get_change_request_tree(self, req):
        self.calls.append("get_change_request_tree")
        return self.fixture_json("change_tree.json")

    def get_compare(self, req):
        self.compare_requests.append(req)
        return self.fixture_json("compare.json")

    def list_commit_statuses(self, req):
        self.calls.append("list_commit_statuses")
        return self.status_response or self.fixture_json(self.statuses)

    def get_pipeline_run(self, req):
        self.calls.append("get_pipeline_run")
        return self.fixture_json("flow_run.json")

    def native_checks(self, ref, patchset_id):
        raise YxLlmError('unknown command "checks" for "mr"', category="api", command="checks")
