from __future__ import annotations

import subprocess

import pytest

from evals.replay import MR, Replay, fixture

HEAD = "8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2"
PATCHSET = "PS_SOURCE_8d91"
ROOT = "root-comment"


def native_response(**kwargs):
    return {
        "patchSetBizId": PATCHSET,
        "latest": True,
        "status": "PASS",
        "checkList": [{"taskName": "scan", "required": True, "invalid": False, "state": "PASS"}],
        "commitStatuses": [
            {"sha": HEAD, "context": "unit-test", "required": False, "state": "success"}
        ],
        **kwargs,
    }


def ready_detail():
    detail = fixture("mr_detail.json")
    detail["data"].update(
        status="TO_BE_MERGED", allRequirementsPass=True, conflictCheckStatus="NO_CONFLICT"
    )
    return detail


def test_native_checks_pins_current_patchset_and_combines_same_status() -> None:
    replay = Replay(
        responses={"checks.native": native_response(), "mr_detail.json": ready_detail()}
    )
    result = replay.invoke(["mr", "checks", *MR])
    assert result.exit_code == 0, result.output
    assert "status: ready" in result.stdout
    assert "scan: [PASS]" in result.stdout
    assert "native CI: [success] required=false" in result.stdout
    assert result.stdout.count("unit-test") == 1
    host = next(
        call
        for call in replay.calls
        if call[:3] == ["yunxiao", "mr", "checks"] and "--help" not in call
    )
    assert host[host.index("--patch-set") + 1] == PATCHSET
    assert host[host.index("--organization") + 1] == "platform"
    assert host[host.index("--repo") + 1] == "42"


@pytest.mark.parametrize(
    ("gate_response", "expected"),
    [
        (
            native_response(checkList=[{"required": True, "invalid": False, "state": "FAIL"}]),
            "blocked",
        ),
        (
            native_response(checkList=[{"required": True, "invalid": True, "state": "FAIL"}]),
            "ready",
        ),
        (native_response(checkList=[{"required": True, "state": "PASS"}]), "unknown"),
        (native_response(latest=False), "unknown"),
        (
            native_response(commitStatuses=[{"required": True, "sha": "old", "state": "failed"}]),
            "unknown",
        ),
        (native_response(commitStatuses=None), "unknown"),
        (native_response(checkRuns={"tiledCheckRuns": [{"unknown": "state"}]}), "unknown"),
        (
            native_response(
                checkList=[{"required": True, "invalid": False, "state": "FAIL", "sha": "old"}]
            ),
            "unknown",
        ),
    ],
)
def test_native_conditions_distinguish_stale_unknown_and_invalid(gate_response, expected) -> None:
    replay = Replay(responses={"checks.native": gate_response, "mr_detail.json": ready_detail()})
    result = replay.invoke(["mr", "view", *MR, "--show", "checks"])
    assert result.exit_code == 0, result.output
    assert f"status: {expected}" in result.stdout


def test_legacy_and_real_native_failure_have_distinct_exit_statuses() -> None:
    replay = Replay()
    result = replay.invoke(["mr", "checks", *MR])
    assert result.exit_code == 0
    assert "unsupported_host" in result.stdout
    assert "unit-test" in result.stdout
    replay = Replay(
        responses={"checks.native": subprocess.CompletedProcess([], 1, "", "HTTP 403 forbidden")}
    )
    result = replay.invoke(["mr", "checks", *MR])
    assert result.exit_code == 1
    assert "unavailable" in result.stdout
    assert "Category: permission" in result.stdout
    assert "unit-test" in result.stdout


def test_native_checks_wrong_patchset_fails_with_existing_evidence() -> None:
    replay = Replay(responses={"checks.native": native_response(patchSetBizId="old")})
    result = replay.invoke(["mr", "view", *MR, "--show", "checks"])
    assert result.exit_code == 1
    assert "another patchset" in result.stdout
    assert "unit-test" in result.stdout


def comment_tree(content: str = "previous", *, resolved: bool = False):
    return [
        {
            "commentBizId": ROOT,
            "state": "OPENED",
            "resolved": resolved,
            "content": content,
            "children": [{"commentBizId": "reply", "state": "OPENED", "content": "reply"}],
        }
    ]


def receipt(action, resolved=None):
    return {
        "mergeRequestId": "128",
        "commentId": ROOT,
        "action": action,
        "result": True,
        "resolved": resolved,
    }


def test_edit_uses_stdin_and_validates_read_back() -> None:
    body = " first\n\nlast\n"

    def update(argv, text):
        assert text == body.encode()
        assert argv[-2:] == ["--body-file", "-"]
        return receipt("edit")

    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": update,
            "comments.json": comment_tree(body),
        }
    )
    result = replay.invoke(
        ["mr", "comment-edit", *MR, "--comment", ROOT, "--body-file", "-"], input_text=body
    )
    assert result.exit_code == 0, result.output
    assert "verified: true" in result.stdout
    assert "result: true" in result.stdout
    assert (
        sum(
            call[:3] == ["yunxiao", "mr", "comment-edit"] and "--help" not in call
            for call in replay.calls
        )
        == 1
    )


@pytest.mark.parametrize(
    "options",
    [
        ["--comment", ROOT, "--body", "  \n"],
        ["--comment", ROOT, "--body", "new", "--body-file", "-"],
        ["--comment", "", "--body", "new"],
    ],
)
def test_invalid_edit_arguments_fail_before_host_access(options) -> None:
    replay = Replay()
    result = replay.invoke(["mr", "comment-edit", *MR, *options])
    assert result.exit_code != 0
    assert replay.calls == []


@pytest.mark.parametrize(("action", "resolved"), [("resolve", True), ("unresolve", False)])
def test_discussion_resolution_uses_root_and_read_back(action, resolved) -> None:
    state = {"resolved": not resolved}

    def update(argv, text):
        state["resolved"] = resolved
        return receipt(action, resolved)

    replay = Replay(
        responses={
            "comment-edit.help": True,
            action + "-comment.native": update,
            "comments.json": lambda query, body: comment_tree(resolved=state["resolved"]),
        }
    )
    result = replay.invoke(["mr", action + "-comment", *MR, "--comment", ROOT])
    assert result.exit_code == 0, result.output
    assert f"resolved: {str(resolved).lower()}" in result.stdout
    assert "verified: true" in result.stdout
    assert (
        len([call for call in replay.calls if call[:3] == ["yunxiao", "mr", action + "-comment"]])
        == 1
    )


def test_update_legacy_unsupported_child_and_mismatched_readback() -> None:
    legacy = Replay()
    result = legacy.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert len(legacy.calls) == 1
    replay = Replay(responses={"comment-edit.help": True, "comments.json": comment_tree()})
    result = replay.invoke(["mr", "resolve-comment", *MR, "--comment", "reply"])
    assert result.exit_code != 0
    assert "requires root comment ID" in result.stderr
    assert not any(call[:3] == ["yunxiao", "mr", "resolve-comment"] for call in replay.calls)
    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": receipt("edit"),
            "comments.json": comment_tree("still old"),
        }
    )
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert "acknowledged_unverified" in result.stdout
    assert "still old" in result.stdout
    assert (
        sum(
            call[:3] == ["yunxiao", "mr", "comment-edit"] and "--help" not in call
            for call in replay.calls
        )
        == 1
    )


def test_uncertain_write_is_not_retried() -> None:
    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": subprocess.CompletedProcess([], 1, "", "network timeout"),
        }
    )
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert "outcome unverified" in result.stderr
    assert "mr comments" in result.stderr
    assert len(replay.calls) == 2


def test_http_bad_request_is_a_confirmed_failure() -> None:
    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": subprocess.CompletedProcess(
                [],
                1,
                "",
                "Yunxiao API request failed\n- HTTP status: 400\n- Message: invalid content",
            ),
        }
    )
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert "comment update failed" in result.stderr
    assert "outcome unverified" not in result.stderr
    assert len(replay.calls) == 2


def test_resolve_readback_requires_original_content() -> None:
    state = {"content": "original"}

    def update(argv, text):
        state["content"] = "changed"
        return receipt("resolve", True)

    replay = Replay(
        responses={
            "comment-edit.help": True,
            "resolve-comment.native": update,
            "comments.json": lambda query, body: comment_tree(
                state["content"], resolved=state["content"] == "changed"
            ),
        }
    )
    result = replay.invoke(["mr", "resolve-comment", *MR, "--comment", ROOT])
    assert result.exit_code != 0
    assert "acknowledged_unverified" in result.stdout


@pytest.mark.parametrize(
    ("update_receipt", "message"),
    [
        ({**receipt("edit"), "result": False}, "update rejected"),
        ({**receipt("edit"), "commentId": "other"}, "outcome unverified"),
        ({**receipt("edit"), "resolved": False}, "outcome unverified"),
    ],
)
def test_update_receipt_requires_exact_identity_and_confirmed_fields(
    update_receipt, message
) -> None:
    replay = Replay(responses={"comment-edit.help": True, "comment-edit.native": update_receipt})
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert message in result.stderr
    assert "mr comments" in result.stderr
    assert len(replay.calls) == 2


def test_acknowledged_update_with_incomplete_readback_fails_without_retry() -> None:
    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": receipt("edit"),
            "comments.json": {"data": comment_tree("new"), "complete": False},
        }
    )
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new"])
    assert result.exit_code != 0
    assert "acknowledged_unverified" in result.stdout
    assert "read-back failed" in result.stdout
    assert len(replay.calls) == 3


def test_edit_reports_trimmed_trailing_line_endings_as_unverified() -> None:
    replay = Replay(
        responses={
            "comment-edit.help": True,
            "comment-edit.native": receipt("edit"),
            "comments.json": comment_tree("new"),
        }
    )
    result = replay.invoke(["mr", "comment-edit", *MR, "--comment", ROOT, "--body", "new\n"])
    assert result.exit_code != 0
    assert "lost trailing line endings" in result.stdout
    assert "verified: false" in result.stdout
