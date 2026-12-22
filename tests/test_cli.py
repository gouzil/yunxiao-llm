from __future__ import annotations

import subprocess

from typer.testing import CliRunner

from yx_llm import cli, config
from yx_llm.models import (
    MrComment,
    MrCommentOutput,
    MrReviewOutput,
    NormalizedMrRef,
    NormalizedRepo,
)

runner = CliRunner()


def test_doctor_missing_yunxiao_cli_outputs_install_hint(monkeypatch) -> None:
    def missing(argv, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(config.subprocess, "run", missing)

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 1
    assert "gouzil/yunxiao-cli" in result.output
    assert "yunxiao CLI: failed" in result.output
    assert "status: unhealthy" in result.output
    assert "YUNXIAO_TOKEN" not in result.output


def test_build_service_does_not_preload_auth_or_config(monkeypatch) -> None:
    def unexpected(argv, **kwargs):
        raise AssertionError(f"unexpected yunxiao call: {argv}")

    monkeypatch.setattr(config.subprocess, "run", unexpected)

    service = cli.build_service("yx-llm mr view")

    assert service is not None


def test_doctor_checks_login_without_default_context(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, '{"active":true}', "")

    monkeypatch.setattr(config.subprocess, "run", run)

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 0
    assert calls == [
        ["yunxiao", "auth", "status", "--json", "active"],
        ["yunxiao", "mr", "comment-edit", "--help"],
        ["yunxiao", "mr", "checks", "--help"],
    ]
    assert "active login: ok" in result.output
    assert "endpoint" not in result.output
    assert "organization_id" not in result.output
    assert "default_repo" not in result.output


def test_doctor_probes_explicit_repository_and_mr(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[1:3] == ["auth", "status"]:
            output = '{"active":true}'
        elif argv[3].endswith("?search=platform%2Forder-service&perPage=100"):
            output = '[{"id":7123450,"pathWithNamespace":"org-1/platform/order-service"}]'
        else:
            output = "{}"
        return subprocess.CompletedProcess(argv, 0, output, "")

    monkeypatch.setattr(config.subprocess, "run", run)

    result = runner.invoke(
        cli.app,
        ["doctor", "--repo", "org-1/platform/order-service", "--mr", "128"],
    )

    assert result.exit_code == 0
    assert calls[1][3] == (
        "/oapi/v1/codeup/organizations/org-1/repositories?"
        "search=platform%2Forder-service&perPage=100"
    )
    assert calls[2][3] == (
        "/oapi/v1/codeup/organizations/org-1/repositories/7123450/changeRequests/128"
    )
    assert "merge request (`128`): ok" in result.output


def test_comment_command_success(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        ["mr", "comment", "128", "--repo", "platform/order-service", "--body", "looks good"],
    )

    assert result.exit_code == 0
    assert "action: create_global_comment" in result.output
    assert "comment: CRMC_new" in result.output
    assert fake.closed


def test_comment_empty_body_fails_before_write(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        ["mr", "comment", "128", "--repo", "platform/order-service", "--body", "   "],
    )

    assert result.exit_code == 1
    assert "body cannot be empty" in result.output
    assert not fake.wrote


def test_review_command_success(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        [
            "mr",
            "review",
            "128",
            "--repo",
            "platform/order-service",
            "--opinion",
            "PASS",
            "--body",
            "approved",
        ],
    )

    assert result.exit_code == 0
    assert "review_opinion: PASS" in result.output


class FakeService:
    def __init__(self) -> None:
        self.closed = False
        self.wrote = False
        self.ref = NormalizedMrRef(
            local_id=128,
            repo=NormalizedRepo(
                repository_id="platform%2Forder-service",
                display="platform/order-service",
                source="path",
            ),
            organization_id="org-1",
        )

    def close(self) -> None:
        self.closed = True

    def comment(self, *args, **kwargs):
        self.wrote = True
        return MrCommentOutput(
            ref=self.ref,
            action="create_global_comment",
            comment=MrComment(
                comment_biz_id="CRMC_new",
                comment_type="GLOBAL_COMMENT",
                content="looks good",
                state="OPENED",
                resolved=False,
            ),
        )

    def review(self, *args, **kwargs):
        self.wrote = True
        return MrReviewOutput(ref=self.ref, review_opinion=kwargs["opinion"], result=True)


def test_image_only_comment_resolves_repo_and_keeps_order(monkeypatch) -> None:
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[1] == "api":
            return subprocess.CompletedProcess(
                argv, 0, '[{"id":42,"pathWithNamespace":"org/team/repo"}]', ""
            )
        return subprocess.CompletedProcess(
            argv, 0, "✓ Commented on merge request !3\n- Comment ID: CRMC_3", ""
        )

    monkeypatch.setattr(config.subprocess, "run", run)
    result = runner.invoke(
        cli.app,
        [
            "mr",
            "comment",
            "https://codeup.aliyun.com/org/team/repo/change/3",
            "--image-branch",
            "assets",
            "--image",
            "a,b.png",
            "--image",
            "b c.svg",
        ],
    )
    assert result.exit_code == 0
    assert "comment: CRMC_3" in result.output
    assert len(calls) == 2
    assert calls[1] == [
        "yunxiao",
        "mr",
        "comment",
        "3",
        "--plain",
        "--organization",
        "org",
        "--repo",
        "42",
        "--image-branch",
        "assets",
        "--image",
        "a,b.png",
        "--image",
        "b c.svg",
    ]


def test_inline_image_comment_with_body_file(monkeypatch) -> None:
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "- Comment ID: id", "")

    monkeypatch.setattr(config.subprocess, "run", run)
    result = runner.invoke(
        cli.app,
        [
            "mr",
            "review-comment",
            "3",
            "--repo",
            "org/42",
            "--image",
            "x.png",
            "--image-branch",
            "assets",
            "--draft",
            "--resolved",
            "true",
            "--body-file",
            "-",
            "--path",
            "a.py",
            "--line",
            "9",
            "--patchset",
            "s",
            "--from-patchset",
            "t",
            "--to-patchset",
            "s",
        ],
        input="my note",
    )
    assert result.exit_code == 0
    assert "path: a.py\nline: 9\npatchset: s\nstate: DRAFT\nresolved: true" in result.output
    assert calls[0][9:] == [
        "--image-branch",
        "assets",
        "--image",
        "x.png",
        "--body",
        "my note",
        "--draft",
        "--resolved",
        "--file",
        "a.py",
        "--line",
        "9",
        "--patch-set",
        "s",
        "--from-patch-set",
        "t",
        "--to-patch-set",
        "s",
    ]


def test_invalid_image_options_never_call_host(monkeypatch) -> None:
    def unexpected(*args, **kwargs):
        raise AssertionError

    monkeypatch.setattr(config.subprocess, "run", unexpected)
    for flags, message in [
        (["--image", "x"], "--image requires --image-branch"),
        (["--image-branch", "assets"], "--image-branch requires --image"),
        (
            ["--image", "x", "--image-branch", "assets", "--reply-to", "id"],
            "cannot be used with --reply-to",
        ),
    ]:
        result = runner.invoke(cli.app, ["mr", "comment", "3", "--repo", "org/42", *flags])
        assert result.exit_code == 1
        assert message in result.output


def test_image_comment_preserves_partial_upload_links(monkeypatch) -> None:
    links = [f"Image already committed: https://example.org/{'x' * 170}/{i}" for i in range(2)]

    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, "", "\n".join([*links, "403 token=secret"]))

    monkeypatch.setattr(config.subprocess, "run", run)
    result = runner.invoke(
        cli.app,
        [
            "mr",
            "comment",
            "3",
            "--repo",
            "org/42",
            "--image",
            "x",
            "--image",
            "y",
            "--image-branch",
            "assets",
        ],
    )
    assert result.exit_code == 1
    assert all(link in result.output for link in links)
    assert "403" in result.output
    assert "secret" not in result.output


def test_image_comment_missing_receipt_id_does_not_retry(monkeypatch) -> None:
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "Commented", "")

    monkeypatch.setattr(config.subprocess, "run", run)
    args = ["mr", "comment", "3", "--repo", "org/42", "--image", "x", "--image-branch", "assets"]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 1
    assert "Check MR comments before retrying" in result.output
    assert len(calls) == 1
