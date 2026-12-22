## Context

`yunxiao-llm` 的当前 main 为 `253aa63`。现有 `YunxiaoService.view` 先调用 `_snapshot`，查询 MR detail、patchset、完整评论和最新源 commit status，再查询变更文件树。CLI 最后将 `--show` 传给 renderer，因而隐藏区块仍有查询成本。`mr snapshot --json` 已固定为 version 1 的确定性完整快照，包含所有评论树、版本和 commit status，无变更文件树和运行时钟。

`YunxiaoApiClient` 通过 `run_yunxiao` 访问云效。评论查询的 `POST .../comments/list` 已支持 `comment_biz_id_list`、类型、文件和解决状态过滤，返回从根开始的讨论树。现有模型保存父子 ID、`resolved`、原始行号、patchset ID 和最后编辑时间。云效接口还暴露删除状态、最后解决状态变化时间及当前定位信息，可用于新索引和刷新。 [评论查询 API](https://help.aliyun.com/zh/yunxiao/developer-reference/listmergerequestcomments)

宿主 `yunxiao-cli` main `541cfb2` 已实现图片评论、`mr resolve-comment`、`mr unresolve-comment` 以及通用 `yunxiao api`。配套变更为 `yunxiao-cli/openspec/changes/extend-mr-comment-and-check-commands`。

## Goals / Non-Goals

**目标**

- P0 将日常 MR 首读收敛为简览，完整列出未解决讨论，按稳定 ID 和区块继续读取。
- P1 支持增量刷新、明确的 CI 卡点证据、评论处理闭环、读取成本评测和按需 skill 指引。
- 文本输出服务 Agent 阅读，版本化 JSON 服务机器消费。保持已发布的 snapshot version 1 契约。
- P0 可与当前宿主运行，P1 原生宿主命令按配套变更的契约接入。

**交付边界**

本次功能面向 Codeup MR 的读取和已明确授权的评论操作。合并请求状态历史依赖云效可查询的数据，合并动作使用现有宿主能力。项目协作、原生 Stack、制品发布等由各自的产品接口与后续需求管理。

## Decisions

### 1. P0 命令和输出契约

| 命令 | 约定 |
| --- | --- |
| `mr view <mr> --repo <repo>` | 默认简览，元信息、head、短描述、评审和卡点汇总、最近 8 条合成事件、完整未解决及未知状态讨论的索引、必要的继续读取命令。 |
| `mr view ... --show overview` | 显式选择同一简览。 |
| `mr view ... --show meta,description,timeline,files,checks,threads,actions` | 选择一个或多个逗号分隔的区块，按固定顺序输出。各区块只读取所需资源。 |
| `mr view ... --show all` | 全部显式区块，完整描述、所有合成 timeline 事件（可选分页）、既有文件大小控制及写操作模板。 |
| `mr view ... --show threads [--include-resolved] [--json]` | 全量讨论索引。默认包括未解决及状态不明的公开讨论，`--include-resolved` 扩展为已解决讨论。 |
| `mr comments <mr> --repo <repo> --comment ID1 --comment ID2` | 读取指定 ID 的完整根讨论。单次参数和既有类型、路径、状态等过滤仍有效。 |
| `mr snapshot <mr> --repo <repo> --json` | version 1 的完整机器快照，继续使用完整评论与检查读取流程。 |

所有命令接受现有完整 MR URL 或 local ID 加显式带 organization 的 repo。简览的描述预算为 800 个字符，最近事件为 8 条，事件摘要继续使用现有 240 字符预算。讨论首条和最新回复各使用最多 160 字符的摘要。截断处有明显标识及可执行的全文读取命令。对于大量未解决讨论，逐条保留身份、位置和状态，输出大小可随未解决讨论数量增长。

精确位置、完整描述、评论全文和 diff 通过按需命令读取。显式 `--show timeline` 缺省仍输出全部合成事件。`--page-size` 继续控制 `files` 的展示数量，传入该参数时选择包含 files 的区块。下列 P1 时间线参数只作用于 timeline。

`overview` 为独占选择，`all` 展开所有显式区块。未知或空的区块名称在查询前报错。`--json` 仅用于单独的 threads 区块，`--include-resolved` 适用于显式包含 threads 的选择。所有普通读取的继续命令携带同一个完整仓库 selector，正确转义参数中的空格和特殊字符。写操作模板由显式 actions 区块或写入后的结果提供。

### 2. P0 读取计划在服务边界生效

先解析 selector 及参数，构造本次调用所需的区块集合，再加载共享资源与渲染。`service.py` 复用现有 MR、patchset、评论、文件、检查查询方法。单次调用内对相同 selector 与资源共享已取得的结果，文件比较、Flow 补充和原生 CI 明细依据请求触发。

| 区块 | 必要的数据源 |
| --- | --- |
| meta | MR detail 和源 patchset 信息，用于完整元信息及 head |
| description | MR detail |
| threads | patchset 和全范围评论树 |
| timeline | patchset、全范围评论树、最新已知源 commit status |
| files | patchset 和指定版本 change tree |
| checks | MR detail、patchset、源 commit status。P1 增加原生 CI 明细 |
| actions | 已解析 MR 引用 |
| overview | MR detail、patchset、全范围评论树。对开放或未知状态的 MR 查询最新源 commit status |
| snapshot | 既有完整快照读取路径 |

选择多个区块取依赖并集。仓库路径解析沿用现有单次调用缓存，次数单独计入评测。P0 规范化 MR detail 的基础卡点汇总、冲突检测和服务端明确 mergeable 为 all_requirements_pass、conflict_check_status、server_mergeable 视图字段，便于简览呈现。关闭和已合并的 MR 简览展示其状态及评论、版本活动，显式 timeline 或 checks 区块可读取历史源 commit 的检查。

以数值 repo、源版本完整、commit status 仅一页的离线场景为例，P0 description、meta、threads、timeline、files、actions 与开放 MR 简览的资源请求预算分别为 1、2、2、3、2、0、4 次（完整显式区块在无 Flow 补充时为 5 次）。真实检查分页和显式 Flow 展开按实际依赖计入，遍历状态页时校验进度及重复响应，避免重复读取。

默认简览无需加载 change tree 或根据链接展开 Flow run。显式 checks 和现有 `mr checks` 沿用有稳定关联时的 Flow 补充。`--flow-pipeline-id` 和 `--flow-run-id` 显式请求补充时，需要选择 overview 或 checks。原生 CI 明细仅在 P1 显式 checks 读取时获取。

源 head 优先沿用现有规范化后的版本排序。新增读取和检查路径核实版本类型为 `MERGE_SOURCE`（含已支持的 SOURCE 别名），优先使用明确的版本号（含 API 的 versionNo 别名），随后比较可用时间。有冲突或无法判定最新源版本时显示未知。通过 patchset ID 与 commit ID 标识检查和文件上下文。`snapshot` 的 version 1 保留历史数据结构、排序、完整性和既有 fixture 的序列化结果，新字段通过新视图模型或明确的序列化投影提供。

一次读取是多个实时 API 请求，输出标出观察到的 head 和抓取起点。后续源相关操作使用本次观察的 patchset/commit 及现有 `diff-start` 的坐标，发现版本不一致时报告过期并引导刷新。后续 `mr comments` 可以在新 head 下继续读取旧讨论，使用 API 返回的原始位置及当前定位信息。

### 3. P0 讨论索引

调用 `comments/list` 的全范围查询，基于返回的**根评论树**建索引。云效当前公开接口返回讨论树，按 ID 查询也从根开始，索引无需依赖 timeline 页或当前 patchset 过滤。归一化复用 `MrComment` 现有字段，补充 `is_deleted`、`last_resolved_status_change_time`、定位信息等。支持 API 的 snake_case 与已兼容的 camelCase 命名。

根状态按返回证据计算。DRAFT 和已删除根单独计数，已删除根下仍有可见的发布回复时以状态不明的讨论入口展示。发布状态明确且 `resolved=false` 的根计为未解决，`resolved=true` 的根计为已解决。发布或解决状态缺失时保留未知入口。`GLOBAL_COMMENT` 和 `INLINE_COMMENT` 均按云效的真实根解决状态处理。子节点的 resolved 不改变根状态，过期位置不影响是否解决。

每个根 ID 只生成一个索引项。记录原始文件、单行、关联版本与过期标志，并单列 API `location` 返回的当前可定位文件、行、版本。不明坐标或没有定位能力时给出明确状态。回复数量为 API 返回的全部后代节点数，首条与最新可见已发布回复按稳定时间和 ID 取摘要，回复为空时复用根摘要。草稿和删除内容不进入默认摘要。旧版缺少可选时间/定位字段时展示未知值。

JSON 独立于 snapshot，结构约定如下（示例仅含必要的示意字段）。

```json
{
  "version": 1,
  "ref": {"organization_id": "org", "local_id": 128, "repo": {"repository_id": "42", "display": "org/team/service", "source": "path"}},
  "head": {"patchset_biz_id": "PS_NEW", "commit_id": "abc123"},
  "fetched_at": "2026-12-21T08:00:00Z",
  "complete": true,
  "include_resolved": false,
  "counts": {"total_roots": 3, "unresolved": 1, "resolved": 1, "unknown": 0, "draft": 1, "deleted": 0},
  "threads": [
    {
      "root_comment_biz_id": "comment-root-1",
      "comment_type": "INLINE_COMMENT",
      "state": "OPENED",
      "resolved": false,
      "outdated": true,
      "file_path": "src/orders.py",
      "line_number": 90,
      "patchset_biz_id": "PS_OLD",
      "location": {"can_located": false},
      "reply_count": 2,
      "first": {"comment_biz_id": "comment-root-1", "preview": "需要验证重复调用。"},
      "latest": {"comment_biz_id": "comment-reply-2", "preview": "已补充测试，请复核。"}
    }
  ]
}
```

实际 `threads` 返回满足选择条件的全部索引项。preview 信息还携带可用的作者、创建与编辑时间。counts 互斥分类求和等于 total_roots，统计的是根讨论。MR detail 中的汇总评论数单独展示，只有确认语义一致的数值才用于一致性检查。JSON 缺失的可选位置、时间、状态使用 null 或约定的缺省项，未知解决状态以 null 表示。head 未能确定时为 null。

执行全量索引前校验返回容器是支持的列表形状，递归验证稳定 ID 和父子关系。真实空列表可得零讨论。无效形状、缺失 ID、冲突的重复节点或明确的截断/缺页迹象导致非零退出，且不给出伪装成完整结果的 JSON。相同讨论因 API 重复返回时，等价节点可按 ID 合并，冲突数据提示重读。

### 4. P0 批量定位与完整讨论读取

现有 `mr comments --comment` 扩展为可重复参数，ID 去掉首尾空白并保留首次出现顺序。`YunxiaoService.comments` 使用现有 `ListMergeRequestCommentsRequest.comment_biz_id_list` 发送唯一 ID 列表。一次请求范围限定同一个完整 MR selector。

遍历所有层级验证每个目标 ID 真实存在，按首次请求对应的根讨论排序。若多个 ID 属于同一根，仅展示一次完整讨论，并提示本次命中的 ID。原有按文件、类型、状态和 resolved 过滤依然传给 API，显式 ID 被过滤、找不到或响应不完整时报告缺失 ID、非零退出，避免模型把部分读取当成完整依据。没有指定 ID 时仍按原条件读取完整评论列表。

云效评论查询路径必须给出 organization、repository、localId。继续使用 MR selector 加评论 ID 的命令边界，URL 只接受既有支持的 MR URL，评论定位使用 API 返回的业务 ID。

### 5. P1 增量时间线与分页

使用现有 `build_timeline` 基于 patchset、每个根评论和回复、最新源 commit status 合成事件。`TimelineEvent` 的源身份为 `comment:<bizId>`、`patchset:<bizId>` 和 `commit_status:<sha>:<statusId或context>`。commit status ID 可用时优先使用，未提供 ID 时按 sha/context 合并为最新观察到的状态。保留原始事件时间、当前内容摘要和引发本次刷新命中的活动时间。

- `mr view ... --show timeline --timeline-page 2 --timeline-page-size 20` 从过滤后的完整事件集合选取一页。页码从 1 开始，给出任一分页参数即启用分页（缺省页为 1，大小为 20）。两个参数都缺省时展示全部选中事件。
- `mr view ... --show timeline --after <fetched_at> [--before <time>]` 根据可观测的时间刷新。没有显式 show 时，传入时间或分页参数等价于选择 meta,timeline。支持带时区的 ISO 8601，时间范围采用左闭右开 `[after,before)`。非法时间、逆序边界和不适用的参数组合在远端查询前失败。
- `fetched_at` 在本次第一个远端读取之前记录为 UTC 时间，精度取整到秒。作为下一次 `--after` 的安全起点，边界事件可能再次出现，由稳定源身份去重。时区统一比较，原始时间仍可展示。
- 仅有 before 时，按原始事件时间筛选。有 after 时，任意已知创建、编辑、解决状态修改、后代回复活动或 commit status 更新时间命中范围，均可进入刷新结果。旧根讨论在后代发生变化时重新可见，命中的子评论也保留唯一事件身份。
- 过滤命中的是 API 当前可观测的时间及当前内容。API 未提供的历史编辑正文、历史解决状态和 MR 状态变更时间无法回查。缺少明确时区且 API 契约无法解释的时间按未知处理。无可用原始时间的事件以未知时间组进入选中集合并计数，缺失的更新信息在 notes 中标记。
- 同一次命令完成所有相关读取，在本地统一过滤，按 UTC 原始时间、来源及稳定 ID 排序编号（未知时间组在末尾），再切页。页面边界包含筛选后的总数、当前页码和可直接使用下一页的命令。相同数据与时间范围的各页互不重叠。不同命令之间读取当前数据，新增或编辑可能改变页位置，用户可以通过固定 before 及稳定 ID 跟踪。客户端与服务器时钟存在明显偏差时选用更早的 after 或完整刷新。

最近活动按已知最近活动时间选取最多 8 条，独立于讨论索引。默认简览始终保留来自全量根讨论的未解决信息。增量刷新扫描当前评论树的全部层次，才能发现较早创建的评论被编辑或回复。评论 API 缺少时间筛选参数，客户端查询成本和输出成本将独立测量。

### 6. P1 卡点与评审闭环

MR detail 规范化补充 `allRequirementsPass`、`conflictCheckStatus`、评审意见以及可用的明确 mergeable 状态。简览展示服务端汇总值、可证实的阻塞原因及 head commit。显式 checks 查询可展开缺少的卡点依据。

复用配套宿主命令获取原生 CI 检查。参数从已解析 ref 和当前源 patchset 派生，显式传版本以复用当前读取结果。传给宿主的 repo 为现有解析后的 repository ID。

```shell
yunxiao mr checks 128 --organization org --repo 42 --patch-set PS_NEW --plain \
  --json patchSetBizId,latest,status,itemCount,checkList,checkRuns,checkStatInfo,commitStatuses,displayType
```

宿主通过 `GET .../changeRequests/{localId}/ciCheckList?patchSetBizId=...` 查询，返回 patchset 和原生检查字段。[CI 自动化检查 API](https://help.aliyun.com/zh/yunxiao/developer-reference/listchangerequestcichicklist-query-merge-request-ci-automated-check-list)

现有 `ListCommitStatuses` 继续作为最新源 commit status 的完整来源。以 `sha` 及可确认的 ID/context 关联原生 CI 中的 commitStatuses，将 required/invalid、状态、任务/构建链接、代码扫描指标及检查类型展示在同一 checks 区块。未能确认同一检查身份的项保留独立来源，避免把不同流水线合并或重复累计。Flow run 详情沿用可验证 URL 或显式 ID。API 给出的当前且未失效的必需项失败、等待或运行中均标为当前阻塞或未完成。latest=false、SHA 关联矛盾、无 required 属性或无效检查分别显示过期、未知或无效状态，当前检查结论依据当前有效项及 MR detail。

`allRequirementsPass` 为服务端卡点汇总。`HAS_CONFLICT`、卡点汇总 false、服务端明确不可合并和当前有效必需项未通过均构成可解释的阻塞，已合并或关闭的状态单独标记。与宿主采用一致的判定依据。服务端明确可合并且无已知矛盾，或待合并状态且卡点汇总通过、冲突检测明确无冲突时，报告对应观测到的合并条件。处于检测中/失败、证据互相矛盾或关键状态不足的情况标为未知，已证实阻塞优先。原生 CI 详情缺失或旧版本时单独显示未知/过期，合并条件的说明标明基于 MR detail 汇总或当前详细检查证据。

旧宿主明确缺少 `mr checks` 命令时仍可使用已有 commit status，标注原生卡点明细需要升级宿主。原生检查读取的实际权限、传输、远端接口缺失、无效响应等错误保留此前成功读取的数据并显示错误和未知卡点，显式 checks 读取以非零状态提示不完整。P0 简览及 version 1 snapshot 无需新宿主。

P1 写入入口使用以下约定。

```shell
yx-llm mr comment-edit 128 --repo org/team/service --comment ID --body-file reply.md
yx-llm mr resolve-comment 128 --repo org/team/service --comment ROOT_ID
yx-llm mr unresolve-comment 128 --repo org/team/service --comment ROOT_ID
```

`comment-edit` 支持非空 `--body` 或 `--body-file`（含标准输入 -），保持正文的完整换行。可编辑任意评论 ID，服务端负责权限和存在性。解决、重开动作使用已确认的根 ID，传入子 ID 时先读取其根讨论并给出正确的根 ID，写请求在目标不正确时停止。创建评论和评审意见使用既有入口。

调用宿主 `mr comment-edit <mr> <comment>`、`mr resolve-comment <mr> <comment>`、`mr unresolve-comment <mr> <comment>`，指定 `--json mergeRequestId,commentId,action,result,resolved`。子进程参数经 argv 传入，编辑正文通过宿主 `--body-file -` 的标准输入完整传递（统一 subprocess 边界支持可选 input）。宿主回执的 action 分别为 edit、resolve、unresolve，result 为业务确认的布尔值，resolved 在解决类动作中包含明确 true/false。通过本地 `yunxiao mr comment-edit --help` 探测配套版本能力，旧版本在新写入口发出写请求前给出升级提示。doctor 可报告此能力，普通读取无需额外探测。

回执确认后通过 `comments/list` 读回目标，核对 MR、ID 及被请求的字段。编辑若服务端以已知的等价正文包装返回，可按明确的正文提取规则核对，无法确认等价时展示回执及观察到的内容。真实服务移除正文末尾换行时保留未验证结果。成功结果包含目标、动作、已确认的状态和读回结果。回执缺失、写入超时或读回不一致时报告未验证结果并提供针对目标的读回命令，非零返回。写入只执行一次。已确认业务失败单独报告失败。编辑仅更新正文；解决和重开由宿主预读并携带原正文以兼容真实接口，扩展读回比较原正文和目标解决状态。云效未提供评论条件更新的版本参数，查询与更新之间存在并发窗口。

详情及命令构造和脱敏异常沿用 `YunxiaoApiClient` 与 `run_yunxiao`。常规文本回复、现有图片上传和 review 的调用路径继续使用当前契约。

### 7. P1 读取评测与 Skill

在实际改动前记录当前 main 的固定场景基准。复用 tests/fixtures 及 CLI 调用边界，让相同的命令解析、服务和渲染运行在替换宿主响应的离线环境。模拟固定时钟及分页/过滤参数。评测覆盖完整工作流，包括从首读到按 ID 再读取的所有命令和输出。

- 证据断言覆盖主题/head、完整未解决根 ID、旧版本锚点、准确回复数量、全部请求 ID、唯一事件/页、错误退出和未知检查状态。
- 记录 CLI 执行次数、宿主 subprocess 次数、fixture 中可计数的 API 请求次数、输入命令及 stdout/stderr UTF-8 字节。真实宿主一次调用可能发起多个 API 请求，两个指标分别报告。模拟原生宿主命令无法确认底层请求数时将其标为未知。
- Token 计数作为开发/评测依赖，可选固定 tokenizer（例如 o200k_base）。评测不调用模型或远端云效。P0 先建立最小完整性及请求次数回归用例，P1 扩充长描述、讨论密度、嵌套深度、页面边界、时间变化等输入组合。
- 使用相同 fixture/assertions 在可信本地 Git ref 的独立解释器或工作目录重放基准，允许旧版命令序列与新版不同。仅对证据完整的可比场景比较成本，修复缺失证据的场景独立记录。CI 对数据完整性及既有读取路径的 API 调用预算做确定性检查，记录 richer CI/写入流程的必要新增调用。最终提供实际结果，避免引用上游的节省比例作为本项目实测。

评测入口为仓库内 `uv run python -m evals --strict`，支持 `--baseline <ref>` 和 JSON 结果导出，可选 `--tokens` 启用开发环境的固定 tokenizer。CI 使用确定的离线场景及请求预算。基准比较使用评测程序管理的独立工作目录。

Skill 入口保留安装、完整 selector、默认简览、按需读取和第三方内容处理原则。新增 references/reading.md、reviews.md、publishing.md、checks-and-merging.md，分别负责阅读及增量刷新、评审与回复、发布（含现有图片评论、正文保真）、CI 卡点和授权后的合并流程。命令示例与实际帮助/输出模板一致，写入成功和未知状态采用上述回执约定。合并前根据当前源 head、卡点及冲突状态确认目标，并以宿主返回及最终 MR 状态核对结果。

## Risks / Trade-offs

- 默认 view 改为简览。迁移提示指向 `--show all`、`--show threads` 和 `mr snapshot --json`，更新 README、生成的命令以及 skill。完整 snapshot version 1 通过既有 fixture 的字节级回归验证。
- 根评论和子回复数量语义不同。索引采用自身可验证的根分类和完整子树，单独保留平台汇总值，异常形状显式失败。
- 云效的评论数据、检查及 patchset 为实时读取。head 和版本随结果标识，增量使用带重叠边界的抓取起点，历史状态由实际返回字段决定。
- P1 原生检查可能新增一次宿主读取及其仓库解析成本。简览使用现有卡点汇总和 commit status，明细通过显式 checks 获取并纳入评测。
- 宿主版本滞后、旧版兼容输出和不确定写响应影响评审闭环。新写入口探测配套能力，CI 读操作保留已知数据及诊断，写失败引导按 ID 查询确认。
- 长 MR 的全部未解决 ID 必须可见，极端情况下索引仍会较长。通过每项摘要及批量 ID 读取压缩重复正文。

## Migration Plan

1. 固定现有 main 的离线读取基准及 snapshot version 1 fixture。
2. P0 首先交付按需读取、简览、讨论索引和批量读取。此阶段沿用已安装的 yunxiao-cli，更新原有 view 使用说明及初步 skill 示例。
3. P1 扩展增量时间线及评测，同时完成配套宿主 change 的 CI/评论命令和结构化回执。宿主发布后接入 LLM 的显式原生 checks 与新写入口，验证两端的接口契约。
4. 完成 skill 引用文件、文档、CI 及兼容冒烟。版本回退可恢复原 view 实现及对应版本 skill，机器快照客户端继续使用 version 1。

## Open Questions

以下为实施时的契约核验任务，现有公开文档支持上述方案。使用专门的测试 MR 验证各类 patchset 的 CI 响应、`latest`、可选 required/invalid 属性、评论删除/草稿可见性及正文读回表示。若部署返回与公开契约不同，先记录真实响应差异并调整对应的 fixture 与规格。
