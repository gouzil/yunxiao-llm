## MODIFIED Requirements

### Requirement: 合并请求概览渲染

系统 SHALL 将默认 Codeup MR 概览渲染为适合 Agent 首读的简览，包含 MR 标识、当前源 head、有限描述、当前状态/评审意见、卡点汇总、最近活动、未解决讨论索引及可执行的进一步读取命令。

#### Scenario: 请求合并请求概览

- **WHEN** 用户运行 `mr view <localId> --repo <repo>` 或显式 `--show overview`
- **THEN** 输出包含 MR ID、完整仓库 selector、标题、可用 URL、作者、当前状态、源分支、目标分支、更新时间、抓取起点、可用时的标签及当前源 patchset/commit
- **AND** 默认描述最多展示 800 字符，最近活动最多展示 8 条，完整列出未解决及状态未知的讨论入口，并提供全文展开命令
- **AND** 展示评审状态、服务端卡点汇总和已知冲突状态，开放 MR 展示最新源 commit 的检查摘要

#### Scenario: 请求完整显式区块

- **WHEN** 用户运行 `mr view <localId> --repo <repo> --show all`
- **THEN** 输出包含元信息、完整描述、当前状态、评审状态、合成 timeline、变更文件及检查、讨论索引和后续动作
- **AND** 默认展示完整 timeline 事件集合，继续使用文件展示数量参数控制变更文件输出

#### Scenario: 合并请求存在可用下一步动作

- **WHEN** 简览或显式区块包含可进一步读取的证据
- **THEN** 输出包含使用同一完整 selector 的评论、变更文件、diff 或 checks 读取命令
- **AND** 用户显式选择 actions 或全部区块时可获取普通评论、行内评论及提交评审意见的命令模板

### Requirement: Comments and patchsets timeline 渲染

系统 SHALL 基于可回查的云效顶层评论及其嵌套回复、patchset/commit 和当前源 commit status 数据合成按时间排序的 timeline。事件具有稳定来源身份，历史状态依据可查询的真实证据。

#### Scenario: 评论和 patchset 可用

- **WHEN** `mr view` 渲染合成 timeline
- **THEN** 每个事件包含来源、稳定源 ID、可用时间戳、可用 actor、摘要及正文或详情的展开命令

#### Scenario: 评论包含嵌套回复

- **WHEN** 云效评论响应包含任意层级的回复
- **THEN** timeline 为每个根及回复生成独立事件，使用各自的评论 ID 生成可读取完整根讨论的命令

#### Scenario: 只有当前 MR 状态可用

- **WHEN** MR detail 只提供当前状态、当前评审意见或当前卡点状态
- **THEN** 系统在概览区渲染这些当前快照字段，合成 timeline 仅包含可查询的实际来源事件

#### Scenario: 状态历史不可回查

- **WHEN** 云效 API 缺少按 MR 查询的原生状态变更历史
- **THEN** 输出标识为基于评论、patchset 与当前 commit status 的合成 timeline

#### Scenario: 使用抓取起点增量刷新

- **WHEN** 用户执行 `mr view ... --show timeline --after <fetched_at>`，旧评论或其后代在该边界之后被编辑、回复或变更解决状态
- **THEN** 系统扫描完整评论树，返回命中的旧根及各自命中的事件，保留原始创建时间、引发刷新的时间、稳定 ID 和当前正文摘要
- **AND** 已知 patchset 和 commit status 进入对应时间范围时也可被刷新
- **AND** 正文或状态属于当前可观测证据，无法回查的历史版本明确标注

#### Scenario: 时间边界与未知时间

- **WHEN** 用户指定带时区的 `--after` 或 `--before`
- **THEN** 系统以统一时间比较，after 边界包含，before 边界排除
- **AND** 仅指定 before 时依据原始事件时间。有 after 时依据已知的创建/编辑/解决/回复或更新活动时间命中窗口
- **AND** 时间未知的事件明确标记，缺失更新信息报告在 notes 中

#### Scenario: 分页读取 timeline

- **WHEN** 用户选择 timeline 并指定 `--timeline-page N` 或 `--timeline-page-size S`
- **THEN** 系统在完整事件集合上完成筛选、去重、稳定排序和编号后切页，输出总选中数、边界及下一页命令
- **AND** 相同数据源和范围下各页互不重叠，起始编号连续
- **AND** 未指定分页参数的显式 timeline 展示全部匹配事件

#### Scenario: 无法接受的时间或分页参数

- **WHEN** 用户输入非法时间、after 不小于 before、非法页号或不含 timeline 的显式区块使用分页/时间筛选
- **THEN** 系统在远端请求前报告参数错误，并提示有效的 timeline 命令

### Requirement: 渐进式上下文加载

系统 SHALL 在服务边界根据选择的区块执行必要的查询，控制默认输出大小，并提供评论、文件和 diff 的显式展开方式。

#### Scenario: 合并请求上下文过大

- **WHEN** 评论、描述或变更文件超出简览的默认输出预算
- **THEN** 输出截断标识和后续读取命令，未解决及状态未知根讨论的稳定 ID 不受最近活动数量限制

#### Scenario: 用户展开特定上下文区域

- **WHEN** 用户选择仅 meta、description、threads、timeline、files、checks 或 actions 中的一个或多个区块
- **THEN** 系统查询所选区块依赖的资源，输出请求区块和关联回 MR 的必要元信息
- **AND** 多个区块共享的查询在本次命令内复用

#### Scenario: 用户展开评论、文件页或 diff hunk

- **WHEN** 用户执行 `mr comments`、`mr files` 或 `mr diff-start` 的范围展开命令
- **THEN** 系统渲染所请求的评论、文件或 hunk 范围，携带关联 MR 和位置的元信息及下一步读取命令

#### Scenario: 仅请求元信息或描述

- **WHEN** 用户执行 `mr view ... --show meta` 或 `--show description`
- **THEN** 系统只读取元信息及 meta 所需的版本身份或描述所需的 MR 详情，无 comments、status、change tree、compare 和 Flow 请求

#### Scenario: 默认简览的资源范围

- **WHEN** 用户执行默认 `mr view`，且没有显式 Flow 参数
- **THEN** 系统获取 MR detail、patchset、全范围评论和开放 MR 最新源 commit status
- **AND** 变更文件树和 Flow run 明细在对应的显式读取入口加载

#### Scenario: 用户选择错误区块或 JSON 组合

- **WHEN** 用户指定未知区块、空选择、不合法的 overview 组合、在非单独 threads 区块使用 `--json` 或在未选择 threads 时使用 `--include-resolved`
- **THEN** 系统在发起远端请求前返回校验错误

### Requirement: Commit status checks 摘要

系统 SHALL 使用合并请求最新已确认源 patchset 的 commitId 查询 Codeup commit status。P1 的显式 checks SHALL 补充该 patchset 的原生 MR CI 检查及可解释的卡点证据。Flow 详情作为有明确关联的补充。

#### Scenario: 最新 MERGE_SOURCE patchset 存在 commitId

- **WHEN** 系统通过 patchset 列表找到最新的 MERGE_SOURCE 或已兼容的 SOURCE 版本及 commitId
- **THEN** 系统使用该 commitId 查询 Codeup commit status 列表，并输出可追溯的 head 和 patchset

#### Scenario: 最新源版本不明

- **WHEN** 最新源版本或其 commitId 无法确认
- **THEN** 系统标识相应证据未知，仅在存在明确的源版本与 commitId 时发起相应检查查询

#### Scenario: commit status 可用

- **WHEN** Codeup commit status 列表返回 status items
- **THEN** checks 展示 context、state、description、targetUrl 和更新时间，链接可用时提供打开或展开详情的命令

#### Scenario: commit status 不存在

- **WHEN** 最新源分支 commit 没有返回 commit status
- **THEN** 读取成功，并报告该 commit 暂无 commit status，流水线结果依据其他返回证据确定

#### Scenario: Flow 详情可补充

- **WHEN** 用户显式读取 checks，commit status 的 targetUrl 可识别为 Flow run 链接或用户显式给出 pipeline/run ID
- **THEN** 系统依据现有的 best-effort 行为读取并展示 Flow 详情

#### Scenario: Flow 详情无法稳定关联

- **WHEN** 系统无法从 commit status targetUrl 或显式 pipelineId 解析 Flow run
- **THEN** 系统保留 Codeup commit status checks，标识 Flow 明细不可用

#### Scenario: 读取当前版本的 CI 卡点明细

- **WHEN** 用户显式执行 `mr checks ...` 或 `mr view ... --show checks`，且配套宿主可用
- **THEN** 系统向宿主传递该源 patchset 的 business ID，获取原生 gate/checkRun/commitStatuses 等数据
- **AND** 输出当前必需项的运行结果、失效标记、构建链接、扫描指标及明确的证据来源
- **AND** 对可确认同一身份的 commit status 合并信息，旧版本、未知字段和失效项明确标记，当前合并条件依据当前有效项及 MR detail

#### Scenario: 合并条件由真实证据判断

- **WHEN** MR detail 或当前 CI 检查存在明确冲突、未通过的卡点、必需检查未完成或已终止的 MR 状态
- **THEN** 系统展示对应原因。检查未知、检测中、响应缺失和过期版本与已通过状态可区分
- **AND** 服务端明确合并状态或待合并并卡点通过、无冲突等确认证据在无已知矛盾时才提供正面合并条件结论，并展示证据范围

#### Scenario: 原生检查能力缺失

- **WHEN** 宿主版本不支持原生 checks 命令
- **THEN** 系统展示已有 commit status、原生卡点明细不可用状态及升级提示

#### Scenario: 原生检查读取失败

- **WHEN** 新宿主的检查查询因权限、传输或 API 错误失败
- **THEN** 系统报告已取得的状态、错误分类及明细不完整，显式 checks 非零返回

### Requirement: 嵌套评论线程渲染

系统 SHALL 保留云效评论 API 返回的完整父子层级。支持按单个或多个稳定 ID 读取完整讨论树，忽略重复输出的等价根。

#### Scenario: API 返回多层评论树

- **WHEN** 评论响应包含根评论、一级回复和更深层回复
- **THEN** `mr comments` 输出包含每个节点的评论 ID、完整正文及可用元信息，以稳定编号或缩进表达父子关系

#### Scenario: 按子评论 ID 展开线程

- **WHEN** 用户通过 `mr comments <localId> --repo <repo> --comment <commentBizId>` 请求任意层级的回复且 API 返回所属树
- **THEN** 输出展示该完整根讨论并标记目标 ID，原始和后续回复可见

#### Scenario: 评论没有回复

- **WHEN** 评论响应只包含根评论
- **THEN** 系统展示根正文，回复数量为零

#### Scenario: 一次读取多个评论 ID

- **WHEN** 用户多次传入 `--comment`，其中包含同一根的多个子节点
- **THEN** 系统按首次出现顺序向当前 MR 查询去重后的 ID 列表
- **AND** 逐一确认请求 ID 存在，按请求顺序展示命中的根讨论，每个根完整输出一次

#### Scenario: 批量目标不存在或不在响应中

- **WHEN** 任一显式目标 ID 无法在当前 MR 的返回树中找到，包含被附加过滤器排除的情形
- **THEN** 系统报告缺失 ID，出口为非零状态，并在验证全部目标前暂缓输出正文

## ADDED Requirements

### Requirement: 全范围未解决讨论索引

系统 SHALL 从 MR 全范围根评论树建立讨论索引，使用服务端根状态和稳定业务 ID，并提供文本与独立 version 1 JSON。

#### Scenario: 讨论来自旧 patchset 或早期活动

- **WHEN** 未解决讨论不在最近活动或已位于旧 patchset
- **THEN** 默认简览和 `--show threads` 仍展示该根 ID、resolved、过期标志、类型、原始定位、patchset、回复数量、首条及最新可见回复摘要
- **AND** API 返回当前定位信息时单独保留，提供按根 ID 展开命令

#### Scenario: 根讨论状态分类

- **WHEN** API 同时返回已发布未解决/已解决、草稿、已删除及未知状态的根讨论或其子节点
- **THEN** 系统依据根状态计算互斥分类及总根数，回复的 resolved 不改变根状态
- **AND** 默认公开未解决和未知状态索引保留未知项，已解决根可通过 `--include-resolved` 展示
- **AND** 草稿及已删除根单独计数，已删除根下有可见发布回复时展示带未知状态的入口，其已删除或草稿正文不进入默认摘要

#### Scenario: 请求机器可读讨论索引

- **WHEN** 用户运行 `mr view ... --show threads --json`
- **THEN** 系统返回单个 JSON 对象，包含 version、ref、head、fetched_at、complete、include_resolved、counts、threads 和可用 notes
- **AND** 每个索引项包含根 ID、状态、原始位置、过期/当前定位信息、reply_count 及首条与最新回复的稳定 ID 和摘要
- **AND** counts 的根分类之和等于 total_roots，未知解决状态可区分，输出包含所有符合选择条件的根

#### Scenario: 全范围评论数据完整性无法验证

- **WHEN** 全量评论响应形状非法、必需业务 ID 缺失、重复 ID 的节点内容或归属冲突，或者存在明确截断/缺页迹象
- **THEN** 系统非零退出并指示问题，禁止输出 complete=true 的讨论索引

#### Scenario: 真实空评论列表

- **WHEN** 全范围查询返回合法空列表
- **THEN** 系统返回完整的零根索引及明确的空列表

### Requirement: 稳定的机器快照与抓取起点

系统 SHALL 保留 `mr snapshot --json` version 1 的完整数据和确定性输出。新的简览、讨论与时间线读取 SHALL 提供 UTC 抓取起点及相应的观察身份。

#### Scenario: snapshot 消费者读取完整数据

- **WHEN** 用户执行 `mr snapshot ... --json`
- **THEN** 输出 version 1 的 MR 概览、patchsets、base/head、完整嵌套评论和 checks，采用既有字段和稳定排序
- **AND** 相同输入在现有 fixture 中得到相同 JSON，查询序列不包含文件树及新宿主的 CI 依赖

#### Scenario: 首读和刷新交接

- **WHEN** 用户读取简览、讨论索引或 timeline
- **THEN** 输出 UTC `fetched_at`，时间在本次首个远端资源读取之前生成且向下取整至秒
- **AND** 使用该值作为 after 时允许边界事件再次出现，稳定源身份可供读取方去重
