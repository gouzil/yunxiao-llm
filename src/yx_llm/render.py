from __future__ import annotations

import platform
from collections.abc import Iterable

from . import __version__
from .models import (
    ChangedFile,
    CheckItem,
    CommandError,
    DoctorOutput,
    MrChecksOutput,
    MrComment,
    MrCommentOutput,
    MrCommentsOutput,
    MrDiffStartOutput,
    MrFilesOutput,
    MrReviewCommentOutput,
    MrReviewOutput,
    MrSnapshotOutput,
    MrViewOutput,
)


def render_error(error: CommandError) -> str:
    lines = [
        f"error: {error.error}.",
        f"Category: {error.category}",
        f"Command: {error.command}",
    ]
    if error.target:
        target = error.target.model_dump(exclude_none=True)
        if target:
            lines.append("Target: " + ", ".join(f"{key}={value}" for key, value in target.items()))
    if error.next_commands:
        lines.extend(["", "Try next:"])
        lines.extend(f"- {command}" for command in error.next_commands)
    return "\n".join(lines)


def render_doctor(output: DoctorOutput) -> str:
    lines = [
        "## Entrypoint",
        "- command: yx-llm",
        "- package: yx_llm",
        f"- version: {__version__}",
        f"- python: {platform.python_version()}",
        "",
        "## Runtime",
        "- authentication: yunxiao CLI",
        "",
        "## Probes",
    ]
    lines.extend(
        f"- {probe.name}: {'ok' if probe.ok else 'failed'}"
        + (f" ({probe.detail})" if probe.detail else "")
        for probe in output.probes
    )
    lines.extend(["", "## Summary", f"status: {output.status}"])
    return "\n".join(lines)


def render_mr_view(output: MrViewOutput, *, show: set[str] | None = None) -> str:
    sections = show or {"meta", "description", "timeline", "files", "checks", "actions"}
    lines = _frontmatter(
        {
            "mr": output.frontmatter.mr,
            "repo": output.frontmatter.repo,
            "title": output.frontmatter.title,
            "url": output.frontmatter.url,
            "state": output.frontmatter.state,
            "source_branch": output.frontmatter.source_branch,
            "target_branch": output.frontmatter.target_branch,
            "author": output.frontmatter.author,
            "updated_at": output.frontmatter.updated_at,
            "fetched_at": output.frontmatter.fetched_at,
            "timeline_kind": output.frontmatter.timeline_kind,
            "head_commit": output.frontmatter.head_commit,
        }
    )
    if "description" in sections:
        lines.extend(["", "## Description", output.overview.description or "(empty)"])
    if "meta" in sections:
        lines.extend(
            [
                "",
                "## Current Status",
                f"- state: {output.overview.status}",
                f"- author: {_author(output.overview.author)}",
                f"- source: {output.overview.source_branch or '(unknown)'}",
                f"- target: {output.overview.target_branch or '(unknown)'}",
                f"- changed_files: {_none(output.overview.changed_files)}",
                f"- additions: {_none(output.overview.total_add_lines)}",
                f"- deletions: {_none(output.overview.total_del_lines)}",
                f"- conflict_check_status: {_none(output.overview.conflict_check_status)}",
                "- reviewers:",
            ]
        )
        if output.overview.reviewers:
            for reviewer in output.overview.reviewers:
                status = reviewer.review_opinion_status or "pending"
                suffix = f" at {reviewer.review_time}" if reviewer.review_time else ""
                lines.append(f"  - {reviewer.display_name}: {status}{suffix}")
        else:
            lines.append("  - (none)")
    if "timeline" in sections:
        lines.extend(["", "## Timeline"])
        if output.timeline.shown:
            for event in output.timeline.shown:
                timestamp = f" {event.timestamp}" if event.timestamp else ""
                lines.append(f"{event.index}. [{event.source}]{timestamp} {event.summary}")
                if event.source == "comment":
                    lines.append(f"   comment: {event.source_id}")
                if event.expand_command:
                    lines.append(f"   expand: `{event.expand_command}`")
        else:
            lines.append("(no comments, patchsets, or commit statuses found)")
        lines.extend(
            [
                "",
                "Timeline is synthetic and includes only comments, patchsets, and commit statuses.",
                "MR state history is not reconstructed from current status.",
            ]
        )
    if "files" in sections:
        lines.extend(["", "## Changed Files"])
        lines.extend(_render_file_list(output.files.shown))
        hidden = (output.files.total or 0) - len(output.files.shown)
        if hidden > 0:
            lines.append(f"{hidden} more files hidden.")
        if output.files.expand_commands:
            lines.extend(["", "Expand:"])
            lines.extend(f"- `{command}`" for command in output.files.expand_commands)
    if "checks" in sections:
        lines.extend(["", "## Checks"])
        lines.append(f"Head commit: {output.checks.head_commit or '(unknown)'}")
        lines.extend(_render_checks(output.checks.items))
    if "actions" in sections:
        lines.extend(["", "## Actions"])
        lines.extend(f"- {action}" for action in output.actions)
    return "\n".join(lines)


def render_snapshot(output: MrSnapshotOutput) -> str:
    overview = output.overview
    lines = _frontmatter(
        {
            "snapshot_version": output.version,
            "mr": overview.ref.local_id,
            "repo": overview.ref.repo.display,
            "title": overview.title,
            "url": overview.web_url,
            "state": overview.status,
            "source_branch": overview.source_branch,
            "target_branch": overview.target_branch,
            "author": _author(overview.author),
            "created_at": overview.created_at,
            "updated_at": overview.updated_at,
            "head_patchset": (
                output.head_patchset.patchset_biz_id if output.head_patchset else None
            ),
            "head_commit": output.head_patchset.commit_id if output.head_patchset else None,
        }
    )
    lines.extend(["", "## Description", overview.description or "(empty)"])
    lines.extend(
        [
            "",
            "## Current Status",
            f"- changed_files: {_none(overview.changed_files)}",
            f"- additions: {_none(overview.total_add_lines)}",
            f"- deletions: {_none(overview.total_del_lines)}",
            f"- comments: {_none(overview.total_comments)}",
            f"- unresolved_comments: {_none(overview.unresolved_comments)}",
            f"- conflict_check_status: {_none(overview.conflict_check_status)}",
            f"- ahead: {_none(overview.ahead)}",
            f"- behind: {_none(overview.behind)}",
            "- reviewers:",
        ]
    )
    if overview.reviewers:
        for reviewer in overview.reviewers:
            status = reviewer.review_opinion_status or "pending"
            suffix = f" at {reviewer.review_time}" if reviewer.review_time else ""
            lines.append(f"  - {reviewer.display_name}: {status}{suffix}")
    else:
        lines.append("  - (none)")
    lines.extend(["", "## Patchsets"])
    if output.patchsets:
        lines.extend(
            f"- {item.patchset_biz_id}: {item.related_merge_item_type or '(unknown)'} "
            f"{item.commit_id or '(unknown)'}"
            for item in output.patchsets
        )
    else:
        lines.append("(no patchsets found)")
    lines.extend(["", "## Comments"])
    if output.comments:
        for comment in output.comments:
            lines.extend(_render_comment(comment))
    else:
        lines.append("(no comments found)")
    lines.extend(["", "## Changed Files"])
    lines.extend(_render_file_list(output.files, verbose=True))
    lines.extend(["", "## Checks"])
    lines.extend(_render_checks(output.checks, include_sha=True))
    return "\n".join(lines)


def render_comments(output: MrCommentsOutput) -> str:
    lines = _frontmatter(
        {
            "mr": output.ref.local_id,
            "repo": output.ref.repo.display,
            "comment": output.comment_filter,
            "fetched_at": output.fetched_at,
        }
    )
    lines.extend(["", "## Comments"])
    if not output.comments:
        lines.append("(no comments found)")
    for comment in output.comments:
        lines.extend(_render_comment(comment))
    lines.extend(["", "## Actions"])
    lines.extend(f"- `{action}`" for action in output.actions)
    return "\n".join(lines)


def render_files(output: MrFilesOutput) -> str:
    lines = _frontmatter(
        {
            "mr": output.ref.local_id,
            "repo": output.ref.repo.display,
            "from_patchset": output.from_patchset_biz_id,
            "to_patchset": output.to_patchset_biz_id,
            "page": output.page,
            "page_size": output.page_size,
            "total_files": output.total_files,
        }
    )
    lines.extend(["", "## Changed Files"])
    lines.extend(_render_file_list(output.files, verbose=True))
    lines.extend(["", "## Pagination"])
    if output.previous_command:
        lines.append(f"- previous: `{output.previous_command}`")
    if output.next_command:
        lines.append(f"- next: `{output.next_command}`")
    if not output.previous_command and not output.next_command:
        lines.append("- no more pages")
    return "\n".join(lines)


def render_diff_start(output: MrDiffStartOutput) -> str:
    lines = _frontmatter(
        {
            "mr": output.ref.local_id,
            "repo": output.ref.repo.display,
            "path": output.path,
            "from_patchset": output.from_patchset_biz_id,
            "to_patchset": output.to_patchset_biz_id,
            "head_commit": output.head_commit,
        }
    )
    lines.extend(["", "## Changed Files"])
    lines.extend(_render_file_list(output.files))
    lines.extend(["", "## Diff Hunks"])
    if not output.files:
        lines.append("(no diff files found)")
    for index, file in enumerate(output.files, start=1):
        lines.append(f"### {file.new_path} hunk {index}")
        if file.commentable:
            numbers = ", ".join(str(line) for line in file.commentable.line_numbers)
            lines.append(f"RIGHT commentable lines: {numbers}")
        if file.diff:
            lines.extend(["", "```diff", file.diff.rstrip(), "```"])
        else:
            lines.append("(diff body not returned by API)")
    lines.extend(["", "## Commentable Lines"])
    commentables = [file.commentable for file in output.files if file.commentable]
    if commentables:
        for item in commentables:
            lines.extend(f"- RIGHT {line}: {item.file_path}" for line in item.line_numbers)
    else:
        lines.append("- no verified commentable lines found")
    lines.extend(["", "## Actions"])
    lines.extend(f"- `{command}`" for command in output.commands.comment_inline)
    lines.extend(f"- `{command}`" for command in output.commands.focus_file)
    if not output.commands.comment_inline:
        lines.append(
            "- Inline comments require a single verified line and patchset identifiers "
            "from diff-start."
        )
    return "\n".join(lines)


def render_checks(output: MrChecksOutput) -> str:
    lines = _frontmatter(
        {
            "mr": output.ref.local_id,
            "repo": output.ref.repo.display,
            "head_commit": output.head_commit,
            "fetched_at": output.fetched_at,
        }
    )
    lines.extend(["", "## Checks"])
    if output.items:
        lines.extend(_render_checks(output.items, include_sha=True))
    else:
        lines.append("(no commit status found for head commit)")
    lines.extend(["", "## Notes"])
    lines.extend(f"- {note}" for note in output.notes)
    return "\n".join(lines)


def render_comment_output(output: MrCommentOutput | MrReviewCommentOutput) -> str:
    comment = output.comment
    lines = [
        f"action: {output.action}",
        f"mr: {output.ref.local_id}",
        f"repo: {output.ref.repo.display}",
        f"comment: {comment.comment_biz_id}",
    ]
    if comment.file_path:
        lines.append(f"path: {comment.file_path}")
    if comment.line_number:
        lines.append(f"line: {comment.line_number}")
    if comment.patchset_biz_id:
        lines.append(f"patchset: {comment.patchset_biz_id}")
    lines.extend(
        [
            f"state: {comment.state or '(unknown)'}",
            f"resolved: {_bool(comment.resolved)}",
            "",
            "Next:",
            "- view comment: `yx-llm mr comments "
            f"{output.ref.local_id} --repo {output.ref.repo.display} "
            f"--comment {comment.comment_biz_id}`",
        ]
    )
    if output.action == "create_inline_comment":
        lines.append(
            "- reply: `yx-llm mr comment "
            f"{output.ref.local_id} --repo {output.ref.repo.display} "
            f"--reply-to {comment.comment_biz_id} --body '<reply_body>'`"
        )
    return "\n".join(lines)


def render_review_output(output: MrReviewOutput) -> str:
    return "\n".join(
        [
            "action: submit_review",
            f"mr: {output.ref.local_id}",
            f"repo: {output.ref.repo.display}",
            f"review_opinion: {output.review_opinion}",
            f"result: {_bool(output.result)}",
            "",
            "Next:",
            "- refresh: `yx-llm mr view "
            f"{output.ref.local_id} --repo {output.ref.repo.display} "
            "--show meta,timeline,checks`",
        ]
    )


def parse_show(value: str | None) -> set[str] | None:
    if not value:
        return None
    parts = {part.strip() for part in value.split(",") if part.strip()}
    if "all" in parts:
        return None
    return parts


def _frontmatter(values: dict[str, object | None]) -> list[str]:
    lines = ["---"]
    for key, value in values.items():
        if value is None:
            continue
        rendered = (
            f'"{value}"' if isinstance(value, str) and ":" in value and key == "title" else value
        )
        lines.append(f"{key}: {rendered}")
    lines.append("---")
    return lines


def _render_file_list(files: Iterable[ChangedFile], *, verbose: bool = False) -> list[str]:
    lines: list[str] = []
    for index, file in enumerate(files, start=1):
        status = _file_status(file)
        if verbose:
            lines.extend(
                [
                    f"{index}. {file.new_path}",
                    f"   status: {status}",
                    f"   lines: +{file.add_lines} -{file.del_lines}",
                    "",
                ]
            )
        else:
            lines.append(f"{index}. {file.new_path} (+{file.add_lines} -{file.del_lines})")
    if not lines:
        lines.append("(no changed files found)")
    return lines


def _render_checks(items: list[CheckItem], *, include_sha: bool = False) -> list[str]:
    if not items:
        return ["(no commit status found for head commit)"]
    lines: list[str] = []
    for index, item in enumerate(items, start=1):
        lines.append(f"{index}. [{item.state}] {item.context}")
        if include_sha:
            lines.append(f"   sha: {item.sha}")
        if item.description:
            lines.append(f"   description: {item.description}")
        if item.updated_at:
            lines.append(f"   updated_at: {item.updated_at}")
        if item.target_url:
            lines.append(f"   details: {item.target_url}")
        if item.flow:
            lines.append(
                f"   flow: {item.flow.pipeline_id}/{item.flow.pipeline_run_id} {item.flow.status}"
            )
    return lines


def _render_comment(comment: MrComment) -> list[str]:
    lines = [
        f"### {comment.comment_biz_id}",
        f"- type: {comment.comment_type}",
        f"- state: {comment.state or '(unknown)'}",
        f"- resolved: {_bool(comment.resolved)}",
        f"- author: {_author(comment.author)}",
        f"- created_at: {comment.comment_time or '(unknown)'}",
    ]
    if comment.file_path:
        lines.append(f"- path: {comment.file_path}:{comment.line_number or '?'}")
    lines.extend(["", comment.content or "(empty)", ""])
    if comment.children:
        lines.append("Replies:")
        lines.extend(_render_replies(comment.children))
    return lines


def _render_replies(comments: list[MrComment], path: tuple[int, ...] = ()) -> list[str]:
    lines: list[str] = []
    for index, comment in enumerate(comments, start=1):
        comment_path = (*path, index)
        indent = "   " * len(path)
        number = ".".join(str(part) for part in comment_path)
        lines.append(
            f"{indent}{number}. {comment.comment_biz_id} by {_author(comment.author)} "
            f"at {comment.comment_time or '(unknown)'}"
        )
        lines.extend(f"{indent}   {line}" for line in comment.content.splitlines() or [""])
        lines.extend(_render_replies(comment.children, comment_path))
    return lines


def _file_status(file: ChangedFile) -> str:
    if file.deleted_file:
        return "deleted"
    if file.new_file:
        return "added"
    if file.renamed_file:
        return "renamed"
    return "modified"


def _author(author) -> str:
    return author.display_name if author else "(unknown)"


def _none(value: object | None) -> object:
    return value if value is not None else "(unknown)"


def _bool(value: bool | None) -> str:
    if value is None:
        return "(unknown)"
    return "true" if value else "false"
