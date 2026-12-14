# 书籍复本管理技术设计

- 需求编号：10012「添加书籍复本管理」
- 仓库：flask-vue-crud
- 分支：`autowonder/10047/attempt-3/flask-vue-crud`
- 设计基线：`a2b78c272f8bd66831243f4c7e2db0f8d7599b78`
- 输入：`docs/10012/prd.md`（v1.1）、`docs/10012/prototype.md`、`docs/10012/prototype.html`
- 版本：v1.1（2026-12-14，返工修订：复本编号严格不复用，变更摘要见第 15 节）

## 1. 需求与验收标准引用

本设计实现 `docs/10012/prd.md`（v1.1）的 FR-01～FR-12、第 7 节业务规则与 AC-01～AC-33，不新增、不删减需求范围。

- 界面：顶部导航两项、书籍列表改造、复本二级页、全局操作流水页（原型 `docs/10012/prototype.html`）。
- 数据：复本实体、操作流水、书籍 total/available 改为只读派生、8 本存量书迁移。
- 规则：复本编号与位置、借出/还回/禁用/启用、禁用禁借禁还、批次流水、92 天查询窗口、书籍删除约束。
- 非功能：持久化（NFR-01）、借还原子性与并发唯一（NFR-02）、P95 ≤ 500ms（NFR-03）、浏览器兼容（NFR-04）、服务端校验与错误不泄露（NFR-05）。

PRD 12.3 七项实现级默认值逐项确认见第 12 节；PRD v1.1 已将复本编号统一为「历史已用最大编号 +1，删除不回收不复用」（5.2/6.5/7.4-1/12.3-6、AC-05，新增 AC-33），本设计按该口径实现，见 4.6.2/4.6.3。

## 2. 现状、目标、范围与约束

### 2.1 现状（代码依据）

| 模块 | 现状 | 位置 |
| --- | --- | --- |
| books 表 | 存 `total`、`available`，`CHECK(total>=1)`、`CHECK(0<=available<=total)` | `server/storage.py:22-40` |
| 数量借还 | `POST /books/<id>/borrow|return` 接收 `quantity`，单条条件 UPDATE | `server/app.py:133-151`、`server/storage.py:256-283` |
| 删除书籍 | 直接删除，不检查借出；批量删除逐条删除 | `server/storage.py:232-253` |
| 校验层 | 新增/修改强制 `total`、`available`；ISBN/日期/文本校验 | `server/validation.py:127-144`、`190-199` |
| 书籍 JSON | `id,title,isbn,author,publisher,publishDate,status,total,available` | `server/storage.py:130-141` |
| 前端书籍页 | 8 列 + 操作，书名纯文本，借还走数量弹窗，按钮以 `available/total` 判断 | `client/src/components/Books.vue:124-166`、`338-342` |
| 书籍表单 | 含总数/在库数字段与校验 | `client/src/components/BookFormModal.vue:111-138` |
| 数量弹窗 | 借出/还回数量输入 | `client/src/components/QuantityModal.vue:22-35` |
| 路由/导航 | 仅 `/`（Books）与 `/ping`；导航仅“书籍管理” | `client/src/router/index.js:7-18`、`client/src/App.vue:6-11` |
| API 封装 | 7 个书籍接口、统一 `extractError` | `client/src/api/books.js:24-50` |
| 前端校验 | 含 total/available 与借还数量校验 | `client/src/utils/bookValidation.mjs:77-115` |
| 测试 | 后端 unittest 依赖 total/available 与数量借还；前端 node:test 依赖数量校验 | `server/tests/test_books.py:52-68`、`360-400`；`client/tests/bookValidation.test.mjs` |

无复本、无流水、无借出人实体；无 `GET /books/<id>`。

### 2.2 目标

1. 新增 `copies` 与 `flows` 两张表，书籍 `total/available` 改为按复本实时派生，新增 `borrowed` 派生字段供借还按钮判断。
2. 提供复本列表/新增/修改/删除、复本借出/还回/禁用/启用、复本流水、全局流水查询、书籍删除约束的 JSON API，服务端完成全部校验与原子更新。
3. 前端新增复本二级页 `/books/:id` 与操作流水页 `/flows`，改造书籍列表、书籍表单与导航，移除数量借还弹窗。
4. 存量书籍与 8 本种子书按 `total/available` 一次性迁移为复本，迁移幂等、可回滚。
5. 保持 Flask + SQLite + Vue 3 + Vite + Bootstrap 5 技术栈与现有运行方式，不引入 ORM、状态管理库、UI 框架或新依赖。

### 2.3 范围

- 包含：上述表结构与迁移、后端接口与校验、前端页面/组件/路由、后端单元测试与前端校验单测的调整、种子数据。
- 不包含：用户登录与权限、预约/借期/续借/罚金、扫码硬件、流水导出/报表/通知、书籍列表分页、多租户（PRD 2.2）。

### 2.4 约束

- 沿用现有响应风格 `{"status":..., "message":...}`、错误体 `{"status":"error","message":...,"errors":{...}}` 与 HTTP 语义（400/404/409/500）。
- 前端沿用 Options API（与现有组件一致）、Bootstrap 5 CSS、自管理 `v-if` 弹窗，不引入 Bootstrap JS。
- SQLite 使用 Python 标准库 `sqlite3`；不新增 pip/npm 依赖。
- 本期无鉴权，操作人自由文本；流水只读。
- 现有 `GET /ping`、`Ping.vue` 保持不变。

## 3. 总体方案、模块边界与关键取舍

### 3.1 架构

```mermaid
flowchart LR
  subgraph Browser
    APP[App.vue 导航两项]
    BOOKS[Books.vue 书籍列表]
    COPIES[BookCopies.vue 复本二级页]
    FLOWS[Flows.vue 操作流水]
    MODALS[BookFormModal / BorrowReturnModal<br/>CopyFormModal / CopyStatusModal<br/>CopyFlowModal / ConfirmModal]
    APIJS[api/books.js]
    UTIL[bookValidation.mjs / datetime.mjs]
  end
  subgraph Server
    FLASK[app.py 路由与错误处理]
    VAL[validation.py 校验]
    STORE[storage.py SQLite 访问与迁移]
  end
  DB[(books.db: books / copies / flows)]

  APP --> BOOKS
  APP --> COPIES
  APP --> FLOWS
  BOOKS --> MODALS
  COPIES --> MODALS
  FLOWS --> UTIL
  MODALS --> APIJS
  BOOKS --> APIJS
  COPIES --> APIJS
  FLOWS --> APIJS
  APIJS -->|HTTP JSON| FLASK
  FLASK --> VAL
  FLASK --> STORE
  STORE --> DB
```

### 3.2 模块边界

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `server/app.py` | 路由、参数解析、编排校验/存储、HTTP 状态与 JSON、全局错误处理、CORS | 业务规则细节、SQL |
| `server/validation.py` | 书籍/复本/流水字段规范化与校验、位置格式、操作人/备注、批量清单、查询参数与 92 天校验 | 数据读写 |
| `server/storage.py` | 表结构、连接、迁移、种子数据、书籍/复本/流水读写、原子借还、级联删除、事务 | HTTP 语义 |
| `client/src/api/books.js` | 全部接口封装（书籍、复本、流水）、统一 baseURL 与错误提取 | 页面状态 |
| `client/src/App.vue` | 顶部导航“书籍管理/操作流水”、当前项高亮、路由出口 | 业务逻辑 |
| `client/src/components/Books.vue` | 书籍列表、搜索、批量删除、书名入口、借还弹窗入口 | 复本页内部逻辑 |
| `client/src/components/BookCopies.vue` | 复本二级页：书籍信息、统计、复本表格、全部复本操作入口 | 弹窗内部校验细节 |
| `client/src/components/Flows.vue` | 全局流水查询条件、结果、分页 | 单复本流水弹窗 |
| 弹窗组件 | 表单/确认/流水/借还选择的可视与本地校验 | 调用接口（由页面容器负责） |

### 3.3 关键取舍

| 取舍 | 选择 | 理由（代码/PRD 依据） |
| --- | --- | --- |
| total/available 存储方式 | **不落库，查询时按复本聚合派生**；另派生 `borrowed` | PRD 7.8-4「实时从复本数据计算，不单独存储」；现有列语义不再成立（禁用复本使 `total-available` 混含借出与禁用） |
| books 表改造 | 事务内重建表，移除 `total/available` 与旧 CHECK | SQLite 无法直接删除 CHECK；PRD 允许 0 复本（`CHECK(total>=1)` 冲突） |
| 复本删除/书籍删除 | copies 对 books 外键 `ON DELETE CASCADE`；flows 不建外键、保留快照 | PRD 5.3、6.11、AC-26「流水保留快照」 |
| 复本编号来源 | **`books.last_copy_no` 书籍级持久序列**：新增取 `last+1` 并在同事务推进，删除复本不回退 | PRD v1.1 5.2/6.5/7.4-1、AC-33「历史已用最大+1，删除不回收不复用」；原型 `lastCopyNo` 同口径（`prototype.html:570-594,1233`） |
| 借出原子性 | 每复本单条条件 UPDATE（`status='normal' AND borrower IS NULL`）+ `BEGIN IMMEDIATE` 事务 | 复用 10011 已验证的条件更新思路（`storage.py:256-283`），满足 AC-29 |
| 批量借还语义 | 逐条执行、成功项不回滚、返回成功/失败清单，HTTP 200 | PRD 6.6/6.7、AC-11；与现有批量删除返回风格一致（`app.py:108-118`） |
| 流水时间 | 存服务器本地时间 `YYYY-MM-DDTHH:MM:SS`（无时区后缀），按日期字符串区间过滤；前端原样展示 | PRD 7.7-3 本地自然日、12.3-5 默认 UTC+8；部署与应用同机同时区，避免引入时区库 |
| 流水查询 | 参数化 SQL、LIKE 转义、固定 20 条/页、COUNT + LIMIT/OFFSET | 复用 10011 的 LIKE 转义（`storage.py:148-155`）与错误处理风格 |
| 接口组织 | 复本路由嵌套在书籍下：`/books/<book_id>/copies/...` | 复本强属于书籍，路径即校验上下文；沿用 `/books/<id>/...` 现有风格 |
| 前端复用 | 复用 `Alert.vue`、`ConfirmModal.vue`、表单弹窗模式；新增 6 个页面/弹窗组件与 1 个分页组件 | 每组交互规则一致，复用有现有代码依据；不引入新 UI 框架 |
| 数量弹窗 | 删除 `QuantityModal.vue`，由 `BorrowReturnModal.vue` 取代 | PRD FR-06/07 改为复本多选，数量语义已不存在 |

## 4. 数据模型与迁移

### 4.1 books（重建后）

```sql
CREATE TABLE IF NOT EXISTS books (
  id           TEXT PRIMARY KEY,
  title        TEXT NOT NULL,
  isbn         TEXT NOT NULL UNIQUE,
  author       TEXT NOT NULL,
  publisher    TEXT NOT NULL,
  publish_date TEXT NULL,
  status       TEXT NOT NULL DEFAULT 'normal'
               CHECK (status IN ('normal','disabled')),
  last_copy_no INTEGER NOT NULL DEFAULT 0 CHECK (last_copy_no >= 0),
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date);
```

- 移除 `total/available` 列及 `CHECK(total>=1)`；`id/isbn/status/时间戳` 语义不变。
- `last_copy_no` 是该书历史分配过的最大复本编号，仅由新增复本事务推进（4.6.3）：新书为 0、迁移书为旧 `total`；删除复本不变，删除书籍随行删除（同 ISBN 重建为新书，从 0 起，首个复本编号 1）。
- 原 `CREATE INDEX` 在表重建后重新创建（DROP TABLE 会一并删除旧索引）。

### 4.2 copies（新增）

```sql
CREATE TABLE IF NOT EXISTS copies (
  id         TEXT PRIMARY KEY,
  book_id    TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  copy_no    INTEGER NOT NULL CHECK (copy_no BETWEEN 1 AND 999999),
  location   TEXT NULL CHECK (location IS NULL OR length(location) <= 32),
  status     TEXT NOT NULL DEFAULT 'normal'
             CHECK (status IN ('normal','disabled')),
  remark     TEXT NULL CHECK (remark IS NULL OR length(remark) <= 200),
  borrower   TEXT NULL CHECK (borrower IS NULL OR length(borrower) <= 50),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (book_id, copy_no)
);
CREATE INDEX IF NOT EXISTS idx_copies_book ON copies(book_id);
CREATE INDEX IF NOT EXISTS idx_copies_book_status ON copies(book_id, status);
CREATE INDEX IF NOT EXISTS idx_copies_book_borrower ON copies(book_id, borrower);
```

- `copy_no` 书内唯一，由服务端按 `books.last_copy_no` 持久序列分配（见 4.6），不可编辑。
- `location` 新复本必填（应用层校验）；迁移复本为 `NULL`，展示为 `-`。
- `borrower` 非空即“借出中”；还回置 `NULL`。
- 借还状态不单独存列，避免与 `borrower` 不一致。
- 连接沿用 `PRAGMA foreign_keys=ON`（`storage.py:85`），保证书籍删除时复本级联生效。

### 4.3 flows（新增）

```sql
CREATE TABLE IF NOT EXISTS flows (
  id                TEXT PRIMARY KEY,
  book_id           TEXT NULL,
  copy_id           TEXT NULL,
  isbn_snapshot     TEXT NOT NULL,
  title_snapshot    TEXT NOT NULL,
  copy_no_snapshot  INTEGER NOT NULL,
  location_snapshot TEXT NOT NULL,
  action            TEXT NOT NULL CHECK (action IN (
                      'borrow','return','disable','enable',
                      'copyCreate','copyUpdate','copyDelete')),
  operator          TEXT NULL,
  remark            TEXT NULL,
  operated_at       TEXT NOT NULL,
  batch_id          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flows_operated ON flows(operated_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_flows_copy ON flows(copy_id, operated_at DESC);
CREATE INDEX IF NOT EXISTS idx_flows_book ON flows(book_id, operated_at DESC);
CREATE INDEX IF NOT EXISTS idx_flows_action ON flows(action, operated_at DESC);
```

- `book_id/copy_id` 不建外键：书籍/复本删除后保留原值，展示以快照为准（PRD 5.3）。
- `location_snapshot` 恒为非空字符串，空位置写 `-`。
- `operated_at` 服务器本地时间字符串（秒精度）；同批共享；单次操作也生成 `batch_id`（`uuid4().hex`）。
- 流水只读，无更新/删除接口。

辅助表记录结构版本，用于迁移与诊断：

```sql
CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
```

### 4.4 JSON 字段映射

**Book**（列表/详情同构）：

| JSON | DB/来源 | 说明 |
| --- | --- | --- |
| id/title/isbn/author/publisher/publishDate/status | books 列 | 不变 |
| total | `COUNT(copies)` | 只读派生 |
| available | `COUNT(status='normal' AND borrower IS NULL)` | 只读派生 |
| borrowed | `COUNT(borrower IS NOT NULL)` | 新增派生，供还回按钮判断 |

`books.last_copy_no` 为内部编号序列，不对外返回；复本列表接口以 `nextCopyNo` 暴露下一编号（见 7.3）。

**Copy**：

| JSON | DB 列 | 说明 |
| --- | --- | --- |
| id | id | uuid4 hex |
| bookId | book_id | — |
| copyNo | copy_no | 正整数 |
| location | location | `string|null`，迁移复本为 null |
| status | status | `normal`/`disabled` |
| remark | remark | `string|null` |
| borrower | borrower | `string|null`（当前借出人） |

时间戳不对外返回（沿用 10011 设计）。

**Flow**：

| JSON | DB 列 | 说明 |
| --- | --- | --- |
| id | id | — |
| bookId/copyId | book_id/copy_id | 可能指向已删除对象 |
| isbnSnapshot/titleSnapshot/copyNoSnapshot/locationSnapshot | 同名列 | 操作时快照 |
| action | action | 7 种动作 |
| operator | operator | 借出人/还回人/禁用人/启用人；复本维护可空 |
| remark | remark | 禁用流水=禁用原因 |
| operatedAt | operated_at | 本地时间 `YYYY-MM-DDTHH:MM:SS` |
| batchId | batch_id | 批次号 |

### 4.5 存量迁移与种子数据

迁移在应用启动、建表之前执行，按“旧表是否存在 `total` 列”判定，天然幂等：

```mermaid
flowchart TD
  A[init_schema 连接数据库] --> B{PRAGMA table_info(books)<br/>存在 total 列?}
  B -- 否 --> E[创建 copies/flows/schema_meta（IF NOT EXISTS）]
  B -- 是 --> C[BEGIN IMMEDIATE<br/>读取旧 books 全部行]
  C --> D[CREATE books_v2（含 last_copy_no=旧 total）→ INSERT ... SELECT → DROP books → RENAME → 重建索引]
  D --> F[对每行按 total/available 生成复本 1..total]
  F --> G[写 schema_meta schema_version=2]
  G --> H[COMMIT]
  H --> E
  E --> I[seed_demo_books（books 为空且开启种子时）]
```

迁移规则（FR-12、AC-28）：

1. 每本旧书生成 `copy_no = 1..legacy_total`，`status='normal'`，`location=NULL`，`remark=NULL`。
2. 前 `legacy_available` 个复本 `borrower=NULL`（在库）；其余 `borrower='历史数据'`（借出中）。
3. `books_v2` 每行同时写入 `last_copy_no = 旧 total`（该书历史已分配的最大编号），使迁移后新增从 `total+1` 起；非迁移的新书为 0。
4. 不生成任何历史流水。
5. 书籍 `status` 原样保留；禁用书的复本仍为正常、在库，借出由书籍状态阻断。
6. 迁移在单一 `BEGIN IMMEDIATE` 事务内完成；SQLite DDL 可回滚，异常时旧表保持原状。升级前建议复制 `books.db` 备份。
7. 幂等：迁移后 `books` 不再有 `total` 列，重复启动直接跳过；`copies/flows` 使用 `IF NOT EXISTS`。`last_copy_no` 只随本次重建写入一次，重复启动不回退。
8. 迁移期间应单实例启动（避免两个进程同时重建表），部署说明中注明。

种子数据：`SEED_BOOKS`（`storage.py:48-73`）保留原 total/available 作为迁移输入；books 为空时先插入书籍（`last_copy_no=0`），再用同一规则生成复本并置 `last_copy_no=seed total`（如《流畅的 Python》3 个复本：1 在库、2 个“历史数据”借出中）。种子环境共 21 个复本（15 在库、6 借出中），位置为空、无流水。原型中的富演示位置属于原型虚构数据，不进入种子初始化；实现以 PRD 6.12/AC-28 为准。

### 4.6 复本编号与位置

#### 4.6.1 位置格式

`F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}`，6 段以 `-` 连接：

- 输入统一转大写；前缀固定 `F/Z/S/L`；
- 各数值段为正整数且 ≤999,999；总长度 ≤32；
- 末段数值必须等于该复本编号；
- 位置不要求全局唯一（PRD 7.4-4）。

校验正则 `^F\d+-Z\d+-S\d+-L\d+-\d+-\d+$` 后再做数值与长度校验（与原型 `prototype.html:1165-1174` 一致，接受前导零，按数值比较末段）。

#### 4.6.2 编号生成口径（历史已用最大 +1，严格不复用）

依据：产品答疑定稿 B（评论 #10053）；PRD v1.1 已统一 5.2、6.5、7.4-1、12.3-6 与 AC-05，并新增 AC-33：**新增编号 = 该书历史已使用过的最大编号 +1（首次为 1），删除复本不回收、不复用**。

实现为书籍级持久序列 `books.last_copy_no`：

- 新书 `last_copy_no = 0` → 首个复本编号 1；
- 迁移书 `last_copy_no = 旧 total`；种子书 `last_copy_no = seed total`；
- 新增复本成功时 `next = last_copy_no + 1` 并推进序列；删除复本不修改序列；
- 删除书籍时序列随行删除；同 ISBN/书名重建为新书，序列从 0 起、首个复本编号 1；
- 序列只增不减，等于历史分配过的最大编号，与 `MAX(copy_no)` 的差值仅来自已删除编号。

示例（AC-33）：现有编号 1、2、3 → 删除 3 → 新增编号 4；继续删除全部复本后再新增，编号仍为 5（序列不回退）。

#### 4.6.3 分配与并发

新增复本在单一 `BEGIN IMMEDIATE` 事务内完成（伪代码）：

```text
BEGIN IMMEDIATE
  book = SELECT last_copy_no FROM books WHERE id = :book_id
         -- 不存在 → 404「图书不存在」，回滚
  next = book.last_copy_no + 1
         -- next > 999999 → 409「复本编号已达上限」，回滚
  校验位置格式与各数值段（400，回滚）
  位置末段 != next → 409「复本编号已更新，请刷新后重试」，回滚
  UPDATE books SET last_copy_no = :next WHERE id = :book_id
  INSERT INTO copies (..., copy_no = :next, ...)
  INSERT INTO flows (action='copyCreate', ...)
COMMIT
```

- 任何失败（400 位置错误、404、409 末段不一致或超过上限、唯一键冲突）都整体回滚，`last_copy_no` 不变，失败请求不消耗编号。
- 并发新增由 `BEGIN IMMEDIATE` 串行化：后到请求读到已推进的序列；若提交位置末段仍是旧编号，返回 409 提示刷新（前端刷新后按新 `nextCopyNo` 重试），若已匹配新编号则直接成功。
- `UNIQUE(book_id, copy_no)` 兜底；序列只增不减，正常路径不会与现存编号冲突。
- 推进序列的 `UPDATE` 不刷新 `books.updated_at`：该字段仅表示书籍信息变更，书籍列表按 `created_at` 排序，不受影响。

### 4.7 一致性不变量

1. `copies.borrower` 非空 ⇔ 借出中；`available` 只统计 `status='normal' AND borrower IS NULL`。
2. 同一复本任意时刻最多一次成功借出（条件 UPDATE）。
3. 借出中复本不可禁用、不可删除；禁用复本不可借出、不可还回。
4. 复本删除/书籍删除不改写任何已有流水；流水快照保持操作时值。
5. `books` 不存库存计数，任何读路径都从 `copies` 聚合，杜绝计数漂移。
6. `books.last_copy_no` = 该书历史分配过的最大复本编号，只增不减；仅经 4.6.3 事务推进，删除复本/书籍不回收（书籍删除随行消失），且恒有 `last_copy_no >= COALESCE(MAX(copies.copy_no), 0)`。

## 5. 后端方案

### 5.1 模块职责与关键函数

| 文件 | 内容 |
| --- | --- |
| `server/storage.py` | `init_schema()`（含迁移、`last_copy_no` 写入）、`seed_demo_books()`、`list_books/get_book/insert_book/update_book/delete_book/delete_many`、`list_copies/get_copy/create_copy`（4.6.3 序列分配）、`update_copy/delete_copy`、`borrow_copies/return_copies`、`set_copy_status`、`list_flows/count_flows`、`row_to_book/row_to_copy/row_to_flow`、`now_local_iso()`、`_write_flow()`、聚合子查询 |
| `server/validation.py` | 现有书籍校验（删除 total/available 分支）、`validate_location`、`validate_copy_payload`、`validate_operator`、`validate_copy_ids`、`validate_batch_action`、`validate_disable_payload`、`validate_enable_payload`、`validate_flow_filters`、`validate_page` |
| `server/app.py` | 新增/调整第 7 节全部路由；`NotFound` 支持自定义消息（复本不存在）；`Conflict`→409；错误处理沿用现有 JSON 结构 |

### 5.2 校验规则（服务端为最终判定）

| 场景 | 规则 | 错误信息（示例） |
| --- | --- | --- |
| 复本位置 | 必填；转大写；≤32；正则；数值段 1–999999；末段=编号 | `请输入位置` / `位置长度不能超过 32` / `位置格式应为 F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}` / `位置各数值段必须为正整数` / `位置末段必须等于复本编号 N` |
| 复本备注 | 选填；去首尾空格；≤200（Unicode 码点） | `备注长度不能超过 200` |
| 复本操作人 | 选填；若填 1–50 | `操作人长度需为 1-50` |
| 借出人/还回人/禁用人/启用人 | 必填；1–50 | `请输入借出人` / `借出人长度需为 1-50` 等 |
| 禁用原因 | 必填；1–50 | `请输入禁用原因` / `禁用原因长度需为 1-50` |
| 借还备注 | 选填；≤200 | `备注长度不能超过 200` |
| copyIds | 非空字符串数组、去重、≤100 | `请选择至少一个复本` / `单次最多操作 100 个复本` |
| 全局流水页码 | 正整数 | `页码必须为正整数` |
| 操作类型 | 空或 7 种枚举之一 | `操作类型取值不合法` |
| 时间起止 | 必填、`YYYY-MM-DD`、起始≤结束、跨度≤92 自然日 | `请选择完整的操作时间起止日期` / `操作时间格式应为 YYYY-MM-DD` / `起始日期不能晚于结束日期` / `时间跨度不能超过 92 个自然日` |
| 书籍新增/修改 | 沿用书名/作者/出版社 1–50、ISBN-10/13 且唯一、日期、状态；**不再校验 total/available** | 沿用现有文案 |

- 请求体含 `total/available` 时忽略（不校验、不落库），兼容旧客户端；书籍 count 永不由请求决定。
- 字符长度按 Unicode 码点（Python `len`），前端 `Array.from(str).length` 对齐。

### 5.3 书籍接口处理

- **列表**：过滤条件不变；`SELECT` 用 `LEFT JOIN` 聚合子查询派生 total/available/borrowed；排序 `created_at DESC, id DESC`。

```sql
SELECT b.*,
       COALESCE(c.total, 0)     AS total,
       COALESCE(c.available, 0) AS available,
       COALESCE(c.borrowed, 0)  AS borrowed
FROM books b
LEFT JOIN (
  SELECT book_id,
         COUNT(*) AS total,
         SUM(CASE WHEN status = 'normal' AND borrower IS NULL THEN 1 ELSE 0 END) AS available,
         SUM(CASE WHEN borrower IS NOT NULL THEN 1 ELSE 0 END) AS borrowed
  FROM copies GROUP BY book_id
) c ON c.book_id = b.id
WHERE ... ORDER BY b.created_at DESC, b.id DESC;
```

- **详情**：`GET /books/<id>` 同构单行查询；不存在 404「图书不存在」。
- **新增**：校验 → 插入（`uuid4().hex`、时间戳、`last_copy_no=0`）→ 201；total/available 恒为 0；ISBN 冲突 409「ISBN 已存在」。
- **修改**：`BEGIN IMMEDIATE` → 读当前行（404）→ 校验（ISBN 不可变）→ 原地 UPDATE；不触碰复本、流水快照与 `last_copy_no`。
- **删除**：`BEGIN IMMEDIATE` → 不存在 404；存在借出中复本（`borrower IS NOT NULL`）→ 409「存在借出中的复本，无法删除」；否则删除书籍（copies 级联、`last_copy_no` 随行删除，flows 保留）。同 ISBN 重建为新书，序列从 0 起。
- **批量删除**：去重、≤100；逐条执行；借出中的书籍进入 `failed`（`{"id","message":"存在借出中的复本，无法删除"}`），其余删除；成功项不回滚，HTTP 200。

### 5.4 复本维护

- **列表**：`GET /books/<book_id>/copies` 校验书籍存在；按 `copy_no ASC` 返回；同时返回 `stats` 与 `nextCopyNo`（= `books.last_copy_no + 1`，删除最高的复本后不回退，可能大于「现存最大编号 + 1」）。
- **新增**：`BEGIN IMMEDIATE` → 书籍存在（404）→ 按 4.6.3 读取并分配 `next = last_copy_no + 1`，位置末段须等于 `next`（不符 409）→ 校验通过后推进序列 → 插入 `status='normal', borrower=NULL` → 写 `copyCreate` 流水（备注 `新增复本（位置 X）`，操作人可空）→ 201；任一步失败整体回滚，不消耗编号。
- **修改**：`BEGIN IMMEDIATE` → 复本存在且属于该书（404「复本不存在」）→ 位置必填、末段=现有编号；备注可空 → 计算变更摘要（`位置：旧→新；备注：旧→新`，无变化为 `无字段变化`）→ UPDATE → 写 `copyUpdate` 流水（快照取更新后位置/备注，备注为摘要，操作人可空）→ 200。
- **删除**：`BEGIN IMMEDIATE` → 存在（404）；`borrower` 非空 → 409「借出中的复本不可删除」；先写 `copyDelete` 流水（备注含编号/位置/备注快照，操作人空）→ 删除复本 → 200。流水保留，`last_copy_no` 不变（编号不复用）。

### 5.5 借出/还回（批量）

请求体统一为 `{copyIds, operator, remark?}`；单复本入口传一个 id，复用同一接口。

借出流程：

```mermaid
sequenceDiagram
  participant UI as Books.vue / BookCopies.vue
  participant API as Flask /books/{id}/borrow
  participant DB as SQLite
  UI->>API: {copyIds, operator, remark}
  API->>API: 校验清单/操作人/备注
  API->>DB: BEGIN IMMEDIATE; SELECT book
  alt 书籍不存在
    API-->>UI: 404 图书不存在
  end
  loop 每个 copyId（去重、按提交顺序）
    API->>DB: SELECT copy WHERE id=? AND book_id=?
    alt 不存在 / 书籍禁用 / 复本禁用 / 已借出
      API->>API: 记录失败原因
    else 可借
      API->>DB: UPDATE copies SET borrower=?, updated_at=?<br/>WHERE id=? AND status='normal' AND borrower IS NULL
      API->>DB: INSERT flows(borrow, 快照, 同批 operator/时间/batchId)
      API->>API: 记录成功
    end
  end
  API->>DB: COMMIT
  API-->>UI: 200 {message, batchId, operatedAt, succeeded, failed}
```

- 书籍禁用时对该书全部副本返回失败「书籍已禁用」，但接口仍 200（逐条结果）。
- 条件 UPDATE 的 `rowcount=0` 时重读复本，按「复本不存在 / 复本已禁用 / 复本已在借出中」归类，保证并发下只有一次成功。
- 同批 `operated_at`、`batch_id`、`operator`、`remark` 一致；每个成功复本一条流水。
- 还回：书籍禁用仍允许；逐条条件 `UPDATE copies SET borrower=NULL WHERE id=? AND borrower IS NOT NULL AND status='normal'`；失败原因「复本不存在 / 复本不在借出状态 / 复本已禁用，无法还回」；成功写 `return` 流水（操作人=还回人）。
- 批量上限 100（校验层拒绝 400）。

### 5.6 禁用/启用

- **禁用** `POST /books/<book_id>/copies/<copy_id>/disable {operator, reason}`：`BEGIN IMMEDIATE` → 复本存在（404）；已禁用 → 409「复本已禁用」；借出中 → 409「借出中的复本不可禁用」；否则 `status='disabled'`、`remark=reason`、写 `disable` 流水（操作人=禁用人、备注=原因）→ 返回更新后复本。书籍禁用不阻止禁用复本（PRD 7.5）。
- **启用** `POST .../enable {operator}`：仅禁用复本可启用，否则 409「复本未处于禁用状态」；`status='normal'`，备注保持禁用原因（PRD 12.3-3），写 `enable` 流水（备注空）。

### 5.7 流水查询

- **复本流水** `GET /books/<book_id>/copies/<copy_id>/flows?page=1`：校验复本存在（404）；按 `copy_id` 过滤，倒序，20 条/页。
- **全局流水** `GET /flows`：条件 `isbn`、`title`、`location`、`operator`、`remark`（模糊），`action`（精确），`from`、`to`（必填，本地自然日，含边界，跨度≤92），`page`。
- ISBN 输入先按现有规则规范化（去空格/连字符、`X` 大写）再做包含匹配；其余输入去首尾空格。
- 时间条件：`operated_at >= :from || 'T00:00:00' AND operated_at <= :to || 'T23:59:59'`。
- LIKE 参数转义 `\ % _` 并 `ESCAPE '\'`（复用 `storage.py:148-155` 做法）；SQLite LIKE 对 ASCII 大小写不敏感，中文按字面匹配。
- 排序 `operated_at DESC, id DESC`；`COUNT(*)` 同条件求总数；响应含 `page/pageSize=20/total/totalPages`。
- 性能：时间条件走 `idx_flows_operated`，先缩小 92 天窗口，再做模糊匹配；复本流水走 `idx_flows_copy`。

### 5.8 权限与错误处理

- 无鉴权（PRD 11）；CORS 维持现有全开放（演示环境）。
- 统一错误体，`NotFound` 增加可选消息（默认「图书不存在」，复本场景「复本不存在」）。
- 404/405 返回 JSON；500 记录日志，响应固定「服务器内部错误」，不含堆栈/SQL/路径（NFR-05）。
- 全部 SQL 参数绑定；写操作使用 `BEGIN IMMEDIATE`，异常时回滚。

## 6. 前端方案

### 6.1 路由与导航

| 路由 | 组件 | 说明 |
| --- | --- | --- |
| `/` | `Books.vue` | 书籍管理（保留） |
| `/books/:id` | `BookCopies.vue` | 复本二级页（新增） |
| `/flows` | `Flows.vue` | 操作流水（新增） |
| `/ping` | `Ping.vue` | 保留，不入菜单 |

`App.vue` 导航两项：“书籍管理”（`Books`/`BookCopies` 时高亮）、“操作流水”（`Flows` 时高亮），样式沿用现有深绿导航。书籍列表书名改为 `RouterLink` 指向 `/books/:id`。

### 6.2 页面与组件

```mermaid
flowchart TD
  APP[App.vue] --> BOOKS[Books.vue]
  APP --> COPIES[BookCopies.vue]
  APP --> FLOWS[Flows.vue]
  BOOKS --> BFM[BookFormModal 复用/改造]
  BOOKS --> BRM[BorrowReturnModal 新增]
  BOOKS --> CFM[ConfirmModal 复用]
  COPIES --> BRM
  COPIES --> CFM2[CopyFormModal 新增]
  COPIES --> CSM[CopyStatusModal 新增]
  COPIES --> FLM[CopyFlowModal 新增]
  COPIES --> CFM
  FLOWS --> PAG[PaginationBar 新增]
  FLM --> PAG
```

| 组件 | 类型 | 关键内容 |
| --- | --- | --- |
| `Books.vue` | 改造 | 书名链接；总数/在库/操作；借出按钮 `status==='disabled' \|\| available===0` 禁用；还回按钮 `borrowed===0` 禁用；借还打开复本选择弹窗；删除失败展示 409 文案 |
| `BookFormModal.vue` | 改造 | 移除总数/在库数字段、`EMPTY_FORM` 数量、相关校验与提交字段；新增成功提示改为「新增成功，请在复本页添加复本」 |
| `QuantityModal.vue` | 删除 | 被 `BorrowReturnModal.vue` 取代 |
| `BorrowReturnModal.vue` | 新增 | 复本多选（表头全选、已选数量）、当前借出人列（还回）、操作人（借出人/还回人）必填、备注选填；单复本入口默认勾选且不可取消；展示成功/失败清单 |
| `BookCopies.vue` | 新增 | 返回链接、书籍信息、4 项统计、复本表格（编号/位置/状态+借还状态+借出人/备注/操作）、空态/错误态；挂载时并行加载书籍与复本 |
| `CopyFormModal.vue` | 新增 | 编号只读（取 `nextCopyNo`，书籍级序列，删除后不回退）、位置必填（占位 `F1-Z18-S2-L5-5-{编号}`）、备注≤200、操作人选填；新增/修改共用 |
| `CopyStatusModal.vue` | 新增 | 禁用（禁用人+原因）/启用（启用人）；借出中禁用禁止打开 |
| `CopyFlowModal.vue` | 新增 | 复本流水只读列表：时间/类型/操作人/备注，20 条/页，空态「暂无流水」 |
| `Flows.vue` | 新增 | 5 个模糊输入、类型下拉、起止日期（默认最近 92 天）、搜索/重置、结果表、分页、空态/错误 |
| `PaginationBar.vue` | 新增 | 上一页/下一页/页码信息；`Flows` 与 `CopyFlowModal` 两处真实复用 |

复本行操作可用性（PRD 7.5、原型 `prototype.html:1137-1161`）：

| 复本状态 | 借出 | 还回 | 禁用 | 启用 | 修改 | 删除 | 流水 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 正常·在库（书籍正常） | 可用 | — | 可用 | — | 可用 | 可用 | 可用 |
| 正常·在库（书籍禁用） | 禁用 | — | 可用 | — | 可用 | 可用 | 可用 |
| 正常·借出中 | 禁用 | 可用 | 禁用 | — | 可用 | 禁用 | 可用 |
| 禁用·在库 | 禁用 | 禁用 | — | 可用 | 可用 | 可用 | 可用 |

### 6.3 状态与数据流

**Books.vue**：`books`、`filters`、`selectedIds`、`loading`、`formModal`、`borrowModal`、`confirmModal`、`alert`。流程：挂载/搜索/重置 → `listBooks`；借/还点击 → `listCopies(book.id)` 过滤可借/借出中 → 打开 `BorrowReturnModal`；提交 → `borrowCopies`/`returnCopies` → 全成功关闭并 Toast，部分失败保留弹窗展示失败清单，随后刷新列表。

**BookCopies.vue**：`book`、`copies`、`stats`、`nextCopyNo`、`loading`、各弹窗状态。挂载加载 `getBook(id)` + `listCopies(id)`；任一操作成功 → 重新加载两者（派生计数同步）；书籍 404 → 错误横幅 + 返回书籍列表。

**Flows.vue**：`filters`（含默认起止）、`flows`、`page`、`total`、`totalPages`、`loading`、`error`。查询/翻页 → `listFlows`；筛选变化重置 `page=1`；前端先做 92 天/倒置校验再请求。

**CopyFlowModal**：父组件加载 `/flows`（按复本过滤）或调用复本流水接口，传入列表与分页；翻页重新加载。

### 6.4 交互与文案

- 借出/还回结果：`借出完成：成功 N 个，失败 M 个` / `还回完成：成功 N 个，失败 M 个`；失败条目展示复本编号与原因。
- 删除书籍确认沿用 `确定要删除{书名}({ISBN})吗？`；删除复本确认 `确定要删除复本 {编号}（{位置}）吗？删除后不可恢复。`（空位置显示 `-`）。
- 删除书籍返回 409 时 Toast 红色展示服务端文案；批量删除展示成功/失败数量与失败清单。
- 空态：书籍「暂无数据」、复本「暂无复本，请点击右上角新增复本」、流水「暂无流水」；加载中「加载中…」。
- 提交中按钮显示「提交中…」并禁用，防重复提交；弹窗支持取消/确定。
- 复本状态徽标：正常绿、禁用灰；借还状态独立徽标（在库浅绿、借出中琥珀）+ 当前借出人。
- 流水时间原样展示 `operatedAt`（`T` 替换为空格，含秒），不做时区换算。

### 6.5 前端校验与异常处理

- `utils/bookValidation.mjs` 扩展：`validateLocation(value, copyNo)`、`validateOperator(value, label, required)`、`validateRemark(value)`、`validateFlowRange(from, to)`；移除 total/available 与数量相关校验。
- 位置校验与 5.2 文案一致；改位置时末段针对现有编号，新增时针对 `nextCopyNo`。
- 新增复本表单编号只读展示 `nextCopyNo`；提交遇 409「复本编号已更新，请刷新后重试」时重新加载书籍与复本（刷新 `nextCopyNo`）后由用户重试，不自动改用其他编号。
- 借还弹窗提交前校验：至少选 1 个、≤100、操作人必填 1–50、备注≤200。
- 流水页：起止必填、格式、起始≤结束、跨度≤92，非法时在查询区提示并阻止请求；服务端 400 同样展示 `message`。
- `api/books.js` 统一 `extractError`；404（书籍/复本已被删除）提示后返回列表或刷新；网络异常通用提示。
- 所有写操作成功后刷新相关数据，避免前端与库不一致。

## 7. 前后端接口契约

### 7.1 通用约定

- Base URL `http://localhost:5001`（`VITE_API_BASE` 可覆盖）；JSON UTF-8。
- 成功 2xx；错误 400 参数/校验、404 不存在、409 业务冲突、500 服务器错误。
- 错误体：`{"status":"error","message":"...","errors":{"field":"..."}}`（`errors` 可选）。
- 所有列表响应沿用 `{"status":"success", ...}`。

### 7.2 书籍

#### GET /books

查询参数沿用：`title`（模糊）、`isbn`（规范化精确）、`status`、`publishDateFrom/To`。

```json
{
  "status": "success",
  "books": [{
    "id": "b1", "title": "流畅的 Python", "isbn": "9787111213826",
    "author": "Luciano Ramalho", "publisher": "人民邮电出版社",
    "publishDate": "2017-05-01", "status": "normal",
    "total": 3, "available": 1, "borrowed": 2
  }],
  "total": 1
}
```

#### POST /books

请求：`title,isbn,author,publisher,publishDate?,status`（`total/available` 若出现则忽略）。201：

```json
{"status":"success","message":"新增成功","book":{"id":"b9","title":"新书","isbn":"9780306406157","author":"作者","publisher":"出版社","publishDate":null,"status":"normal","total":0,"available":0,"borrowed":0}}
```

错误：400 字段校验；409 `ISBN 已存在`。

#### GET /books/&lt;id&gt;

200 `{"status":"success","book":{...}}`；404 `图书不存在`。

#### PUT /books/&lt;id&gt;

请求：`title,author,publisher,publishDate?,status`（可带 `isbn` 但须与原值规范化后相同；`total/available` 忽略）。200 返回 `book`；400/404。

#### DELETE /books/&lt;id&gt;

200 `{"status":"success","message":"删除成功"}`；404；409：

```json
{"status":"error","message":"存在借出中的复本，无法删除"}
```

#### POST /books/batch-delete

请求 `{"ids":["b1","b2"]}`（去重、≤100）。200：

```json
{
  "status":"success",
  "message":"批量删除完成：成功 1 本，失败 1 本",
  "deleted":["b1"],
  "failed":[{"id":"b2","message":"存在借出中的复本，无法删除"}]
}
```

### 7.3 复本

#### GET /books/&lt;book_id&gt;/copies

200：

```json
{
  "status":"success",
  "book":{"id":"b2","title":"流畅的 Python","isbn":"9787111213826","author":"Luciano Ramalho","publisher":"人民邮电出版社","publishDate":"2017-05-01","status":"normal","total":2,"available":1,"borrowed":1},
  "copies":[
    {"id":"c1","bookId":"b2","copyNo":1,"location":"F1-Z18-S2-L5-5-1","status":"normal","remark":null,"borrower":null},
    {"id":"c2","bookId":"b2","copyNo":2,"location":null,"status":"normal","remark":null,"borrower":"历史数据"}
  ],
  "stats":{"total":2,"available":1,"borrowed":1,"disabled":0},
  "nextCopyNo":3
}
```

404 `图书不存在`。复本按 `copyNo` 升序。`nextCopyNo` = `books.last_copy_no + 1`：删除复本（含最高编号）后不回退，因此可能大于「现存最大复本编号 + 1」。

#### POST /books/&lt;book_id&gt;/copies

请求：

```json
{"location":"F1-Z18-S2-L5-5-4","remark":"封面轻微磨损","operator":"馆藏管理员"}
```

`remark/operator` 可省略或空。201：

```json
{"status":"success","message":"新增复本成功","copy":{"id":"c9","bookId":"b2","copyNo":4,"location":"F1-Z18-S2-L5-5-4","status":"normal","remark":"封面轻微磨损","borrower":null}}
```

错误：400 位置/备注/操作人；404 图书不存在；409 `复本编号已更新，请刷新后重试` / `复本编号已达上限`。服务端在事务内按 `last_copy_no + 1` 分配编号，请求位置末段必须等于该分配值；并发下编号被其他请求推进时返回 409，回滚不消耗编号。

#### PUT /books/&lt;book_id&gt;/copies/&lt;copy_id&gt;

请求 `{"location":"...","remark":"...","operator":"..."}`（位置必填，末段=该复本编号）。200：

```json
{"status":"success","message":"修改复本成功","copy":{"id":"c9","bookId":"b2","copyNo":4,"location":"F1-Z18-S2-L5-6-4","status":"normal","remark":"已修复","borrower":null}}
```

错误：400；404 `复本不存在`。

#### DELETE /books/&lt;book_id&gt;/copies/&lt;copy_id&gt;

200 `{"status":"success","message":"删除复本成功"}`；404；409：

```json
{"status":"error","message":"借出中的复本不可删除"}
```

#### POST /books/&lt;book_id&gt;/borrow

请求：

```json
{"copyIds":["c1","c2"],"operator":"张三","remark":"读者借阅"}
```

200（部分失败仍 200）：

```json
{
  "status":"success",
  "message":"借出完成：成功 1 个，失败 1 个",
  "batchId":"9f1c...","operatedAt":"2026-12-14T11:20:30",
  "succeeded":[{"copyId":"c1","copyNo":1}],
  "failed":[{"copyId":"c2","copyNo":2,"message":"复本已在借出中"}]
}
```

错误：400 清单/操作人/备注非法；404 `图书不存在`。失败原因集合：`复本不存在`、`书籍已禁用`、`复本已禁用`、`复本已在借出中`。

#### POST /books/&lt;book_id&gt;/return

请求 `{"copyIds":["c2"],"operator":"李四","remark":"已归还"}`。响应结构同上，`message` 为 `还回完成：成功 N 个，失败 M 个`；失败原因：`复本不存在`、`复本不在借出状态`、`复本已禁用，无法还回`。

#### POST /books/&lt;book_id&gt;/copies/&lt;copy_id&gt;/disable

请求 `{"operator":"王五","reason":"封面破损"}`。200：

```json
{"status":"success","message":"已禁用复本","copy":{"id":"c1","bookId":"b2","copyNo":1,"location":"F1-Z18-S2-L5-5-1","status":"disabled","remark":"封面破损","borrower":null}}
```

错误：400；404；409 `借出中的复本不可禁用` / `复本已禁用`。

#### POST /books/&lt;book_id&gt;/copies/&lt;copy_id&gt;/enable

请求 `{"operator":"王五"}`。200 `{"status":"success","message":"已启用复本","copy":{...status:"normal"...}}`；409 `复本未处于禁用状态`。

#### GET /books/&lt;book_id&gt;/copies/&lt;copy_id&gt;/flows?page=1

```json
{
  "status":"success",
  "flows":[{
    "id":"f1","bookId":"b2","copyId":"c1",
    "isbnSnapshot":"9787111213826","titleSnapshot":"流畅的 Python",
    "copyNoSnapshot":1,"locationSnapshot":"F1-Z18-S2-L5-5-1",
    "action":"borrow","operator":"张三","remark":"读者借阅",
    "operatedAt":"2026-12-14T11:20:30","batchId":"9f1c..."
  }],
  "page":1,"pageSize":20,"total":1,"totalPages":1
}
```

404 `复本不存在`。

### 7.4 全局流水

#### GET /flows

| 参数 | 匹配 | 校验 |
| --- | --- | --- |
| isbn | 模糊（输入规范化后包含） | 可为空 |
| title | 模糊（去首尾空格） | 可为空 |
| location | 模糊 | 可为空 |
| operator | 模糊 | 可为空 |
| remark | 模糊 | 可为空 |
| action | 精确 | 空或 `borrow/return/disable/enable/copyCreate/copyUpdate/copyDelete` |
| from/to | 本地自然日范围 | 必填、格式合法、from≤to、跨度≤92 |
| page | 分页 | 正整数，默认 1 |

200 结构同 7.3 复本流水（`flows` 为全局结果，每页 20）。400 示例：

```json
{"status":"error","message":"时间跨度不能超过 92 个自然日"}
```

## 8. 关键流程与边界情况

| 场景 | 处理 |
| --- | --- |
| 书籍禁用后借出 | 复本列表入口不展示/借出按钮禁用；直接请求逐条失败「书籍已禁用」，HTTP 200 |
| 书籍禁用后还回 | 允许；条件更新不检查书籍状态 |
| 禁用复本借出/还回 | 借出列表不出现；直接请求失败「复本已禁用」；还回失败「复本已禁用，无法还回」 |
| 借出中的复本禁用/删除 | 409，前端按钮同时禁用 |
| 并发借出同一复本 | `BEGIN IMMEDIATE` + 条件 UPDATE，仅一次成功，其余「复本已在借出中」（AC-29） |
| 并发新增复本 | 事务内序列分配；位置末段与分配编号不一致返回 409 提示刷新，回滚不消耗编号（4.6.3） |
| 删除最高编号后新增 | 取历史序列最大 +1，不复用已删除编号（AC-33，4.6.2） |
| 删除全部复本后新增 | 序列保留，编号继续 +1（同 AC-33 口径） |
| 删除书籍后同 ISBN 重建 | 书籍行与序列随删除消失，新书首个复本编号 1 |
| 删除书籍存在借出中复本 | 单删 409；批删进入失败清单，其余继续（AC-25/27） |
| 删除书籍/复本后的流水 | 快照保留，全局流水仍可查（AC-26）；复本流水接口因复本不存在返回 404 |
| 迁移复本位置为空 | 列表显示 `-`；修改时位置必填并校验末段 |
| 启用复本 | 备注保留禁用原因，不自动恢复旧备注（PRD 12.3-3） |
| 92 天边界 | 起止均含；跨度=结束−起始+1≤92；默认当天−91 至当天；超限/倒置前后端均拒绝（AC-23/24） |
| 批量部分失败 | 成功项生效并写流水，失败项返回原因，不回滚（AC-11） |
| 批量全失败 | HTTP 200，`succeeded=[]`，`message` 显示成功 0 个 |
| 流水模糊含 `%`/`_` | LIKE 转义，按字面匹配 |
| 页码超出总页数 | 返回空数组，`totalPages` 不变，前端禁用下一页 |
| 书籍 0 复本 | total/available/borrowed=0，借还按钮禁用（AC-30） |
| 复本编号上限 | 999,999 后新增返回 409 |

## 9. 现有能力复用与新增抽象

| 复用/新增 | 依据 |
| --- | --- |
| 复用 `Alert.vue`、`ConfirmModal.vue` | 现有组件已支持 `variant` 与多行固定文案（`Alert.vue:1-22`、`ConfirmModal.vue:1-65`） |
| 复用 `api/books.js` 的 axios 实例与 `extractError` | 现有 7 个接口同源封装（`api/books.js:1-51`） |
| 复用校验风格与 ISBN/日期/文本函数 | `validation.py`、`bookValidation.mjs` 已有实现 |
| 复用条件 UPDATE + `BEGIN IMMEDIATE` 事务模式 | 10011 借还并发方案（`storage.py:256-283`），满足 AC-29 |
| 复用批量删除响应结构 | `deleted/failed` 逐条结果（`app.py:108-118`），借还批次沿用 `succeeded/failed` |
| 新增 `PaginationBar.vue` | 全局流水与复本流水两处真实共用 20 条/页分页 |
| 新增 `BorrowReturnModal.vue` | 借出/还回共用复本多选 + 操作人 + 备注交互，仅文案与候选集不同 |
| 新增 `CopyFormModal.vue` | 复本新增/修改共用同一表单与位置校验 |
| 新增 `CopyStatusModal.vue` | 禁用/启用共用状态弹窗，字段不同 |
| 新增 `utils/datetime.mjs` | 默认 92 天范围、跨度计算、时间展示在两处以上使用 |
| 新增 `books.last_copy_no` 持久序列 | PRD v1.1 AC-33；原型 `lastCopyNo`（`prototype.html:570-594,1233`）同口径；用现有 books 表一列实现，不引入新表或中间件 |
| 不新增 | 不引入 Pinia/Vuex、UI 组件库、ORM、pytest/新依赖、TypeScript 迁移 |

## 10. 风险、依赖与验证要求

### 10.1 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| SQLite 重建 books 表 | 迁移失败可能丢数据 | 单事务（DDL 可回滚）；升级前备份 `books.db`；迁移幂等；单实例启动 |
| 派生计数聚合性能 | 书籍列表 P95 超标 | `idx_copies_book/book_status/book_borrower`；列表一次 `LEFT JOIN` 聚合，避免 N+1；压测 10k 书/100k 复本 |
| 流水模糊查询 | 200k 流水下变慢 | 先用 `operated_at` 索引限定 ≤92 天窗口，再做 LIKE；COUNT 与数据查询同条件；压测 |
| 并发借出/新增编号 | 重复借出、编号冲突 | 条件 UPDATE + `BEGIN IMMEDIATE`；`UNIQUE(book_id, copy_no)` 兜底；冲突返回可重试文案 |
| 既有测试/前端语义变化 | 测试失败、旧客户端传数量 | 同步更新 `server/tests/test_books.py`、`client/tests/bookValidation.test.mjs`；数量字段忽略；开发阶段跑通全部单测 |
| 时区 | 92 天窗口偏差 | 服务器本地时间统一存储与比较；部署默认 UTC+8，服务器与浏览器同时区；文档注明 |
| 编号序列偏差 | 手工改库/外部导入使 `last_copy_no` 低于现存编号 | 序列仅由 4.6.3 事务推进，迁移/种子一次正确写入，不提供修改序列入口；`UNIQUE(book_id, copy_no)` 兜底；以 `last_copy_no` 为准且只增不减 |
| 无鉴权 | 操作人可伪造 | 产品已接受（PRD 11）；本期不扩大范围 |

### 10.2 依赖

- Flask 2.2.3、Flask-Cors 3.0.10、Werkzeug 2.2.3、Python 标准库 `sqlite3`（`server/requirements.txt`）。
- Vue 3.2、vue-router 4.1、axios 1.3、bootstrap 5.2、vite 4.1（`client/package.json`）。
- 现有 `GET /ping`、书籍接口与校验层、`Alert/ConfirmModal` 组件。

### 10.3 验证要求

| 层级 | 内容 | 命令/方式 |
| --- | --- | --- |
| 后端单测 | 书籍接口回归（去掉 total/available）、复本 CRUD、编号序列（删除最高/删除全部后再新增不复用，AC-33）、禁用/启用状态机、批量借还成功/失败、并发借出唯一、并发新增 409 不消耗编号、删除约束、流水生成与快照、92 天校验、迁移幂等 | `cd server && python3 -m unittest discover -s tests -v` |
| 前端单测 | 位置格式/末段、操作人/备注、92 天范围与倒置、既有 ISBN/日期校验 | `cd client && npm test` |
| 迁移验证 | 复制旧版 `books.db`（含 total/available）→ 启动 → 校验复本 1..N、前 available 在库、其余“历史数据”、位置空、无流水、`last_copy_no=旧 total`；迁移后新增复本编号为 total+1；重复启动数量与序列不变 | 单测 + 手工 |
| 性能 | 生成 10k 书/100k 复本/200k 流水，测书籍列表与全局流水 P95 | 脚本/手工 |
| 联调/UI | `flask run --port=5001` + `npm run dev`，按 AC-01～AC-33 走查三个页面 | 浏览器 |

## 11. 需求覆盖核对

| 验收标准 | 设计位置 |
| --- | --- |
| AC-01、AC-03 | 6.1、7.2 GET /books/:id |
| AC-02、AC-30 | 4.4、5.3、6.2 |
| AC-04 | 4.2、6.2、7.3 |
| AC-05～AC-08 | 4.6、5.4、5.6、7.3 |
| AC-33 | 4.1、4.6.2、4.6.3、5.4、7.3 |
| AC-09～AC-16 | 5.5、6.2～6.4、7.3 borrow/return |
| AC-17～AC-18 | 5.6、7.3 disable/enable |
| AC-19 | 5.7、7.3 复本流水 |
| AC-20～AC-24 | 5.7、6.5、7.4 |
| AC-25～AC-27 | 5.3、7.2 删除/批删 |
| AC-28 | 4.5 |
| AC-29 | 4.7、5.5 |
| AC-31、AC-32 | 5.2、5.8 |

FR-01～FR-12 均在上表与第 5、6 节有对应实现点；原型三类页面与全部弹窗见 6.2。

## 12. PRD 12.3 实现级默认值确认

| 编号 | 事项 | 产品默认 | 架构确认 |
| --- | --- | --- | --- |
| 1 | 复本维护类操作人 | 选填（1–50） | 采纳；借还/禁用/启用必填 |
| 2 | 允许 0 复本 | 允许，total=0 | 采纳；新增书籍不生成复本，借还按钮禁用 |
| 3 | 禁用原因与备注 | 原因覆盖备注，不保留原备注 | 采纳；启用不恢复旧备注 |
| 4 | 批量借还上限 | 100 个复本 | 采纳；服务端与前端同时校验 |
| 5 | 流水时区 | 部署本地时区（默认 UTC+8） | 采纳；本地时间字符串存储与比较，见 3.3 |
| 6 | 复本编号复用 | 严格不复用（产品定稿 B） | 采纳；`books.last_copy_no` 持久序列，新增取 +1、删除不回退（4.6.2/4.6.3，AC-33） |
| 7 | 迁移借出人 | “历史数据”，不生成历史流水 | 采纳；见 4.5 |

## 13. 对现有测试、脚本与文档的影响

| 对象 | 影响 | 处理 |
| --- | --- | --- |
| `server/tests/test_books.py` | `payload()/put_body()` 含 total/available；数量借还、删除已借出书籍的用例与 PRD 冲突 | 开发阶段移除数量字段；数量借还用例改为复本借还；`test_delete_with_lent_allowed` 改为“借出中禁删”；补充复本/流水/迁移/并发用例，新增编号序列用例（删除最高/全部后再新增、并发 409 不消耗）与迁移 `last_copy_no` 断言 |
| `client/tests/bookValidation.test.mjs` | 含 total/available 与数量校验用例 | 移除对应用例，新增位置/操作人/备注/92 天用例 |
| `docs/10011/test-scripts/*` | 旧数量借还契约 | 历史脚本不修改；本期由 QA 按 10012 用例重新编写，不复用旧契约 |
| `README.md` 运行方式 | 不变 | 无需修改 |
| `docs/10012/prd.md` | v1.1 已统一编号口径并新增 AC-33 | 无冲突；设计按 v1.1 实现，不修改 PRD |

## 14. 修订记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| v1.0 | 2026-12-14 | 首次设计：复本/流水数据模型与迁移、接口与并发、前端页面与交互、PRD 12.3 默认值确认。 |
| v1.1 | 2026-12-14 | 返工修订：产品定稿 B，复本编号改为书籍级持久序列 `books.last_copy_no`（新增取 +1、删除不回收不复用、删书重建为 1）；同步 4.1/4.5/4.6.2/4.6.3/5.3/5.4/6.5/7.3/8/10/11/12/13，新增 AC-33 覆盖；附录 A 转为正式方案。前端交互与接口形状不变（仅编号语义与 409 刷新说明），影响见第 15 节。 |

## 15. 返工变更摘要（v1.1：编号严格不复用）及影响

触发：需求决策人确认 Q1–Q8 后，产品答疑定稿复本编号为严格不复用（评论 #10053），PRD 更新至 v1.1（5.2/6.5/7.4-1/12.3-6、AC-05 统一，新增 AC-33），原型改为书籍级 `lastCopyNo`；协调器交接（评论 #10055）要求按 design.md 附录 A 增量修订。

变更摘要：

1. `books` 新增 `last_copy_no`（新书 0、迁移书旧 total、种子书 seed total）。
2. 新增复本编号来源由「现存最大 +1」改为「`last_copy_no + 1`」，事务内推进序列；删除复本不改序列；删书随行删除，重建从 1 开始。
3. `nextCopyNo` 改为 `last_copy_no + 1`；并发新增以 409 提示刷新，回滚不消耗编号。
4. 覆盖新增 AC-33；原「措辞冲突」相关表述删除，附录 A 转为正式方案。

影响范围：

- 前端：`CopyFormModal` 编号只读展示 `nextCopyNo` 的语义说明与 409 刷新重试；其余页面、组件、路由与交互不变，不新增组件。
- 后端：`books` 表、迁移、`insert_book`、`create_copy`、`GET .../copies` 的 `nextCopyNo`、`DELETE` 书籍；接口路径与请求/响应字段不变。
- QA：新增 AC-33（删除最高编号后再新增）、删除全部复本后再新增、迁移后 `last_copy_no=旧 total`、并发新增 409 不消耗编号等用例；原用例不需按旧口径改写。

## 附录 A：严格不复用编号实现（已采纳，并入 4.6.2/4.6.3）

产品已定稿 B（评论 #10053，PRD v1.1/AC-33），原「仅在产品确认后启用」的替代方案已转为正式方案，正文 4.1/4.5/4.6.2/4.6.3 已按此实现：

- `books.last_copy_no INTEGER NOT NULL DEFAULT 0`（迁移=旧 `total`，新书=0）。
- 新增复本事务内 `next = last_copy_no + 1` → `UPDATE books SET last_copy_no = next` → 插入复本与流水；删除复本不改序列。
- `nextCopyNo = last_copy_no + 1`；接口、前端与迁移逻辑随正文调整。
