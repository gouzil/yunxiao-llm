from __future__ import annotations

from typing import Any, Literal

from .models import CheckItem, MergeConditions, MrOverview, NativeChecks

PASS = {"PASS", "PASSED", "SUCCESS", "SUCCEEDED"}
NOT_PASSED = {
    "FAIL",
    "FAILED",
    "FAILURE",
    "ERROR",
    "PENDING",
    "RUNNING",
    "QUEUED",
    "IN_PROGRESS",
    "WAITING",
    "CANCELED",
    "CANCELLED",
    "TIMEOUT",
    "SKIPPED",
}


def attach_native_statuses(
    items: list[CheckItem], native: NativeChecks, head_commit: str | None
) -> tuple[list[CheckItem], list[dict[str, Any]]]:
    """Combine only commit-status records whose identity is unambiguous."""
    unmatched: list[dict[str, Any]] = []
    matches: dict[int, list[dict[str, Any]]] = {}
    for row in native.commit_statuses or []:
        sha = row.get("sha")
        if native.latest is not True or not sha or sha != head_commit:
            unmatched.append(row)
            continue
        raw_id = row.get("id")
        candidates = [
            index
            for index, item in enumerate(items)
            if item.sha == sha
            and (
                str(raw_id) == item.status_id
                if raw_id is not None and item.status_id is not None
                else bool(row.get("context")) and row["context"] == item.context
            )
        ]
        if len(candidates) == 1:
            matches.setdefault(candidates[0], []).append(row)
        else:
            unmatched.append(row)
    combined = list(items)
    for index, rows in matches.items():
        if all(row == rows[0] for row in rows):
            combined[index] = combined[index].model_copy(update={"native_status": rows[0]})
        else:
            unmatched.extend(rows)
    return combined, unmatched


def merge_conditions(
    overview: MrOverview | None,
    *,
    native_state: str = "not_requested",
    native: NativeChecks | None = None,
    head_commit: str | None = None,
) -> MergeConditions:
    state = overview.status.upper() if overview else ""
    conflict = (overview.conflict_check_status or "").upper() if overview else ""
    blockers: list[str] = []
    unknown: list[str] = []
    evidence = "MR detail"
    if state in {"CLOSED", "MERGED"}:
        return MergeConditions(status="closed", reasons=[f"MR is {state}"], evidence=evidence)
    if overview:
        if overview.server_mergeable is False:
            blockers.append("server reports not mergeable")
        if overview.all_requirements_pass is False:
            blockers.append("merge requirements have not passed")
        if overview.has_conflicts is True or conflict in {"CONFLICT", "HAS_CONFLICT"}:
            blockers.append("merge conflicts")
        if conflict in {"CHECKING", "FAILED"}:
            unknown.append(f"conflict check: {conflict}")
    if head_commit is None:
        unknown.append("source head unknown")

    if native_state != "not_requested":
        if native is None or native.latest is not True:
            unknown.append(
                f"native CI evidence is {native_state if native is None else 'outdated or unknown'}"
            )
        else:
            evidence += " and CI checks for the observed source patchset"
            if native.check_list is None or native.commit_statuses is None:
                unknown.append("native CI check lists are incomplete")
            for row in native.check_list or []:
                _evaluate_gate(
                    row,
                    blockers,
                    unknown,
                    current=not row.get("sha") or row["sha"] == head_commit,
                    commit_status=False,
                )
            for row in native.commit_statuses or []:
                _evaluate_gate(
                    row,
                    blockers,
                    unknown,
                    current=bool(head_commit and row.get("sha") == head_commit),
                    commit_status=True,
                )
            if native.check_runs and any(native.check_runs.values()):
                # The native API does not define the grouped/tiled Check Run item fields.
                # Their raw data is displayed, but cannot establish that all required runs passed.
                unknown.append("native Check Run items require inspection")
            if (
                native.item_count is not None
                and native.item_count > 0
                and not (native.check_list or native.commit_statuses or native.check_runs)
            ):
                unknown.append("native CI reports check items without corresponding details")

    status: Literal["ready", "blocked", "unknown"]
    reasons: list[str]
    if blockers:
        status, reasons = "blocked", blockers + unknown
    elif unknown or overview is None:
        status, reasons = "unknown", unknown or ["MR detail unavailable"]
    elif overview.server_mergeable is True:
        status, reasons = "ready", ["server reports mergeable"]
    elif (
        state == "TO_BE_MERGED"
        and overview.all_requirements_pass is True
        and (conflict == "NO_CONFLICT" or overview.has_conflicts is False)
    ):
        status, reasons = "ready", ["merge requirements passed; no merge conflicts"]
    else:
        status, reasons = "unknown", ["merge conditions are not fully confirmed"]
    return MergeConditions(status=status, reasons=reasons, evidence=evidence)


def _evaluate_gate(
    row: dict[str, Any],
    blockers: list[str],
    unknown: list[str],
    *,
    current: bool,
    commit_status: bool,
) -> None:
    name = str(row.get("taskName") or row.get("context") or "(unnamed check)")
    if row.get("invalid") is True or row.get("required") is False:
        return
    if row.get("required") is not True:
        unknown.append(f"{name}: required flag unknown")
        return
    if not current:
        unknown.append(f"{name}: source commit unknown or outdated")
        return
    if not commit_status and row.get("invalid") is not False:
        unknown.append(f"{name}: validity unknown")
        return
    status = str(row.get("state") or "").upper()
    if status in NOT_PASSED:
        blockers.append(f"{name}: required check {status}")
    elif status not in PASS:
        unknown.append(f"{name}: required check state unknown")
