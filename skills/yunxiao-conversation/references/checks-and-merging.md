# CI checks and merging

```bash
yunxiao llm mr view 128 --repo org-1/platform/order-service --show meta,checks
yunxiao llm mr checks 128 --repo org-1/platform/order-service
```

The overview displays the MR's observed source head, reviewer state, conflict detection and aggregate merge conditions. Checks include commit status from the latest known MERGE_SOURCE commit. Explicit checks use the native CI API for that patchset when the installed host supports it.

Inspect required, invalid and latest flags, commit SHA, scan findings, build links and the actual state. Prior-version or unknown required status is incomplete evidence. A missing commit status leaves the pipeline result unknown. Flow run details are best-effort enrichment from recognizable target URLs or explicit pipeline and run IDs.

For the direct host command, use the explicit organization and repository context obtained from the target.

```bash
yunxiao mr checks 128 --organization org-1 --repo 42 --patch-set PS_SOURCE_8d91
yunxiao mr status 128 --organization org-1 --repo 42
```

The native checks command reports the exact patchset requested. Read fresh details and compare against the source head before an authorized merge. An aggregate gate pass alone does not confirm mergeability; use the observed conflict and review states plus current required checks.

The existing host merge command uses the platform merge API. Confirm the user's target and authorization, refresh the actual MR head and gate status close to execution, and use its explicit repository selector.

```bash
yunxiao mr merge 128 --organization org-1 --repo 42 --yes
yunxiao mr view 128 --organization org-1 --repo 42
```

Verify the final merged state and returned merge revision. Handle a timeout or uncertain result by reading the MR status before taking another write action.
