from __future__ import annotations

import subprocess

from yx_llm import config
from yx_llm.api import YunxiaoApiClient
from yx_llm.models import GetChangeRequestRequest
from yx_llm.normalization import first_added_line, flow_ids_from_url, normalize_changed_files
from yx_llm.render import render_checks, render_diff_start, render_mr_view
from yx_llm.service import YunxiaoService


def test_service_renders_mr_view_snapshot(fixture_json) -> None:
    service = YunxiaoService(client=FakeClient(fixture_json))

    output = service.view("128", repo="platform/order-service", page_size=2)
    text = render_mr_view(output)

    assert "timeline_kind: comments_patchsets_synthetic" in text
    assert "MR state history is not reconstructed from current status." in text
    assert "[commit_status]" in text
    assert "2 more files hidden." in text or "1 more files hidden." in text
    assert "Start review: `yx-llm mr diff-start 128 --repo platform/order-service`" in text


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
    ]


def test_diff_start_marks_single_commentable_line(fixture_json) -> None:
    service = YunxiaoService(client=FakeClient(fixture_json))

    output = service.diff_start("128", repo="platform/order-service", path="src/orders/service.py")
    text = render_diff_start(output)

    assert "--line 85" in text
    assert "--patchset PS_SOURCE_8d91" in text
    assert "## Commentable Lines" in text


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


def test_first_added_line_from_unified_diff() -> None:
    diff = "@@ -1,2 +10,3 @@\n old\n+new\n more"

    assert first_added_line(diff) == 11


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
    def __init__(self, fixture_json, *, statuses: str = "statuses.json") -> None:
        self.fixture_json = fixture_json
        self.statuses = statuses
        self.organizations: list[str] = []

    def close(self) -> None:
        pass

    def get_change_request(self, req: GetChangeRequestRequest):
        self.organizations.append(req.organization_id)
        return self.fixture_json("mr_detail.json")

    def list_change_request_patchsets(self, req):
        return self.fixture_json("patchsets.json")

    def list_merge_request_comments(self, req):
        return self.fixture_json("comments.json")

    def get_change_request_tree(self, req):
        return self.fixture_json("change_tree.json")

    def get_compare(self, req):
        return self.fixture_json("compare.json")

    def list_commit_statuses(self, req):
        return self.fixture_json(self.statuses)

    def get_pipeline_run(self, req):
        return self.fixture_json("flow_run.json")
