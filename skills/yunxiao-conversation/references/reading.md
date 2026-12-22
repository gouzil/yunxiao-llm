# Reading and refreshing an MR

Check authentication and selector when configuration, account or API reachability is uncertain.

```bash
yunxiao llm doctor --repo org-1/platform/order-service --mr 128
```

Use a complete selector throughout the conversation. Plain view provides the current head, description excerpt, reviewers, gate summary, recent events and all unresolved or unknown-state published discussion roots, including outdated positions.

```bash
yunxiao llm mr view 'https://codeup.example.com/org-1/platform/order-service/change/128'
yunxiao llm mr view 128 --repo org-1/platform/order-service --show meta,description
yunxiao llm mr view 128 --repo org-1/platform/order-service --show threads --json
yunxiao llm mr view 128 --repo org-1/platform/order-service --show threads --include-resolved
yunxiao llm mr view 128 --repo org-1/platform/order-service --show all
yunxiao llm mr snapshot 128 --repo org-1/platform/order-service --json
```

`--show all` provides the complete explicit view sections, with the existing file display limit. The snapshot is version 1 and contains full comments, patchsets and commit statuses. Use it for deterministic machine consumption.

Use discussion IDs returned by the index or timeline, including reply IDs. Supply repeated IDs to read their complete parent trees together.

```bash
yunxiao llm mr comments 128 --repo org-1/platform/order-service --comment ID1 --comment ID2
yunxiao llm mr comments 128 --repo org-1/platform/order-service --type INLINE_COMMENT --path src/orders/service.py
yunxiao llm mr files 128 --repo org-1/platform/order-service --page 1 --page-size 20
yunxiao llm mr diff-start 128 --repo org-1/platform/order-service --path src/orders/service.py
```

Read the original discussion before deciding whether a finding was addressed. Check the root's resolved status, original and current location, replies and current source version. Unknown state and old patchsets are relevant evidence. If a requested ID is missing, refresh the exact target.

## Incremental refresh

Use the previous `fetched_at` and stable event IDs for subsequent reads. The after boundary is inclusive and the before boundary is exclusive. Edits, new replies and solution-state changes on older threads can cause the root and updated events to appear in a refresh.

```bash
yunxiao llm mr view 128 --repo org-1/platform/order-service --show timeline --after 2026-12-21T08:00:00Z
yunxiao llm mr view 128 --repo org-1/platform/order-service --show timeline --timeline-page 2 --timeline-page-size 20
```

The timeline contains available comments, patchsets and commit statuses. It presents current evidence, including the actual event and update times exposed by Codeup. Pages reflect live reads, so follow stable IDs and use time bounds to track activity. For time-filtered data, check any unknown timestamps and expand relevant roots. The current MR state is a separate snapshot.

For verification, identify the MR goal, open review requests, decisions, relevant checks and files. Use section-specific reads and the generated commands.
