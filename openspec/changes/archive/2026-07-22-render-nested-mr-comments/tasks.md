## 1. 回归用例

- [x] 1.1 在 `tests/test_normalization_rendering.py` 增加使用 `child_comments_list` 的三层评论树输入，断言评论 ID、父根关系和所有子节点均被保留。
- [x] 1.2 增加失败断言，覆盖 `mr comments` 的 `1`、`1.1` 层级输出，以及 `mr view` timeline 中顶层评论、一级回复和二级回复三个独立事件。

## 2. 嵌套评论支持

- [x] 2.1 扩展 `_normalize_comment` 的子节点候选键，让云效 `child_comments_list` 复用现有递归 `MrComment.children` 模型。
- [x] 2.2 将 `mr comments` 的回复渲染改为递归层级编号，同时保持无回复和现有一级回复的输出兼容。
- [x] 2.3 让 `build_timeline` 遍历完整评论树，为每个节点生成使用自身评论 ID 的 comment event，并继续统一按时间排序。

## 3. 验证

- [x] 3.1 运行 `uv run pytest tests/test_normalization_rendering.py -q`，确认真实字段形状、递归渲染和 timeline 用例通过。
- [x] 3.2 运行 `uv run prek run --all-files` 和 `uv run pytest -q`，确认仓库级静态检查与完整测试通过。
- [x] 3.3 使用 MR 1555 的只读评论命令复查 `edad52b2e1d04a8b9a69112c6b90f95d` 线程，确认输出可见其二级回复 `9bf8deeccddf4c12a0413ece3402ca50`；若在线 API 不可用，明确记录该覆盖边界。
  - 在线验证（2026-07-22）：`yunxiao llm mr comments 1555 --repo 674543bc2150cbd451861024/cro/api --comment edad52b2e1d04a8b9a69112c6b90f95d` 成功输出二级回复 `1.1. 9bf8deeccddf4c12a0413ece3402ca50`。
