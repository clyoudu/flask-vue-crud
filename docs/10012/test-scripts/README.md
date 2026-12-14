# 书籍复本管理 QA 测试脚本

- 需求编号：10012
- 对应用例：`docs/10012/test-case.md`
- 状态：**已按第 1 轮维护（修正 TC-043 期望、TC-177 `%` 转义），语法检查通过，未执行**（被测实现 `d2e96eb`，含后端 `7bb39f8`；执行结果以 `docs/10012/test-result.md` 为准）
- 依赖：仅 Python 标准库与项目既有 Flask；不新增 pip/npm 依赖

## 脚本清单

| 脚本 | 覆盖用例 | 说明 |
| --- | --- | --- |
| `api_qa.py` | test-case 4.2～4.10、4.13、4.14 中标注 API 的 P0/P1 用例 | HTTP 黑盒；按 `nextCopyNo` 生成位置；自建 token 数据并在结束清理 |
| `concurrency_qa.py` | TC-240～TC-245、TC-247、TC-248 | 抢借/抢还同一复本、交叉批量借出、并发同编号新增、并发递增新增、混合写无 500 |
| `migration_qa.py` | TC-220～TC-226、TC-229、TC-230、TC-029 | `build` 生成旧结构 DB（8 书 21 复本 15 在库）；`verify` 校验迁移；`verify-restart` 校验幂等与序列不回退 |
| `seed_qa.py` | TC-227、TC-228 | 校验种子 8 书/21 复本/15 在库/6 借出/无流水；重启后不重复写入 |
| `persistence_qa.py` | TC-277 | 两阶段重启：书籍/复本/借出人/流水/`nextCopyNo` 一致 |
| `perf_qa.py` | TC-275、TC-276 | `seed` 生成 10k 书/100k 复本/200k 流水；`measure` 统计 P95（阈值 500ms） |
| `run_qa.sh` | 串联上述脚本 | 临时库 + `SEED_DEMO_DATA=0/1`；迁移/种子/性能使用独立库 |

UI 用例（导航、弹窗、按钮禁用、Toast/空态等）不入库为脚本：项目未声明 Playwright 依赖，执行时以 headless Chromium 驱动或手工走查，截图与日志归档到运行时证据目录。

## 运行方式

```bash
# 一键回归（API + 并发 + 重启持久化 + 迁移 + 种子）
QA_PORT=5001 bash docs/10012/test-scripts/run_qa.sh

# 保留临时 DB 与日志
QA_KEEP_TMP=1 bash docs/10012/test-scripts/run_qa.sh

# 追加性能抽样（10k/100k/200k）
QA_PERF=1 bash docs/10012/test-scripts/run_qa.sh

# 调整并发新增线程数（默认 100）
QA_ADD_THREADS=50 bash docs/10012/test-scripts/run_qa.sh

# 单独执行（需先手动启动后端，关闭种子）
python3 docs/10012/test-scripts/api_qa.py --base-url http://127.0.0.1:5001
python3 docs/10012/test-scripts/concurrency_qa.py --base-url http://127.0.0.1:5001

# 单独迁移验证
python3 docs/10012/test-scripts/migration_qa.py --mode build --db /tmp/legacy.db --state /tmp/m.json --force
# 以 BOOKS_DB_PATH=/tmp/legacy.db 启动后端后：
python3 docs/10012/test-scripts/migration_qa.py --mode verify --base-url http://127.0.0.1:5001 --state /tmp/m.json
```

## 前置条件

1. 10012 实现已交付 design 第 4、5、7 节（表结构、校验、16 个接口）；未交付时脚本保持“未执行”状态。
2. 已安装 `server/requirements.txt`；`python3 -m flask` 可用。
3. 测试环境设置 `TZ=Asia/Shanghai`（92 天窗口按本地自然日）；`run_qa.sh` 默认导出。
4. 端口可用；每个批次使用独立临时 DB，不触碰演示/共享数据库。

## 断言约定

- 错误提示按「HTTP 状态码 + 关键语义」断言；仅固定文案（删除确认、删除复本确认、删除书籍 409、借还结果提示）全文断言。
- 借出/还回部分失败为 HTTP 200 + `succeeded/failed` 清单；脚本按清单断言，不按整体状态码判定成功。
- 并发断言不变量（成功次数、唯一性、编号连续、无 500），不绑定耗时。
- 迁移用例直接检查 `books` 无 `total/available` 列、存在 `last_copy_no`；旧库由脚本按 10011 结构生成。

## 结果记录

执行后按 `docs/10012/test-case.md` 第 7 节要求，将轮次、版本、环境、命令、统计、缺陷与证据写入 `docs/10012/test-result.md`；证据归档到运行时证据目录并脱敏。
