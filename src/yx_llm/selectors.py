from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, unquote, urlparse

from .errors import YxLlmError
from .models import CommandTarget, NormalizedMrRef, NormalizedRepo

MR_MARKERS = {"merge_request", "merge_requests", "merge-request", "merge-requests"}


@dataclass(frozen=True)
class ParsedRepo:
    organization_id: str
    repo: NormalizedRepo
    local_id: int | None = None


def parse_repo_selector(value: str) -> ParsedRepo:
    raw = value.strip()
    if not raw:
        raise YxLlmError("repository selector is empty", category="selector", command="selector")
    parsed = urlparse(raw)
    if parsed.scheme and parsed.netloc:
        segments = [unquote(part) for part in parsed.path.split("/") if part]
        local_id: int | None = None
        repo_segments = segments
        for index, part in enumerate(segments):
            if part in MR_MARKERS:
                repo_segments = segments[:index]
                if index + 1 < len(segments) and segments[index + 1].isdigit():
                    local_id = int(segments[index + 1])
                break
        if len(repo_segments) < 2:
            raise YxLlmError(
                f"cannot parse Codeup repository path from URL: {value}",
                category="selector",
                command="selector",
            )
        organization_id, *repository_segments = repo_segments
        display = "/".join(repo_segments)
        repository_id = quote("/".join(repository_segments), safe="")
        return ParsedRepo(
            organization_id=organization_id,
            repo=NormalizedRepo(repository_id=repository_id, display=display, source="web_url"),
            local_id=local_id,
        )
    if "/" not in raw:
        raise YxLlmError(
            "repository selector must be a Codeup URL or "
            "<organization>/<repository-id-or-full-path>",
            category="selector",
            command="selector",
        )
    normalized = raw.strip("/")
    if "/" not in normalized:
        raise YxLlmError(
            "repository selector must be a Codeup URL or "
            "<organization>/<repository-id-or-full-path>",
            category="selector",
            command="selector",
        )
    organization_id, repository = normalized.split("/", 1)
    if not organization_id or not repository or "//" in normalized:
        raise YxLlmError(
            "repository selector must be a Codeup URL or "
            "<organization>/<repository-id-or-full-path>",
            category="selector",
            command="selector",
        )
    return ParsedRepo(
        organization_id=organization_id,
        repo=NormalizedRepo(
            repository_id=quote(repository, safe=""),
            display=normalized,
            source="path",
        ),
    )


def parse_mr_subject(subject: str) -> tuple[int | None, ParsedRepo | None]:
    raw = subject.strip()
    if raw.isdigit():
        return int(raw), None
    parsed = urlparse(raw)
    if parsed.scheme and parsed.netloc:
        parsed_repo = parse_repo_selector(raw)
        if parsed_repo.local_id is None:
            raise YxLlmError(
                f"cannot parse merge request local ID from URL: {subject}",
                category="selector",
                command="selector",
            )
        return parsed_repo.local_id, parsed_repo
    raise YxLlmError(
        "merge request selector must be a local ID or Codeup MR URL",
        category="selector",
        command="selector",
    )


def resolve_mr_ref(
    subject: str,
    *,
    repo: str | None,
    command: str,
) -> NormalizedMrRef:
    local_id, subject_repo = parse_mr_subject(subject)
    repo_selector = subject_repo
    if repo_selector is None:
        if not repo:
            raise YxLlmError(
                "--repo is required when the merge request selector is a local ID",
                category="selector",
                command=command,
                target=CommandTarget(local_id=local_id),
                next_commands=[
                    f"{command} {subject} --repo <organization>/<repository-id-or-full-path>"
                ],
            )
        repo_selector = parse_repo_selector(repo)
    if local_id is None:
        raise YxLlmError("missing merge request local ID", category="selector", command=command)
    return NormalizedMrRef(
        local_id=local_id,
        repo=repo_selector.repo,
        organization_id=repo_selector.organization_id,
    )
