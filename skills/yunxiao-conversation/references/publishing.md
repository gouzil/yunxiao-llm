# Publishing MR comments and updates

Use --body for short text and --body-file for quotes, bullets, code fences, mixed languages and multiple paragraphs. Preserve real newline characters and Markdown.

```bash
cat <<'BODY' > /tmp/yunxiao-reply.md
这个点已经处理：

- 修改位置：`src/orders/service.py`
- 验证命令：`uv run pytest tests/test_orders.py -q`
BODY

yunxiao llm mr comment 128 --repo org-1/platform/order-service --body-file /tmp/yunxiao-reply.md
yunxiao llm mr comment 128 --repo org-1/platform/order-service --reply-to ROOT_ID --body-file /tmp/yunxiao-reply.md
```

Read back the returned comment ID with `mr comments --comment ID` and confirm the intended target and state, including file, line and patchset for inline comments. Describe prepared, posted, failed and unverified actions distinctly.

For an authorized image attachment, add `--image-branch review-images --image before.png --image after.png` to either global or inline comment command. Use a writable branch intended for lasting image storage. Each image creates a separate file commit visible to repository readers even for drafts. The body is optional with images. The host appends images in order. If an upload fails, reuse the already committed links reported on stderr. Image upload with --reply-to is unsupported by the host.

## Edit or close an existing discussion

A P1-capable host supports these commands. Use the stable root ID for resolve/unresolve. Editing can target a particular comment or reply.

```bash
yunxiao llm mr comments 128 --repo org-1/platform/order-service --comment ROOT_ID
yunxiao llm mr comment-edit 128 --repo org-1/platform/order-service --comment COMMENT_ID --body-file /tmp/yunxiao-reply.md
yunxiao llm mr resolve-comment 128 --repo org-1/platform/order-service --comment ROOT_ID
yunxiao llm mr unresolve-comment 128 --repo org-1/platform/order-service --comment ROOT_ID
```

When authorized, send a reply or edit, verify it, and explicitly close the root discussion if appropriate. The update commands validate the host receipt and read the target back. The host reads the current body before resolving or reopening, and the extension verifies the body and resolution state. Confirm `result: true` and `verified: true` before reporting the update completed. If the server trims trailing line endings, the exact body verification remains unsuccessful. For acknowledged_unverified, timeout or invalid receipts, use the returned `mr comments --comment ...` recovery command and inspect the actual state. A fresh write requires a decision based on the resulting evidence.

Follow repository attribution and publication rules. Publish only authorized material, with the exact destination and complete selector.
