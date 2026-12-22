from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from typing import Any

import pytest

from evals.replay import CLOCK, FIXTURES, MR, Replay, fixture


def test_snapshot_v1_matches_baseline_bytes() -> None:
    replay = Replay()
    result = replay.invoke(["mr", "snapshot", *MR, "--json"])
    assert result.exit_code == 0, result.output
    assert result.stdout == (FIXTURES / "snapshot_v1.json").read_text()
    assert len(replay.calls) == 5


def test_mr_detail_link_and_biz_id_from_live_response_shape() -> None:
    detail = fixture("mr_detail.json")
    detail["data"].update(
        webUrl="https://codeup.example.com/platform/order-service",
        detailUrl="https://codeup.example.com/platform/order-service/change/128",
        bizId="MR_BIZ",
        totalCommentCount=1,
    )
    replay = Replay(responses={"mr_detail.json": detail})
    result = replay.invoke(["mr", "view", *MR, "--show", "meta"])
    assert result.exit_code == 0, result.output
    assert "url: https://codeup.example.com/platform/order-service/change/128\n" in result.stdout
    snapshot = replay.invoke(["mr", "snapshot", *MR, "--json"])
    assert snapshot.exit_code == 0, snapshot.output
    assert json.loads(snapshot.stdout)["overview"]["total_comments"] == 1

    replay.responses["comments.json"] = [{"commentBizId": "foreign", "mr_biz_id": "OTHER_MR"}]
    result = replay.invoke(["mr", "view", *MR])
    assert result.exit_code != 0
    assert "belongs to a different MR" in result.stderr


@pytest.mark.parametrize(
    ("section", "count", "evidence"),
    [
        ("description", 1, "Fix duplicate order submission."),
        ("meta", 2, "PS_SOURCE_8d91"),
        ("threads", 2, "CRMC_9f4a21"),
        ("timeline", 3, "CRMC_a8317c"),
        ("files", 2, "## Changed Files"),
        ("actions", 0, "mr diff-start"),
    ],
)
def test_reading_only_fetches_selected_resources(section, count, evidence) -> None:
    replay = Replay()
    result = replay.invoke(["mr", "view", *MR, "--show", section])
    assert result.exit_code == 0, result.output
    assert evidence in result.stdout
    assert len(replay.calls) == count, replay.calls


def test_default_overview_is_bounded_and_preserves_open_threads() -> None:
    comments = fixture("comments.json")
    root = comments["data"]["comments"][0]
    for index in range(12):
        comments["data"]["comments"].append(
            {
                "commentBizId": f"resolved-{index}",
                "state": "OPENED",
                "resolved": True,
                "content": f"Later post {index}",
                "commentTime": f"2026-06-01T01:{index:02}:00Z",
            }
        )
    root["patchsetBizId"] = "PS_OLD"
    root["out_dated"] = True
    detail = fixture("mr_detail.json")
    detail["data"]["description"] = "a" * 2000
    replay = Replay(responses={"comments.json": comments, "mr_detail.json": detail})
    result = replay.invoke(["mr", "view", *MR])
    assert result.exit_code == 0, result.output
    assert len(replay.calls) == 4, replay.calls
    assert "CRMC_9f4a21" in result.stdout
    assert "PS_OLD" in result.stdout
    assert "a" * 801 not in result.stdout
    assert "## Changed Files" not in result.stdout
    assert "fetched_at: " + CLOCK in result.stdout


def test_thread_json_and_batch_include_requested_root_once() -> None:
    replay = Replay()
    result = replay.invoke(["mr", "view", *MR, "--show", "threads", "--json"])
    assert result.exit_code == 0, result.output
    index = json.loads(result.stdout)
    assert index["version"] == 1
    assert index["complete"] is True
    assert index["counts"]["unresolved"] == 1
    assert index["threads"][0]["root_comment_biz_id"] == "CRMC_9f4a21"
    assert index["threads"][0]["reply_count"] == 1

    replay = Replay()
    result = replay.invoke(
        [
            "mr",
            "comments",
            *MR,
            "--comment",
            "CRMC_a8317c",
            "--comment",
            "CRMC_9f4a21",
            "--comment",
            "CRMC_a8317c",
        ]
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.count("### CRMC_9f4a21") == 1
    body = json.loads(replay.calls[0][-1])
    assert body["commentBizIdList"] == ["CRMC_a8317c", "CRMC_9f4a21"]


@pytest.mark.parametrize("show", ["", "invalid", "overview,files"])
def test_invalid_section_fails_before_access(show) -> None:
    replay = Replay()
    result = replay.invoke(["mr", "view", *MR, "--show", show])
    assert result.exit_code != 0
    assert replay.calls == []


def test_threads_statuses_include_unknown_and_exclude_draft_or_deleted_body() -> None:
    roots = [
        {"commentBizId": "open", "state": "OPENED", "resolved": False},
        {"commentBizId": "done", "state": "OPENED", "resolved": True},
        {"commentBizId": "unknown", "state": "OPENED", "resolved": "missing"},
        {"commentBizId": "draft", "state": "DRAFT", "content": "draft-secret"},
        {
            "commentBizId": "deleted",
            "state": "OPENED",
            "is_deleted": True,
            "content": "deleted-secret",
            "children": [{"commentBizId": "orphan-reply", "state": "OPENED", "content": "visible"}],
        },
    ]
    # An arbitrary literal ID is valid; "unknown" is reserved by the legacy normalizer only.
    roots[2]["commentBizId"] = "unknown-state"
    replay = Replay(responses={"comments.json": roots})
    result = replay.invoke(["mr", "view", *MR, "--show", "threads", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["counts"] == {
        "total_roots": 5,
        "unresolved": 1,
        "resolved": 1,
        "unknown": 1,
        "draft": 1,
        "deleted": 1,
    }
    assert {item["root_comment_biz_id"] for item in data["threads"]} == {
        "open",
        "unknown-state",
        "deleted",
    }
    assert "draft-secret" not in result.stdout
    assert "deleted-secret" not in result.stdout
    result = replay.invoke(["mr", "view", *MR, "--show", "threads", "--include-resolved", "--json"])
    assert result.exit_code == 0, result.output
    assert "done" in [item["root_comment_biz_id"] for item in json.loads(result.stdout)["threads"]]


@pytest.mark.parametrize(
    "response",
    [
        {"data": {"absent": []}},
        {"data": [], "hasMore": True},
        {"data": {"comments": []}, "complete": False},
        {"result": True, "body": {"comments": [], "pagination": {"pages": 2}}},
        [{"content": "missing-id"}],
        [{"commentBizId": "id", "children": {"bad": "shape"}}],
        [{"commentBizId": "id", "children": [], "is_truncated": True}],
        [{"commentBizId": "id", "content": "one"}, {"commentBizId": "id", "content": "two"}],
        [{"commentBizId": "a", "children": [{"commentBizId": "b", "rootCommentBizId": "c"}]}],
        [{"commentBizId": "a", "mr_biz_id": "one"}, {"commentBizId": "b", "mr_biz_id": "two"}],
    ],
)
def test_thread_index_rejects_incomplete_or_conflicting_trees(response) -> None:
    replay = Replay(responses={"comments.json": response})
    result = replay.invoke(["mr", "view", *MR, "--show", "threads", "--json"])
    assert result.exit_code != 0
    assert result.stdout == ""


def test_thread_index_accepts_wrapped_snake_case_comments_and_original_location() -> None:
    response = {
        "result": True,
        "body": [
            {
                "comment_biz_id": "root",
                "comment_type": "INLINE_COMMENT",
                "state": "OPENED",
                "resolved": False,
                "filePath": "old.py",
                "line_number": 12,
                "related_patchset": {"patchSetBizId": "PS_OLD"},
                "out_dated": True,
                "location": {
                    "can_located": True,
                    "located_file_path": "new.py",
                    "located_line_number": 20,
                    "located_patch_set_biz_id": "PS_SOURCE_8d91",
                },
                "child_comments_list": [
                    {"comment_biz_id": "published", "state": "OPENED", "content": "visible"},
                    {"comment_biz_id": "draft", "state": "DRAFT", "content": "hidden"},
                    {"comment_biz_id": "unknown", "content": "unknown-state"},
                ],
            }
        ],
    }
    replay = Replay(responses={"comments.json": response})
    result = replay.invoke(["mr", "view", *MR, "--show", "threads", "--json"])
    assert result.exit_code == 0, result.output
    thread = json.loads(result.stdout)["threads"][0]
    assert thread["patchset_biz_id"] == "PS_OLD"
    assert thread["outdated"] is True
    assert thread["file_path"] == "old.py"
    assert thread["line_number"] == 12
    assert thread["location"]["located_file_path"] == "new.py"
    assert thread["location"]["located_patch_set_biz_id"] == "PS_SOURCE_8d91"
    assert thread["reply_count"] == 3
    assert thread["latest"]["comment_biz_id"] == "published"
    assert "unknown-state" not in result.stdout
    assert "hidden" not in result.stdout


def test_duplicate_root_merges_equivalent_children_and_missing_target_fails() -> None:
    replay = Replay(
        responses={
            "comments.json": [
                {"commentBizId": "root", "children": [{"commentBizId": "a", "content": "aaa"}]},
                {"commentBizId": "root", "children": [{"commentBizId": "b", "content": "bbb"}]},
            ]
        }
    )
    result = replay.invoke(["mr", "comments", *MR, "--comment", "b", "--comment", "a"])
    assert result.exit_code == 0, result.output
    assert result.stdout.count("### root") == 1
    assert "aaa" in result.stdout
    assert "bbb" in result.stdout

    result = replay.invoke(["mr", "comments", *MR, "--comment", "b", "--comment", "missing"])
    assert result.exit_code != 0
    assert "missing" in result.stderr
    assert result.stdout == ""


def test_head_unknown_never_reads_target_commit_status() -> None:
    replay = Replay(
        responses={
            "patchsets.json": [
                {
                    "patchSetBizId": "TARGET",
                    "commitId": "target",
                    "relatedMergeItemType": "MERGE_TARGET",
                }
            ]
        }
    )
    result = replay.invoke(["mr", "view", *MR])
    assert result.exit_code == 0, result.output
    assert "source head unknown" in result.stdout
    assert len(replay.calls) == 3


def test_missing_latest_patchset_id_leaves_head_and_file_count_unknown() -> None:
    patches = fixture("patchsets.json")["data"]["items"]
    patches.append({"relatedMergeItemType": "MERGE_SOURCE", "versionNo": 3, "commitId": "new"})
    replay = Replay(responses={"patchsets.json": patches})
    result = replay.invoke(["mr", "view", *MR, "--show", "files"])
    assert result.exit_code == 0, result.output
    assert "source or target patchset unknown" in result.stdout
    assert len(replay.calls) == 1


def test_file_and_diff_expand_commands_keep_the_observed_patchsets() -> None:
    replay = Replay()
    result = replay.invoke(["mr", "view", *MR, "--show", "files"])
    assert result.exit_code == 0, result.output
    version_args = "--from-patchset PS_TARGET_7a10 --to-patchset PS_SOURCE_8d91"
    assert result.stdout.count(version_args) == 2

    patches = fixture("patchsets.json")["data"]["items"]
    patches.append(
        {
            "relatedMergeItemType": "MERGE_SOURCE",
            "versionNo": 3,
            "patchSetBizId": "NEW",
            "commitId": "new",
        }
    )
    replay = Replay(responses={"patchsets.json": patches})
    result = replay.invoke(["mr", "diff-start", *MR, *version_args.split()])
    assert result.exit_code == 0, result.output
    assert "Selected diff version is outdated" in result.stdout
    assert "current_head_patchset: NEW" in result.stdout
    assert version_args in result.stdout


def _event_ids(stdout: str) -> list[str]:
    return [
        line.strip().removeprefix("id: ")
        for line in stdout.splitlines()
        if line.strip().startswith("id: ")
    ]


def test_incremental_timeline_reads_old_discussion_updates_and_boundary() -> None:
    comments: list[dict[str, Any]] = [
        {
            "commentBizId": "old-root",
            "commentTime": "2026-05-30T03:00:00Z",
            "children": [
                {
                    "commentBizId": "edited",
                    "commentTime": "2026-05-30T03:10:00Z",
                    "lastEditTime": CLOCK,
                    "content": "edited body",
                },
                {"commentBizId": "new-reply", "commentTime": "2026-05-31T10:02:00+08:00"},
                {
                    "commentBizId": "resolved",
                    "commentTime": "2026-05-30T05:00:00Z",
                    "last_resolved_status_change_time": "2026-05-31T02:03:00Z",
                },
            ],
        },
        {"commentBizId": "old-unchanged", "commentTime": "2026-05-30T06:00:00Z"},
        {"commentBizId": "at-upper-bound", "commentTime": "2026-05-31T02:04:00Z"},
    ]
    initial = deepcopy(comments[:-1])
    initial[0]["children"] = [initial[0]["children"][0], initial[0]["children"][2]]
    initial[0]["children"][0].pop("lastEditTime")
    initial[0]["children"][0]["content"] = "old body"
    initial[0]["children"][1].pop("last_resolved_status_change_time")
    replay = Replay(responses={"comments.json": initial, "statuses.json": []})
    first = replay.invoke(["mr", "view", *MR, "--show", "threads", "--json"])
    assert first.exit_code == 0
    checkpoint = json.loads(first.stdout)["fetched_at"]
    replay.responses["comments.json"] = comments
    result = replay.invoke(
        ["mr", "view", *MR, "--after", checkpoint, "--before", "2026-05-31T02:04:00Z"]
    )
    assert result.exit_code == 0, result.output
    assert set(_event_ids(result.stdout)) == {
        "comment:old-root",
        "comment:edited",
        "comment:new-reply",
        "comment:resolved",
    }
    assert "edited body" in result.stdout
    assert "activity_at: 2026-05-31T02:03:00Z" in result.stdout

    earlier = replay.invoke(
        ["mr", "view", *MR, "--show", "timeline", "--before", "2026-05-31T02:00:00Z"]
    )
    assert "comment:edited" in _event_ids(earlier.stdout)
    assert "comment:new-reply" not in _event_ids(earlier.stdout)


def test_timeline_paging_is_stable_and_unknown_time_is_counted_once() -> None:
    comments = [
        {"commentBizId": "b", "commentTime": "2026-05-31T11:00:00+08:00"},
        {"commentBizId": "a", "commentTime": "2026-05-31T03:00:00Z"},
        {"commentBizId": "unknown-time"},
    ]
    replay = Replay(responses={"comments.json": comments, "statuses.json": []})
    pages = []
    for page in range(1, 4):
        result = replay.invoke(
            [
                "mr",
                "view",
                *MR,
                "--show",
                "timeline",
                "--timeline-page",
                str(page),
                "--timeline-page-size",
                "2",
            ]
        )
        assert result.exit_code == 0, result.output
        assert "5 selected events" in result.stdout
        pages.append(_event_ids(result.stdout))
    assert pages[1] == ["comment:a", "comment:b"]
    assert pages[2] == ["comment:unknown-time"]
    assert len({identifier for page in pages for identifier in page}) == 5


@pytest.mark.parametrize(
    "options",
    [
        ["--after", "2026-05-31"],
        ["--after", CLOCK, "--before", CLOCK],
        ["--show", "threads", "--timeline-page", "1"],
        ["--show", "overview", "--after", CLOCK],
    ],
)
def test_invalid_timeline_window_does_not_query(options) -> None:
    replay = Replay()
    result = replay.invoke(["mr", "view", *MR, *options])
    assert result.exit_code != 0
    assert replay.calls == []


def test_strict_evaluation_fails_on_budget_or_evidence_regression(monkeypatch) -> None:
    from evals import __main__ as evaluation

    monkeypatch.setenv("COLUMNS", "40")
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert evaluation._legacy_cli() is False
    scenarios = {scenario.name: scenario for scenario in evaluation.cases()}
    monkeypatch.setattr("sys.argv", ["evals", "--strict"])
    over_budget = replace(scenarios["metadata"], api_budget=1)
    monkeypatch.setattr(evaluation, "cases", lambda: [over_budget])
    assert evaluation.main() == 1

    incomplete = replace(scenarios["large-review"], responses={"comments.json": []})
    monkeypatch.setattr(evaluation, "cases", lambda: [incomplete])
    assert evaluation.main() == 1
