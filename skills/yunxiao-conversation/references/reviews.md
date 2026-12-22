# Review and reply workflow

Read the MR overview and full unresolved discussion index. Expand the relevant discussions and review the entire relevant change before submitting a review conclusion.

```bash
yunxiao llm mr view 128 --repo org-1/platform/order-service
yunxiao llm mr checks 128 --repo org-1/platform/order-service
yunxiao llm mr diff-start 128 --repo org-1/platform/order-service
```

For large changes narrow by file. Before writing an inline comment, read existing comments on the file or topic.

```bash
yunxiao llm mr diff-start 128 --repo org-1/platform/order-service --path src/orders/service.py
yunxiao llm mr comments 128 --repo org-1/platform/order-service --type INLINE_COMMENT --path src/orders/service.py
```

Distinguish blocking correctness, behavior regression, missing required tests, broken API/contract or unsafe edge cases from readability and optional improvements. Each finding should identify the problem, its location and the expected fix.

Use the exact path, a single verified line and the patchset identifiers printed by a fresh diff-start. If the head changed, recheck the code location.

```bash
yunxiao llm mr review-comment 128 \
  --repo org-1/platform/order-service \
  --path src/orders/service.py \
  --line 90 \
  --patchset PS_SOURCE_8d91 \
  --from-patchset PS_TARGET_7a10 \
  --to-patchset PS_SOURCE_8d91 \
  --body-file /tmp/yunxiao-inline.md
```

Submit one clear opinion after verifying the conclusion.

```bash
yunxiao llm mr review 128 --repo org-1/platform/order-service --opinion PASS --body-file /tmp/yunxiao-review.md
yunxiao llm mr review 128 --repo org-1/platform/order-service --opinion NOT_PASS --body-file /tmp/yunxiao-review.md
```

Use PASS when the MR is ready from your side and NOT_PASS when blocking issues remain. State that conclusion in the body.

When replying as the author, read the complete original thread, address each point, then reply with what changed, where and how it was validated. Cite a path:line, commit hash, returned check/Flow link or reproduction command. Explain partial fixes and declined requests. Keep each reply focused, batch related updates when useful, and resolve a discussion when the fix or decision is complete and the operator authorized resolution.

Quote the original point when a long or ambiguous comment needs clarification. Use the publishing reference to preserve the body, post and verify the resulting state.
