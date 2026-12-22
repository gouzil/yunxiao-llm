from __future__ import annotations

import json
import platform
from collections.abc import Iterable
from shlex import quote

from . import __version__
from .errors import YxLlmError
from .models import (
    ChangedFile,
    CheckItem,
    CommandError,
    DoctorOutput,
    MrChecksOutput,
    MrComment,
    MrCommentOutput,
    MrCommentsOutput,
    MrCommentUpdateOutput,
    MrDiffStartOutput,
    MrFilesOutput,
    MrReviewCommentOutput,
    MrReviewOutput,
    MrSnapshotOutput,
    MrThreadIndex,
    MrViewChecks,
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
    for probe in output.probes:
        status = "ok" if probe.ok else "optional unavailable" if probe.ok is None else "failed"
        lines.append(f"- {probe.name}: {status}" + (f" ({probe.detail})" if probe.detail else ""))
    lines.extend(["", "## Summary", f"status: {output.status}"])
    return "\n".join(lines)


VIEW_SECTIONS = {"meta", "description", "timeline", "files", "checks", "threads", "actions"}


def render_mr_view(output: MrViewOutput, *, show: set[str] | None = None) -> str:
    sections = output.sections if show is None else show
    compact = "overview" in sections
    if compact:
        sections = {"description", "meta", "timeline", "threads", "checks"}
    includes_head = bool(sections & {"meta", "timeline", "threads", "files", "checks"})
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
            "timeline_kind": output.frontmatter.timeline_kind if "timeline" in sections else None,
            "head_commit": (output.frontmatter.head_commit or "(unknown)")
            if includes_head
            else None,
            "head_patchset": (output.frontmatter.head_patchset or "(unknown)")
            if includes_head
            else None,
        }
    )
    overview = output.overview
    if "description" in sections and overview is not None:
        description = overview.description or "(empty)"
        if compact and len(description) > 800:
            description = description[:797] + "..."
        lines.extend(["", "## Description", description])
        if compact and len(overview.description) > 800:
            lines.append("(description truncated; read --show description)")
    if "meta" in sections and overview is not None:
        lines.extend(
            [
                "",
                "## Current Status",
                f"- state: {overview.status}",
                f"- author: {_author(overview.author)}",
                f"- source: {overview.source_branch or '(unknown)'}",
                f"- target: {overview.target_branch or '(unknown)'}",
                f"- changed_files: {_none(overview.changed_files)}",
                f"- additions: {_none(overview.total_add_lines)}",
                f"- deletions: {_none(overview.total_del_lines)}",
                f"- conflict_check_status: {_none(overview.conflict_check_status)}",
                f"- all_requirements_pass: {_bool(overview.all_requirements_pass)}",
                f"- server_mergeable: {_bool(overview.server_mergeable)}",
                f"- unresolved_comments (MR detail): {_none(overview.unresolved_comments)}",
            ]
        )
        if overview.labels:
            lines.append("- labels: " + ", ".join(overview.labels))
        lines.append("- reviewers:")
        if overview.reviewers:
            for reviewer in overview.reviewers:
                status = reviewer.review_opinion_status or "pending"
                suffix = f" at {reviewer.review_time}" if reviewer.review_time else ""
                lines.append(f"  - {reviewer.display_name}: {status}{suffix}")
        else:
            lines.append("  - (none)")
    if "timeline" in sections:
        lines.extend(["", "## Timeline" if not compact else "## Recent Activity"])
        if output.timeline.page is not None:
            lines.append(
                f"Page {output.timeline.page} (size {output.timeline.page_size}), "
                f"{output.timeline.total} selected events."
            )
        if output.timeline.after or output.timeline.before:
            lines.append(
                f"Window: after={output.timeline.after or '(none)'} "
                f"before={output.timeline.before or '(none)'}"
            )
        if output.timeline.shown:
            for event in output.timeline.shown:
                timestamp = f" {event.timestamp}" if event.timestamp else " (time unknown)"
                lines.append(f"{event.index}. [{event.source}]{timestamp} {event.summary}")
                if event.event_id:
                    lines.append(f"   id: {event.event_id}")
                if event.activity_at and event.activity_at != event.timestamp:
                    lines.append(f"   activity_at: {event.activity_at}")
                if event.source == "comment":
                    lines.append(f"   comment: {event.source_id}")
                if event.expand_command:
                    lines.append(f"   expand: `{event.expand_command}`")
        else:
            lines.append("(no comments, patchsets, or commit statuses found)")
        if output.timeline.hidden_count:
            lines.append(f"{output.timeline.hidden_count} more events hidden.")
        lines.extend(output.timeline.notes)
        lines.extend(f"Page: `{item}`" for item in output.timeline.expand_commands)
        lines.extend(
            [
                "",
                "Timeline is synthetic and includes only comments, patchsets, and commit statuses.",
                "MR state history is not reconstructed from current status.",
            ]
        )
    if "threads" in sections and output.threads is not None:
        lines.extend(["", *_render_thread_index(output.threads)])
    if "files" in sections:
        lines.extend(["", "## Changed Files"])
        if output.files.total is None:
            lines.append("(source or target patchset unknown; refresh --show meta)")
        else:
            lines.extend(
                [
                    f"- from_patchset: {output.files.from_patchset_biz_id}",
                    f"- to_patchset: {output.files.to_patchset_biz_id}",
                    *_render_file_list(output.files.shown),
                ]
            )
        hidden = (output.files.total or 0) - len(output.files.shown)
        if hidden > 0:
            lines.append(f"{hidden} more files hidden.")
        if output.files.expand_commands:
            lines.extend(["", "Expand:"])
            lines.extend(f"- `{command}`" for command in output.files.expand_commands)
    if "checks" in sections:
        lines.extend(["", "## Checks"])
        lines.append(f"Head commit: {output.checks.head_commit or '(unknown)'}")
        if (
            compact
            and overview
            and overview.status.upper() in {"CLOSED", "MERGED"}
            and not output.checks.items
        ):
            lines.append("(closed MR; read --show checks for source commit status)")
        elif not output.checks.head_commit:
            lines.append("(source head unknown)")
        else:
            lines.extend(_render_checks(output.checks.items))
        lines.extend(_render_native_evidence(output.checks))
    if output.next_commands:
        lines.extend(["", "## Read More", *(f"- `{item}`" for item in output.next_commands)])
    if "actions" in sections:
        lines.extend(["", "## Actions"])
        lines.extend(f"- {action}" for action in output.actions)
    return "\n".join(lines)


def _render_thread_index(index: MrThreadIndex) -> list[str]:
    counts = index.counts
    lines = [
        "## Review Threads",
        (
            f"Roots: {counts.total_roots}, unresolved: {counts.unresolved}, "
            f"resolved: {counts.resolved}, unknown: {counts.unknown}, "
            f"draft: {counts.draft}, deleted: {counts.deleted}"
        ),
    ]
    if not index.threads:
        lines.append("(no matching discussions)")
    for item in index.threads:
        lines.extend(
            [
                f"- {item.root_comment_biz_id} [{item.comment_type}] "
                f"state={item.state or '(unknown)'} resolved={_bool(item.resolved)} "
                f"outdated={_bool(item.outdated)} replies={item.reply_count}",
            ]
        )
        if item.is_deleted:
            lines.append("  root deleted; visible replies available")
        if item.comment_type == "INLINE_COMMENT" or item.patchset_biz_id or item.to_patchset_biz_id:
            lines.append(
                f"  original: {item.file_path or '(unknown)'}:{_none(item.line_number)} "
                f"patchset={item.patchset_biz_id or item.to_patchset_biz_id or '(unknown)'}"
            )
        if item.location:
            lines.append(
                f"  located: {_bool(item.location.can_located)} "
                f"{item.location.located_file_path or '(unknown)'}:"
                f"{_none(item.location.located_line_number)} "
                f"patchset={item.location.located_patch_set_biz_id or '(unknown)'}"
            )
        elif item.comment_type == "INLINE_COMMENT":
            lines.append("  located: (unknown)")
        lines.append(
            f"  first [{item.first.comment_biz_id}] "
            f"{_author(item.first.author)}: {item.first.preview}"
        )
        if item.latest.comment_biz_id != item.first.comment_biz_id:
            lines.append(
                f"  latest [{item.latest.comment_biz_id}] "
                f"{_author(item.latest.author)}: {item.latest.preview}"
            )
        if item.latest.comment_time:
            lines.append(f"  latest_at: {item.latest.comment_time}")
        lines.append(
            f"  read: `yx-llm mr comments {index.ref.local_id} "
            f"--repo {quote(index.ref.repo.display)} "
            f"--comment {quote(item.root_comment_biz_id)}`"
        )
    return lines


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
    lines.extend(["", "## Checks"])
    lines.extend(_render_checks(output.checks, include_sha=True))
    return "\n".join(lines)


def render_comments(output: MrCommentsOutput) -> str:
    lines = _frontmatter(
        {
            "mr": output.ref.local_id,
            "repo": output.ref.repo.display,
            "comment": output.comment_filter,
            "requested_comments": ", ".join(output.comment_ids) if output.comment_ids else None,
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
            "from_commit": output.from_commit,
            "to_commit": output.to_commit,
            "current_head_patchset": output.current_head_patchset_biz_id,
            "head_commit": output.head_commit,
        }
    )
    if output.current_head_patchset_biz_id != output.to_patchset_biz_id:
        lines.append(
            "Selected diff version is outdated or the current source patchset is unknown. "
            "Refresh mr diff-start before commenting on the current version."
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
            "head_patchset": output.head_patchset,
            "fetched_at": output.fetched_at,
        }
    )
    lines.extend(["", "## Checks"])
    if output.items:
        lines.extend(_render_checks(output.items, include_sha=True))
    elif output.head_commit:
        lines.append("(no commit status found for head commit)")
    else:
        lines.append("(source head unknown)")
    lines.extend(_render_native_evidence(output))
    lines.extend(["", "## Notes"])
    lines.extend(f"- {note}" for note in output.notes)
    return "\n".join(lines)


def _render_native_evidence(output: MrViewChecks) -> list[str]:
    lines: list[str] = []
    if output.native_state != "not_requested":
        lines.extend(["", f"Native CI details: {output.native_state}"])
        if output.native_state == "unsupported_host":
            lines.append("Upgrade yunxiao-cli to a build supporting mr checks.")
        if output.native_error:
            lines.extend(render_error(output.native_error).splitlines())
    if output.native is not None:
        native = output.native
        lines.extend(
            [
                f"- patchset: {native.patchset_biz_id}",
                f"- latest: {_bool(native.latest)}",
                f"- status: {_none(native.status)}",
                f"- display_type: {_none(native.display_type)}",
                f"- item_count: {_none(native.item_count)}",
                "### CI gate items",
            ]
        )
        for title, rows in (
            ("CI checks", native.check_list),
            (
                "Additional commit statuses",
                output.unmatched_native_statuses if native.commit_statuses is not None else None,
            ),
        ):
            lines.append(f"- {title}:")
            if rows is None:
                lines.append("  (unknown)")
            elif not rows:
                lines.append("  (none)")
            for item in rows or []:
                name = item.get("taskName") or item.get("context") or "(unnamed)"
                lines.append(
                    f"  - {name}: [{_none(item.get('state'))}] "
                    f"required={_item_bool(item.get('required'))} "
                    f"invalid={_item_bool(item.get('invalid'))}"
                )
                if (
                    native.latest is not True
                    or (item.get("sha") and item["sha"] != output.head_commit)
                    or (title == "Additional commit statuses" and not item.get("sha"))
                ):
                    lines.append("    current version: outdated or unknown")
                for key in (
                    "ciTestCheckType",
                    "buildUrl",
                    "targetUrl",
                    "pipelineId",
                    "buildId",
                    "sha",
                    "description",
                    "updatedAt",
                    "blockerCount",
                    "criticalCount",
                    "majorCount",
                    "gateList",
                ):
                    if item.get(key) is not None:
                        value = item[key]
                        if isinstance(value, (list, dict)):
                            value = json.dumps(value, ensure_ascii=False)
                        lines.append(f"    {key}: {value}")
        for key, data in (
            ("checkRuns", native.check_runs),
            ("checkStatInfo", native.check_stat_info),
        ):
            lines.append(
                f"- {key}: "
                + (json.dumps(data, ensure_ascii=False) if data is not None else "(unknown)")
            )
    if output.conditions is not None:
        lines.extend(
            [
                "",
                "## Merge Conditions",
                f"- status: {output.conditions.status}",
                f"- evidence: {output.conditions.evidence}",
                *(f"- {reason}" for reason in output.conditions.reasons),
            ]
        )
    return lines


def render_comment_update(output: MrCommentUpdateOutput) -> str:
    lines = [
        f"action: {output.action}",
        f"mr: {output.ref.local_id}",
        f"repo: {output.ref.repo.display}",
        f"comment: {output.comment_biz_id}",
        "result: true",
        f"verified: {_bool(output.verified)}",
        "status: " + ("updated" if output.verified else "acknowledged_unverified"),
    ]
    if output.observed:
        lines.append(f"resolved: {_bool(output.observed.resolved)}")
        if output.action == "edit":
            lines.extend(["", "## Observed Body", output.observed.content])
    if output.note:
        lines.append(output.note)
    lines.extend(
        [
            "",
            "Next:",
            f"- `yx-llm mr comments {output.ref.local_id} --repo {quote(output.ref.repo.display)} "
            f"--comment {quote(output.comment_biz_id)}`",
        ]
    )
    return "\n".join(lines)


def _item_bool(value: object) -> str:
    return _bool(value if isinstance(value, bool) else None)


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


def parse_show(value: str | None) -> set[str]:
    if value is None:
        return {"overview"}
    parts = {part.strip() for part in value.split(",")}
    invalid = parts - VIEW_SECTIONS - {"all", "overview"}
    if invalid or ("overview" in parts and len(parts) > 1):
        raise YxLlmError(
            f"invalid --show selection: {value!r}",
            category="validation",
            command="yx-llm mr view",
        )
    return set(VIEW_SECTIONS) if "all" in parts else parts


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
        if item.native_status is not None:
            native = item.native_status
            lines.append(
                f"   native CI: [{_none(native.get('state'))}] "
                f"required={_item_bool(native.get('required'))} "
                f"invalid={_item_bool(native.get('invalid'))}"
            )
            if native.get("targetUrl") and native["targetUrl"] != item.target_url:
                lines.append(f"   native details: {native['targetUrl']}")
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
    lines.extend(f"- {detail}" for detail in _comment_details(comment))
    lines.extend(["", comment.content or "(empty)", ""])
    if comment.children:
        lines.append("Replies:")
        lines.extend(_render_replies(comment.children))
    return lines


def _comment_details(comment: MrComment) -> list[str]:
    details = []
    if comment.file_path:
        details.append(f"path: {comment.file_path}:{_none(comment.line_number)}")
    for name, value in (
        ("patchset", comment.patchset_biz_id),
        ("from_patchset", comment.from_patchset_biz_id),
        ("to_patchset", comment.to_patchset_biz_id),
        ("last_edit_time", comment.last_edit_time),
        ("last_resolved_status_change_time", comment.last_resolved_status_change_time),
        ("outdated", None if comment.outdated is None else _bool(comment.outdated)),
        ("deleted", None if comment.is_deleted is None else _bool(comment.is_deleted)),
    ):
        if value is not None:
            details.append(f"{name}: {value}")
    if comment.location is not None:
        location = comment.location
        details.append(
            f"located: {_bool(location.can_located)} "
            f"{_none(location.located_file_path)}:{_none(location.located_line_number)} "
            f"patchset={_none(location.located_patch_set_biz_id)}"
        )
    return details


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
        if comment.state is not None:
            lines.append(f"{indent}   state: {comment.state}")
        if comment.resolved is not None:
            lines.append(f"{indent}   resolved: {_bool(comment.resolved)}")
        lines.extend(f"{indent}   {detail}" for detail in _comment_details(comment))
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
