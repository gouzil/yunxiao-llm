from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Literal, overload

import typer

from .errors import YxLlmError
from .models import DoctorOutput, DoctorProbe
from .render import (
    parse_show,
    render_checks,
    render_comment_output,
    render_comments,
    render_diff_start,
    render_doctor,
    render_error,
    render_files,
    render_mr_view,
    render_review_output,
    render_snapshot,
)
from .service import YunxiaoService

app = typer.Typer(no_args_is_help=True)
mr_app = typer.Typer(no_args_is_help=True)
app.add_typer(mr_app, name="mr")


def build_service(command: str) -> YunxiaoService:
    return YunxiaoService(command=command)


@app.command()
def doctor(
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    mr: Annotated[int | None, typer.Option("--mr")] = None,
) -> None:
    command = "yx-llm doctor"
    service = None
    try:
        service = build_service(command)
        typer.echo(render_doctor(service.doctor(repo=repo, mr=mr)))
    except YxLlmError as exc:
        probe_name = "active login" if exc.category == "authentication" else "yunxiao CLI"
        detail = exc.message
        if exc.next_commands:
            detail += f"; try: {exc.next_commands[0]}"
        typer.echo(
            render_doctor(
                DoctorOutput(
                    probes=[DoctorProbe(name=probe_name, ok=False, detail=detail)],
                    status="unhealthy",
                )
            ),
            err=True,
        )
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def view(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    show: Annotated[str | None, typer.Option("--show")] = None,
    page_size: Annotated[int, typer.Option("--page-size", min=1)] = 20,
    flow_pipeline_id: Annotated[str | None, typer.Option("--flow-pipeline-id")] = None,
    flow_run_id: Annotated[str | None, typer.Option("--flow-run-id")] = None,
) -> None:
    service = None
    command = "yx-llm mr view"
    try:
        service = build_service(command)
        output = service.view(
            subject,
            repo=repo,
            page_size=page_size,
            flow_pipeline_id=flow_pipeline_id,
            flow_run_id=flow_run_id,
        )
        typer.echo(render_mr_view(output, show=parse_show(show)))
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def snapshot(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON instead of text"),
    ] = False,
) -> None:
    service = None
    command = "yx-llm mr snapshot"
    try:
        service = build_service(command)
        output = service.snapshot(subject, repo=repo)
        typer.echo(
            output.model_dump_json(exclude_none=True) if json_output else render_snapshot(output)
        )
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def comments(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    comment: Annotated[str | None, typer.Option("--comment")] = None,
    type_filter: Annotated[
        Literal["GLOBAL_COMMENT", "INLINE_COMMENT", "all"],
        typer.Option("--type"),
    ] = "all",
    resolved: Annotated[str | None, typer.Option("--resolved")] = None,
    state: Annotated[Literal["OPENED", "DRAFT"] | None, typer.Option("--state")] = None,
    path: Annotated[str | None, typer.Option("--path")] = None,
) -> None:
    service = None
    command = "yx-llm mr comments"
    try:
        service = build_service(command)
        output = service.comments(
            subject,
            repo=repo,
            comment=comment,
            comment_type=None if type_filter == "all" else type_filter,
            resolved=_parse_bool(resolved),
            state=state,
            path=path,
        )
        typer.echo(render_comments(output))
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def files(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    page: Annotated[int, typer.Option("--page", min=1)] = 1,
    page_size: Annotated[int, typer.Option("--page-size", min=1)] = 20,
    from_patchset: Annotated[str | None, typer.Option("--from-patchset")] = None,
    to_patchset: Annotated[str | None, typer.Option("--to-patchset")] = None,
) -> None:
    service = None
    command = "yx-llm mr files"
    try:
        service = build_service(command)
        typer.echo(
            render_files(
                service.files(
                    subject,
                    repo=repo,
                    page=page,
                    page_size=page_size,
                    from_patchset=from_patchset,
                    to_patchset=to_patchset,
                )
            )
        )
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command("diff-start")
def diff_start(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    path: Annotated[str | None, typer.Option("--path")] = None,
    hunks: Annotated[str | None, typer.Option("--hunks")] = None,
    context_lines: Annotated[int, typer.Option("--context-lines", min=0)] = 3,
    from_patchset: Annotated[str | None, typer.Option("--from-patchset")] = None,
    to_patchset: Annotated[str | None, typer.Option("--to-patchset")] = None,
) -> None:
    service = None
    command = "yx-llm mr diff-start"
    try:
        service = build_service(command)
        typer.echo(
            render_diff_start(
                service.diff_start(
                    subject,
                    repo=repo,
                    path=path,
                    hunks=hunks,
                    context_lines=context_lines,
                    from_patchset=from_patchset,
                    to_patchset=to_patchset,
                )
            )
        )
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def checks(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    flow_pipeline_id: Annotated[str | None, typer.Option("--flow-pipeline-id")] = None,
    flow_run_id: Annotated[str | None, typer.Option("--flow-run-id")] = None,
) -> None:
    service = None
    command = "yx-llm mr checks"
    try:
        service = build_service(command)
        typer.echo(
            render_checks(
                service.checks(
                    subject,
                    repo=repo,
                    flow_pipeline_id=flow_pipeline_id,
                    flow_run_id=flow_run_id,
                )
            )
        )
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


ImagePaths = Annotated[
    list[str] | None,
    typer.Option("--image", help="Local image to append (repeatable, requires --image-branch)"),
]
ImageBranch = Annotated[
    str | None,
    typer.Option("--image-branch", help="Existing branch for image commits, even for drafts"),
]


@mr_app.command()
def comment(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    body: Annotated[str | None, typer.Option("--body")] = None,
    body_file: Annotated[str | None, typer.Option("--body-file")] = None,
    reply_to: Annotated[str | None, typer.Option("--reply-to")] = None,
    image: ImagePaths = None,
    image_branch: ImageBranch = None,
    draft: Annotated[bool, typer.Option("--draft")] = False,
    resolved: Annotated[str | None, typer.Option("--resolved")] = None,
) -> None:
    service = None
    command = "yx-llm mr comment"
    try:
        service = build_service(command)
        output = service.comment(
            subject,
            repo=repo,
            body=_read_body(body=body, body_file=body_file, command=command, optional=True) or "",
            images=image,
            image_branch=image_branch,
            reply_to=reply_to,
            draft=draft,
            resolved=_parse_bool(resolved),
        )
        typer.echo(render_comment_output(output))
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command("review-comment")
def review_comment(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    path: Annotated[str, typer.Option("--path")],
    line: Annotated[int, typer.Option("--line", min=1)],
    patchset: Annotated[str, typer.Option("--patchset")],
    from_patchset: Annotated[str, typer.Option("--from-patchset")],
    to_patchset: Annotated[str, typer.Option("--to-patchset")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    body: Annotated[str | None, typer.Option("--body")] = None,
    body_file: Annotated[str | None, typer.Option("--body-file")] = None,
    image: ImagePaths = None,
    image_branch: ImageBranch = None,
    draft: Annotated[bool, typer.Option("--draft")] = False,
    resolved: Annotated[str | None, typer.Option("--resolved")] = None,
) -> None:
    service = None
    command = "yx-llm mr review-comment"
    try:
        service = build_service(command)
        output = service.review_comment(
            subject,
            repo=repo,
            path=path,
            line=line,
            patchset=patchset,
            from_patchset=from_patchset,
            to_patchset=to_patchset,
            body=_read_body(body=body, body_file=body_file, command=command, optional=True) or "",
            images=image,
            image_branch=image_branch,
            draft=draft,
            resolved=_parse_bool(resolved),
        )
        typer.echo(render_comment_output(output))
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@mr_app.command()
def review(
    subject: Annotated[str, typer.Argument(help="MR local ID or Codeup MR URL")],
    opinion: Annotated[Literal["PASS", "NOT_PASS"], typer.Option("--opinion")],
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    body: Annotated[str | None, typer.Option("--body")] = None,
    body_file: Annotated[str | None, typer.Option("--body-file")] = None,
    submit_draft_comment: Annotated[
        list[str] | None, typer.Option("--submit-draft-comment")
    ] = None,
) -> None:
    service = None
    command = "yx-llm mr review"
    try:
        service = build_service(command)
        output = service.review(
            subject,
            repo=repo,
            opinion=opinion,
            body=_read_body(body=body, body_file=body_file, command=command, optional=True),
            submit_draft_comment_ids=submit_draft_comment or [],
        )
        typer.echo(render_review_output(output))
    except YxLlmError as exc:
        typer.echo(render_error(exc.to_command_error()), err=True)
        raise typer.Exit(1) from exc
    finally:
        if service:
            service.close()


@overload
def _read_body(
    *,
    body: str | None,
    body_file: str | None,
    command: str,
    optional: Literal[False] = False,
) -> str: ...


@overload
def _read_body(
    *,
    body: str | None,
    body_file: str | None,
    command: str,
    optional: Literal[True],
) -> str | None: ...


def _read_body(
    *,
    body: str | None,
    body_file: str | None,
    command: str,
    optional: bool = False,
) -> str | None:
    if body and body_file:
        raise YxLlmError(
            "use either --body or --body-file, not both",
            category="validation",
            command=command,
        )
    if body_file == "-":
        value = sys.stdin.read()
    elif body_file:
        value = Path(body_file).read_text()
    else:
        value = body
    if optional and value is None:
        return None
    if value is None or not value.strip():
        raise YxLlmError("body cannot be empty", category="validation", command=command)
    return value


def _parse_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    lowered = value.lower()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    raise YxLlmError(
        "--resolved must be true or false",
        category="validation",
        command="yx-llm",
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
