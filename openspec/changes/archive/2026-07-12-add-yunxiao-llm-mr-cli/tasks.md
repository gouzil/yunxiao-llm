## 1. 项目与 CLI 基础

- [x] 1.1 记录第一版 CLI executable 固定为 `yx-llm`，实现语言固定为 Python 3.12+，package layout 使用 `yx_llm`。
- [x] 1.2 增加 CLI entrypoint 和基础依赖，包含 CLI 框架、HTTP client 与 Pydantic v2。
- [x] 1.3 增加共享命令参数 helper，覆盖 web URL 与 `project/repo` path 仓库 selector、MR local ID、body 从文本/文件/stdin 读取、输出分页参数。
- [x] 1.4 增加基于 fixture 的测试框架，用于 CLI 命令、API client 响应、Pydantic 模型解析/序列化和 renderer snapshot。

## 2. 云效访问与诊断

- [x] 2.1 实现配置解析：token 只来自 `YUNXIAO_TOKEN`，`YUNXIAO_ORG_ID`、`YUNXIAO_ENDPOINT` 和可选仓库默认值可来自环境变量或本地非敏感配置。
- [x] 2.2 实现 auth header 构造和 redaction 工具，确保 token 不出现在普通输出或诊断输出中。
- [x] 2.3 实现 `mr <localId> --repo <repo>` 的仓库和合并请求 selector 解析，支持 Codeup web URL 和 `project/repo` path。
- [x] 2.4 实现 `doctor` 探测，覆盖本地配置、鉴权、仓库可见性和最低限度 Codeup API 连通性。
- [x] 2.5 增加缺失配置、非法 selector、鉴权失败分类和诊断成功输出的测试。

## 3. 云效 API Client 与领域模型

- [x] 3.1 实现小型 Yunxiao HTTP client，包含请求重试、JSON 解码、错误分类和 endpoint path helper。
- [x] 3.2 增加 Pydantic v2 `BaseModel` 领域模型：MR ref、metadata、current status snapshot、comments、patchsets、changed files、diff hunks、review actions、commit status check items、optional Flow detail items。
- [x] 3.3 实现 Codeup MR 详情加载，并映射到 MR metadata model。
- [x] 3.4 实现 MR 评论加载，支持分页，并 defensive parsing 父子评论和行内评论字段。
- [x] 3.5 实现 patchset 和 compare/diff 加载，用于变更文件摘要和 diff hunk 渲染。
- [x] 3.6 基于最新 `MERGE_SOURCE` patchset 的 `commitId` 实现 `ListCommitStatuses` 查询，并映射为 checks summary。
- [x] 3.7 仅在 commit status `targetUrl` 可识别为 Flow 链接或用户显式提供 `pipelineId` 时，best-effort 加载 Flow run 详情。
- [x] 3.8 为每个 API request/response mapper 增加 fixture 测试，覆盖 Pydantic parsing、serialization alias、缺失 optional fields、无 commit status、无法解析 Flow `targetUrl` 和权限受限响应。

## 4. 只读 MR 渲染

- [x] 4.1 实现 `mr view` 的 frontmatter 和 description 渲染。
- [x] 4.2 基于评论、patchset/commit 和 commit status 数据实现 comments/patchsets focused synthetic timeline，不把 MR 当前状态合成为历史事件。
- [x] 4.3 实现默认输出预算控制，对超大评论、文件列表和 diff hunks 做摘要。
- [x] 4.4 实现评论、变更文件页和 diff hunk range 的展开命令。
- [x] 4.5 实现 `mr diff-start` 输出，包含文件分页、hunk preview、patchset context，以及在 metadata 可用时生成行内评论命令模板。
- [x] 4.6 实现 checks 渲染：优先展示 Codeup commit status；Flow 详情仅在 `targetUrl` 或显式 `pipelineId` 可解析时补充展示，无法解析时不能阻塞 `mr view`。
- [x] 4.7 增加命令 snapshot 测试，覆盖普通 MR view、当前状态 snapshot、comments/patchsets timeline、commit status checks、无 commit status、大 MR 展开提示、diff-start 输出和 Flow 详情缺失。

## 5. 评审与评论写入动作

- [x] 5.1 实现 `mr comment` 普通 MR 评论，并校验 body 输入。
- [x] 5.2 实现 `mr review` 的 PASS 和 NOT_PASS 评审意见提交，并校验 body 输入。
- [x] 5.3 基于 `mr diff-start` 产出的 file path、单个 line number 和 patchset identifiers，实现单行行内评论目标校验。
- [x] 5.4 只有在 fixture 覆盖和 live coordinate spike 确认云效 line mapping 后，才实现行内评论创建。
- [x] 5.5 增加写入命令测试，覆盖空 body、非法 target、API 拒绝信息和成功动作摘要。

## 6. 文档与 Apply 准备

- [x] 6.1 基于 `cli-reference.md` 和 `api-reference.md` 增加 README 使用示例，覆盖配置、`doctor`、`mr view`、`mr diff-start`、评论和评审意见。
- [x] 6.2 记录 synthetic timeline 不包含 MR 状态历史、checks 以 Codeup commit status 为主、Flow 详情仅 best-effort、行内评论坐标需要验证等已知限制。
- [x] 6.3 增加 opt-in live smoke test 指南，用真实云效测试 MR 验证，但不要求 CI 提供真实凭证。
- [x] 6.4 运行完整本地测试，并在实现总结里记录验证命令。
