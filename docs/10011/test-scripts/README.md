# 书籍管理 QA 测试脚本

- 需求编号：10011
- 对应用例：`docs/10011/test-case.md`
- 状态：**设计完成，仅通过语法检查，未执行**（实现尚未交付）

## 脚本清单

| 脚本 | 覆盖用例 | 说明 |
| --- | --- | --- |
| `api_qa.py` | TC-010～TC-020、TC-030～TC-038、TC-041、TC-050～TC-056、TC-060～TC-068、TC-070～TC-080、TC-100、TC-101、TC-104、TC-107 | HTTP 黑盒用例；自建唯一数据并清理 |
| `concurrency_qa.py` | TC-090、TC-091、TC-092 | 并发借出/还回不变量 |
| `persistence_qa.py` | TC-093 | 两阶段重启持久化验证 |
| `perf_qa.py` | TC-102 | 1 万条数据下列表/搜索 P95 |
| `run_qa.sh` | 串联 API、并发、持久化 | 临时 DB 启动、重启、清理 |

仅使用 Python 标准库，不新增项目依赖。

## 运行方式

```bash
# 一键回归（API + 并发 + 重启持久化）
bash docs/10011/test-scripts/run_qa.sh

# 指定端口
QA_PORT=5002 bash docs/10011/test-scripts/run_qa.sh

# 保留临时 DB 与日志
QA_KEEP_TMP=1 bash docs/10011/test-scripts/run_qa.sh

# 单独执行（需先手动启动后端）
python3 docs/10011/test-scripts/api_qa.py --base-url http://127.0.0.1:5001
python3 docs/10011/test-scripts/concurrency_qa.py --base-url http://127.0.0.1:5001

# 性能抽样（服务需与 --db-path 指向同一 DB）
python3 docs/10011/test-scripts/perf_qa.py --db-path /tmp/qa_books.db
```

前置条件：

1. 后端已实现 design.md 第 5、7 节接口，`server/requirements.txt` 依赖已安装。
2. `run_qa.sh` 通过 `BOOKS_DB_PATH` 指定临时库、`SEED_DEMO_DATA=0` 关闭种子数据；若实现不支持该环境变量，API 用例仍依靠唯一 token 隔离，但 UI 计数类断言需人工筛选。
3. 用例只断言 HTTP 状态码与关键语义；PRD 中错误提示为“示例”，不逐字断言。

## 结果记录

执行后按 `test-case.md` 第 7 节要求，将轮次、版本、统计、缺陷与证据写入 `docs/10011/test-result.md`。
