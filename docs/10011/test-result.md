# 书籍管理测试结果

- 需求编号：10011「提供书籍管理能力」
- 仓库：flask-vue-crud
- 分支：`autowonder/10026/attempt-2/flask-vue-crud`
- 本轮轮次：**未执行**（不产生业务测试轮次；首次执行轮将记为第 1 轮）
- 记录时间：2026-12-11
- 记录角色：FB_QA

## 1. 被测版本

| 项 | 值 |
| --- | --- |
| 分支 HEAD | `08d889b9e3e8dfe091a3d41e9b9e85d157637d8f` |
| 远程同名分支 HEAD | `08d889b9e3e8dfe091a3d41e9b9e85d157637d8f`（本地引用；本轮 `git fetch` 因代理 `Proxy CONNECT aborted` 未能刷新） |
| 前端版本 | **实现未交付**：`client/src/components/Books.vue` 仍为 title/author/read 三字段原版；无 `client/src/api/books.js`、`BookFormModal.vue`、`QuantityModal.vue`、`ConfirmModal.vue` |
| 后端版本 | **实现未交付**：`server/app.py` 仍为内存 `BOOKS` 与 `GET/POST /books`、`PUT/DELETE /books/<id>`；无 `validation.py`、`storage.py`、7 个设计接口 |
| 文档基线 | PRD v1.1、design v1.0、prototype v1.1（均含于 08d889b） |

## 2. 测试环境

| 项 | 值 |
| --- | --- |
| 平台 | macOS（Darwin 27.0.0）/ arm64 |
| Python | 3.13.3（未安装 Flask，`import flask` 失败） |
| Node / npm | v24.22.1 / 11.19.1 |
| 前端依赖 | `client/node_modules` 不存在 |
| 数据库 | 未准备（实现未提供 SQLite 初始化） |
| 网络 | 访问 GitHub 失败：`Proxy CONNECT aborted` |

## 3. 本轮范围、数据与命令

- 本轮约定范围（协调器 Comment 10020）：基于 08d889b 的 PRD/原型/设计，产出测试大纲、AC-01～AC-20 用例与可执行脚本设计。
- 已交付：`docs/10011/test-case.md`（76 条用例）、`docs/10011/test-scripts/`（4 个黑盒脚本 + `run_qa.sh`）。
- 已执行的校验：脚本 `py_compile`、`bash -n`、ISBN 辅助函数 200 次抽样、用例与 AC 覆盖一致性（见 `evidence/script-check.log`）。
- 未执行的命令：`docs/10011/test-scripts/run_qa.sh`、`flask run`、`npm run dev`。原因见第 4 节。
- 数据来源：无真实运行数据；未使用 mock 代替验收。

## 4. 未执行原因（可执行范围核查）

1. **被测实现不存在**：当前分支只有文档提交，设计中的前后端代码（8 字段模型、搜索、借还、批量删除、SQLite 持久化、7 个接口）未交付，无对象可测。
2. **运行依赖未就绪**：Python 环境无 Flask / Flask-Cors，前端无 `node_modules`；即使启动旧版应用，也只能得到 3 字段旧接口，无法执行任何 AC 用例。
3. **本轮范围限制**：协调器明确本环节为开发前测试设计；按用例编写步骤约定，仅设计要求时进入交接，不将“尚未开发”表述为测试阻塞。

## 5. 用例执行统计

| 指标 | 数量 |
| --- | --- |
| 用例总数 | 76（TC-001～TC-110，含 N/A 记录 TC-108～TC-110） |
| 已执行 | 0 |
| 通过 | 0 |
| 失败 | 0 |
| 阻塞 | 0 |
| 未执行 | 76（全部：实现未交付与本轮范围限制） |

> 未执行不等于通过；本轮不对任何验收标准给出通过结论。

## 6. 本轮缺陷

无。

未执行任何用例，不产生缺陷记录；不生成虚假执行结果或截图。

## 7. 历史缺陷复测

| 历史缺陷 | 状态 |
| --- | --- |
| 无（本需求此前无测试轮次与缺陷记录） | 不适用 |

## 8. 剩余问题与限制

| 编号 | 问题 | 影响 | 建议/恢复条件 |
| --- | --- | --- | --- |
| O-01 | 前后端实现未交付 | 无法执行 AC-01～AC-20 | 开发交付 8 字段模型、7 接口、SQLite 与前端页面后，执行第 1 轮 |
| O-02 | 运行依赖未安装（Flask、node_modules） | 环境未就绪 | 测试前安装 `server/requirements.txt` 与 `client` 依赖 |
| O-03 | `git fetch` 代理失败 | 无法确认远程是否有更新交付 | 恢复网络或代理后 fetch，核对分支 HEAD 再执行 |
| O-04 | Q-01～Q-04（错误文案严格度、种子开关、非法日期参数、批删失败语义） | 影响断言口径 | 已记录于 `test-case.md` 8.2，请协调器裁决，不阻塞用例设计 |

## 9. 本轮结论

**未执行**：本轮为用例与脚本设计范围，无已交付的被测实现，未开展测试执行。

- 不判定为“通过”（未执行不能视为通过）。
- 不判定为“阻塞”：无本轮约定验收被环境阻断，属实现尚未交付的阶段限制，按设计范围交付并顺延执行。
- 恢复条件：O-01～O-03 解除后，以明确 commit 执行第 1 轮（`bash docs/10011/test-scripts/run_qa.sh` + UI 手工用例），并在本文件追加第 1 轮记录，保留历史。
