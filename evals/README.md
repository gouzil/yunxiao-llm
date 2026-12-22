# MR 读取评测

P0 基准使用 main `253aa63`、固定 `tests/fixtures` 数据和数值 repo selector `platform/42`。
实际 CLI 入口通过模拟 yunxiao subprocess 重放。

| 命令 | 原宿主请求数 | 原输出 UTF-8 字节 |
| --- | ---: | ---: |
| mr snapshot --json | 5 | 2326 |
| mr view | 6 | 2402 |
| mr view --show meta | 6 | 665 |
| mr comments --comment CRMC_a8317c | 1 | 515 |

`tests/fixtures/snapshot_v1.json` 是该基准 CLI 的原始 JSON stdout。
P0 固定输入的开放 MR 简览请求数为 4，meta 为 2，description 为 1，
threads 为 2，timeline 为 3，files 为 2，actions 为 0。
新旧简览的证据范围有差异，完成相同证据的场景需要单独比较。

## P0/P1 联合评测

```bash
uv run python -m evals --strict
uv run --with tiktoken==0.12.0 python -m evals --strict --baseline 253aa63 --tokens
```

本地 Python 3.14.3，固定 fixture 和 UTC 时钟，使用 `tiktoken==0.12.0` 的 `o200k_base`。
当前 13 个场景全部通过完整性断言和请求预算。双方均取得同一任务所需证据的 7 个场景汇总如下。

| 指标 | 基准 `253aa63` | 当前 P0/P1 | 降幅 |
| --- | ---: | ---: | ---: |
| CLI 命令次数 | 9 | 7 | 22.2% |
| yunxiao 子进程次数 | 33 | 15 | 54.5% |
| 已知 API 请求次数 | 33 | 15 | 54.5% |
| 命令及输出字节数 | 39,590 | 14,277 | 63.9% |
| Token 数 | 9,642 | 4,000 | 58.5% |

另有 6 个场景在基准版本缺少必要证据或失败行为，当前已满足断言。

- `threads-json` 完整根分类、旧版本定位及回复摘要。
- `incremental` 根据时间边界识别旧评论活动。
- `timeline-page` 精确的事件身份和连续页面边界。
- `native-gates` 指定源版本的原生卡点阻塞证据。
- `missing-comment` 和 `malformed-threads` 显式目标缺失及不完整评论响应的错误行为。

以上成本统计覆盖评测命令及其 stdout、stderr，原生宿主模拟命令的底层 API 次数标为未知。
本地真实宿主的 HTTP 请求和写入契约另由下面的联调脚本验证。

## 跨仓库本地端到端联调

宿主旧代码基准为 `yunxiao-cli` 的 `541cfb2`，新宿主为同一 change 的本地实现。
在本项目根目录可通过相邻的 `yunxiao-cli` 仓库复现（Go 1.26.1，darwin/arm64 验证）。

```bash
work_dir="$(mktemp -d)"
mkdir -p "$work_dir/old-src" "$work_dir/old" "$work_dir/current"
git -C ../yunxiao-cli archive 541cfb2 | tar -x -C "$work_dir/old-src"
(cd "$work_dir/old-src" && go build -o "$work_dir/old/yunxiao" ./cmd/yunxiao)
(cd ../yunxiao-cli && go build -o "$work_dir/current/yunxiao" ./cmd/yunxiao)
uv run python scripts/smoke-mr-workflow.py \
  --host "$work_dir/current/yunxiao" --legacy-host "$work_dir/old/yunxiao"
PATH="$work_dir/current:$PATH" ./scripts/smoke-extension.sh
```

使用实际构建的 Go 进程、安装的 `yunxiao llm` 扩展和本地 HTTP fixture，已验证：

- 旧宿主上的 P0 简览、完整讨论索引、批量评论读取、version 1 snapshot 和 legacy checks，以及 P1 能力报告和写入前的升级提示。
- 新宿主选择正确的源 patchset，读取原生 CI、合并 commit status 并判断卡点。
- 编辑、解决、重新开启的三次独立 PUT payload，解决类操作携带查询所得原正文，标准输入的 Unicode、CRLF 和末尾换行保真、结构化回执与目标读回。
- 子回复 ID 的解决操作在发出 PUT 前失败，以及扩展进程环境的 PAT 隔离。

本地 Python 3.12.13 与 3.13.12 分别通过 133 个测试，13 个严格评测场景通过。
Go 通过 CI 使用的 `go test -tags=acceptance ./...`（156 个测试），两仓库类型、静态和提交前检查均通过。

## 真实云效验证

使用用户指定的 MR 与配套宿主的本地构建完成在线验证，记录以下真实接口差异和结果。

- MR 详情的 `detailUrl` 是 MR 链接，`webUrl` 可指向仓库。CI 检查接口实际使用 snake_case 字段，宿主将已知字段转换到约定的 camelCase，源版本、失败检查、构建链接和统计均成功读回。
- 仅发送 resolved 的更新请求被服务端以 HTTP 400 拒绝。携带预读原正文的解决及重开命令均取得明确成功回执并读回相同正文和目标状态。
- 含 CRLF 和末尾换行的编辑中，服务端保留内部换行但去掉了最后的换行，严格读回返回未验证。无尾部换行的多行编辑和已解决草稿的再次编辑均通过精确验证。
- 临时草稿的索引、按 ID 读取、重复 ID 去重、缺失 ID 失败和增量活动均已验证。测试结束后删除草稿，完整讨论索引计数回到零，MR 状态和源版本保持原值。

真实写入限于临时草稿。多层发布讨论由离线 fixture 覆盖，其他作者评论的写入权限未作在线验证。评论接口缺少版本条件，解决状态更新的读取和 PUT 之间存在并发编辑窗口。
