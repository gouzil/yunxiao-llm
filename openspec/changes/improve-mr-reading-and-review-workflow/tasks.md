## 1. P0 · 固定基准和现有兼容契约

- [x] 1.1 以当前 main（253aa63）固定可重复的 MR 读取场景及原命令序列，记录已确认的现有输出内容、宿主请求依赖及 version 1 snapshot JSON fixture。
- [x] 1.2 为拟议的区块读取预算、完整讨论根 ID、原有 selector 校验和无凭据访问建立离线断言，确保能够检测原方案缺失的证据。

## 2. P0 · 完整评论树与批量读取

- [x] 2.1 在规范化层补齐 API 字段别名、根/父 ID、版本与定位信息、删除/草稿/解决状态、最后编辑及解决状态变更时间，明确缺失值与有效 false/0 的区别，并保持 snapshot version 1 序列化投影。
- [x] 2.2 实现全范围评论树的响应形状和稳定 ID 校验、等价重复节点归并、异常归属/缺失/截断处理，增加合法空响应与错误响应 fixture。
- [x] 2.3 修改 `mr comments --comment` 及服务接口支持重复 ID 参数，使用现有 comment_biz_id_list 查询，校验每个目标、保持首次请求顺序和根树去重。覆盖单 ID、重复 ID、未知目标、原有过滤及深层回复。
- [x] 2.4 建立根讨论索引与指标准确性测试，覆盖全局/行内、旧 patchset、可用与不可用定位、已解决/未知/草稿/删除、回复总数、首条/最新发布回复摘要。
- [x] 2.5 实现 threads 文本和独立 version 1 JSON 渲染，包含完整选择结果、互斥分类计数、抓取起点与 head。验证无部分成功的 JSON、按 ID 展开命令及空列表语义。

## 3. P0 · 默认简览与按区块加载

- [x] 3.1 在 CLI 边界解析 `--show`、overview/all、threads 的 JSON/包含已解决选项、files page-size 及 Flow 参数组合，保证非法组合在发起远端请求前失败。
- [x] 3.2 重构 YunxiaoService.view 以按需执行区块的资源依赖并复用本次结果。复用源 patchset 与 repository ID 解析，识别未知 head。覆盖同一资源仅查询所需次数和已有 commit status 分页进度。
- [x] 3.3 补齐 P0 MR detail 的基础卡点汇总、冲突及服务端可合并字段，渲染默认简览（描述上限、最近 8 条、全量未解决 ID、评审和源检查），实现显式完整区块与继续读取命令，验证开放与已结束 MR 的不同读取依赖。
- [x] 3.4 回归 `mr view --show all`、单/多个区块、文件与 diff 分页、既有图片评论与评审命令，以及完整 snapshot JSON 的确定性和当前旧宿主兼容。按设计测量数值 repo 的 P0 读取预算。
- [x] 3.5 更新 P0 README 和 skill 的首读/全文读取示例，提供默认输出迁移方式，执行 P0 fixture 测试、类型和格式检查。

## 4. P1 · 增量 timeline

- [x] 4.1 为合成事件建立稳定源身份、UTC 时间比较、抓取起点和原始/活动时间数据，处理未知时间以及重复 status context。单元测试验证事件身份和确定排序。
- [x] 4.2 实现 `--after`、`--before` 的窗口校验、后代活动传播、编辑/解决状态刷新和默认区块选择，覆盖旧根的新回复、边界等时刻及当前正文语义。
- [x] 4.3 实现 `--timeline-page`、`--timeline-page-size`，在去重和筛选后切页并生成带相同 selector/参数的继续命令。验证首尾、空范围、未知时间组、相同输入各页不重叠及全量输出。
- [x] 4.4 使用固定时钟回放两次读取之间的评论更新，验证从第一次 fetched_at 刷新可以获得边界内的新增、编辑和状态变化，以及没有虚构的 MR 历史事件。

## 5. P1 · 云效原生 CI 卡点和评论处理闭环

- [x] 5.1 对齐 `yunxiao-cli` 的 `extend-mr-comment-and-check-commands` 变更。使用其本地构建的二进制验证 `mr checks`、`mr comment-edit`、解决/重开命令的帮助、字段和 loopback API contract。P0 及第四组任务可提前完成。
- [x] 5.2 基于 P0 已解析的 MR detail 字段，按设计完善合并条件的阻塞/未知/通过证据，并为原生 CI 明细合并准备统一状态模型。补齐服务端字段缺失、旧版本及已关闭/合并的回归用例。
- [x] 5.3 在显式 checks 读取中调用宿主原生 CI 命令，传递当前源 patchsetBizId、显式组织仓库，核对返回版本和 latest/sha，合并可确认为同一身份的 commit status 并支持保留扫描及流水线明细。
- [x] 5.4 验证原生检查的 required/invalid/未知状态、无记录、旧 head、重复来源、错误响应，以及旧宿主缺失功能时 legacy commit status 的降级行为，确保不错误报告合并就绪。
- [x] 5.5 在统一 subprocess/API 边界接入新宿主写命令和标准输入正文传递，检查结构化回执字段和本地能力探测，扩展 doctor 报告 P1 能力。
- [x] 5.6 实现 `mr comment-edit`、`resolve-comment`、`unresolve-comment`，处理完整 body、根 ID 验证、回执与真实评论读回。为成功、子 ID、空正文、业务拒绝、超时、无效回执、读回失败及旧宿主测试写入次数和恢复提示。

## 6. P1 · 读取评测与按需 skill

- [x] 6.1 实现 `evals` 离线重放入口、固定时钟和证据断言，覆盖大 MR、讨论密度、回复深度、分页边界、增量编辑/解决及完整性错误场景。
- [x] 6.2 实现可信本地 Git ref 的对比运行和可比任务统计，输出 CLI、宿主次数、已知底层请求、字节及可选固定 tokenizer Token 数，独立标记原基准证据缺失与未知 API 计数。
- [x] 6.3 记录 P0/P1 同证据场景的实际测量值，添加离线严格评测到现有 Python CI，验证请求预算/证据退化时失败的行为。
- [x] 6.4 缩短 `skills/yunxiao-conversation/SKILL.md`，建立 reading、reviews、publishing、checks-and-merging 引用，补充讨论索引、增量读取、CI、body 保真、图片部分成功、评论回执及最终状态验证示例。
- [x] 6.5 更新 README、安装与迁移说明、P1 能力的宿主要求及常用命令，检查 skill 引用齐全且匹配 CLI help/output。

## 7. 跨仓库联调与验收

- [x] 7.1 运行本仓库的 `uv run pytest -q`、`uv run ty check`、`uv run prek run --all-files` 和读取评测。使用旧宿主与配套新宿主执行扩展冒烟及 loopback fixture 集成。
- [x] 7.2 使用测试 MR 验证原生 CI/源 patchset 对应关系、完整评论树和时间字段，核对编辑及解决操作的业务回执与读回（写入使用明确指定的测试目标）。
- [x] 7.3 核对实际命令、JSON、调用依赖、异常及 fixture 证据与两个 OpenSpec change 的契约一致，记录环境和宿主功能版本供后续发布使用。

本轮使用本地 fixture 和用户指定真实 MR 完成验收。实际源版本、原生 CI、MR 链接、草稿索引、增量时间线、正文编辑、解决/重开及草稿清理已验证。多层发布讨论由离线 fixture 覆盖，其他作者评论的写入权限未作在线验证。
