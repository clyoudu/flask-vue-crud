# 书籍管理技术设计

- 需求编号：10011「提供书籍管理能力」
- 仓库：flask-vue-crud
- 分支：`autowonder/10026/attempt-2/flask-vue-crud`
- 设计基线：`86a084d9975cb8718e8a1513d359bbbd1630e8a6`
- 输入：`docs/10011/prd.md`（v1.1）、`docs/10011/prototype.md`、`docs/10011/prototype.html`、`evidence/requirements-analysis.md`
- 版本：v1.0（2026-12-11，首次设计）

## 1. 需求与验收标准引用

本设计实现 `docs/10011/prd.md` 的 FR-01～FR-09、7.1～7.4 业务规则与 AC-01～AC-20，不新增、不删减需求范围。

- 功能：菜单入口、8 字段列表、四类搜索、新增、修改、删除、批量删除、借出、还回。
- 规则：字段校验、ISBN 规范化与唯一、库存边界、固定二次确认文案、修改不改变 id。
- 非功能：数据持久化（NFR-01）、借还并发一致性（NFR-02）、常规数据量 P95 ≤ 500ms（NFR-03）。

PRD 10.3 六项采用产品推荐默认，见第 15 节。

## 2. 现状、目标、范围与约束

### 2.1 现状（代码依据）

| 模块 | 现状 | 位置 |
| --- | --- | --- |
| 后端 | 单文件 Flask；`BOOKS` 进程内列表；仅 id/title/author/read | `server/app.py:9-27` |
| 接口 | `GET/POST /books`、`PUT/DELETE /books/<id>`；无查询参数、无校验 | `server/app.py:52-87` |
| 缺陷 | `PUT` 先删除再以新 uuid 插入，id 改变 | `server/app.py:74-81` |
| 持久化 | 无；重启即丢失 | — |
| 前端 | `Books.vue` 单组件，Title/Author/Read 三列，新增/修改弹窗、无确认删除 | `client/src/components/Books.vue` |
| 导航 | `App.vue` 仅 `<RouterView/>`；路由 `/`→Books、`/ping` | `client/src/App.vue`、`client/src/router/index.js` |
| 依赖 | Flask 2.2.3、Flask-Cors 3.0.10；Vue 3.2、vue-router 4.1、axios 1.3、bootstrap 5.2、vite 4.1 | `server/requirements.txt`、`client/package.json` |

### 2.2 目标

1. 扩展书籍模型到 8 个业务字段并持久化到 SQLite。
2. 提供搜索、增删改、批量删除、借出、还回的 JSON API，服务端完成全部校验与库存原子更新。
3. 前端提供“图书系统/书籍管理”页，覆盖原型全部交互与固定文案。
4. 修复 `PUT` 改变 id 的缺陷。
5. 保持现有技术栈与运行方式（`flask run --port=5001`、`npm run dev`），不引入 ORM、状态管理库或新中间件。

### 2.3 范围

- 包含：上述 API、SQLite 存储、前端页面与组件、后端单元测试（标准库 unittest）、种子数据初始化。
- 不包含：鉴权/角色、借阅流水、分页/排序 UI、导入导出、多租户、生产级部署与数据库迁移工具（PRD 第 2.2、11 节）。

### 2.4 约束

- 现有接口路径 `/books` 与 `status/message` 响应风格延续，减少前端认知成本。
- 不新增运行时依赖：SQLite 使用 Python 标准库 `sqlite3`。
- 前端沿用 Options API（与现有 `Books.vue` 一致）与 Bootstrap 5 CSS；弹窗不使用 Bootstrap JS。
- 数据仅存在内存的历史版本无持久化数据，不需要数据迁移（见 5.4）。

## 3. 总体方案与模块边界

### 3.1 架构

```mermaid
flowchart LR
  subgraph Browser
    APP[App.vue 导航布局]
    PAGE[Books.vue 书籍管理页]
    FORM[BookFormModal]
    QTY[QuantityModal]
    CONF[ConfirmModal]
    APIJS[api/books.js]
  end
  subgraph Server
    FLASK[app.py 路由/错误处理]
    VAL[validation.py 校验与 ISBN]
    STORE[storage.py SQLite 访问]
  end
  DB[(books.db)]

  APP --> PAGE
  PAGE --> FORM
  PAGE --> QTY
  PAGE --> CONF
  PAGE --> APIJS
  APIJS -->|HTTP JSON| FLASK
  FLASK --> VAL
  FLASK --> STORE
  STORE --> DB
```

### 3.2 模块边界

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `server/app.py` | 路由、参数解析、调用校验/存储、HTTP 状态码与 JSON 响应、全局错误处理、CORS | 业务规则细节、SQL |
| `server/validation.py` | 字段规范化与校验、ISBN 校验、数量校验、`ValidationError` | 数据读写 |
| `server/storage.py` | 表结构、连接、种子数据、查询、原地更新、原子借还、批量删除、事务 | HTTP 语义 |
| `client/src/api/books.js` | 7 个接口封装、统一 baseURL、错误信息提取 | 页面状态 |
| `client/src/App.vue` | 顶部导航“图书系统/书籍管理”、路由出口 | 业务逻辑 |
| `client/src/components/Books.vue` | 搜索、列表、选择、操作入口、数据加载与刷新、提示 | 表单内部校验细节 |
| `BookFormModal.vue` | 新增/修改表单、客户端校验、服务端错误展示 | 调用接口 |
| `QuantityModal.vue` | 借出/还回数量输入与范围校验 | 调用接口 |
| `ConfirmModal.vue` | 删除/批量删除固定文案确认 | 业务判断 |
| `client/src/components/Alert.vue` | 顶部成功/错误提示（扩展 `variant` 属性，默认 success） | — |

### 3.3 关键取舍

| 取舍 | 选择 | 理由 |
| --- | --- | --- |
| 持久化 | SQLite 文件 + 标准库 `sqlite3` | 满足 NFR-01，零新增依赖；数据量小 |
| 分层 | 校验、存储、路由三层 | 5 类写操作共用校验；便于单元测试，避免 app.py 膨胀 |
| 搜索 | 服务端过滤 | PRD 6.3 明确服务端支持；避免前端全量数据 |
| 并发 | 条件 `UPDATE` + `BEGIN IMMEDIATE` 读改写 | 防超卖；SQLite 写串行，简单可靠 |
| ISBN 存储 | 规范化后存储 | 唯一性与搜索一致，忽略连字符差异 |
| 表单抽象 | 新增/修改共用一个表单组件；借出/还回共用数量组件；删除/批删共用确认组件 | 每组交互规则一致，真实复用 |
| 分页 | 本期不实现 | PRD 推荐默认；响应结构预留扩展空间 |
| 前端 API | 独立 `api/books.js` | 7 个端点统一 baseURL 与错误提取，页面不重复 axios 细节 |

## 4. 数据模型与持久化

### 4.1 表结构

```sql
CREATE TABLE IF NOT EXISTS books (
  id          TEXT PRIMARY KEY,
  title       TEXT NOT NULL,
  isbn        TEXT NOT NULL UNIQUE,
  author      TEXT NOT NULL,
  publisher   TEXT NOT NULL,
  publish_date TEXT NULL,
  status      TEXT NOT NULL DEFAULT 'normal'
              CHECK (status IN ('normal','disabled')),
  total       INTEGER NOT NULL CHECK (total >= 1),
  available   INTEGER NOT NULL CHECK (available >= 0 AND available <= total),
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date);
```

- `isbn` 存规范化值（去空格/连字符、末位 `x` 大写），`UNIQUE` 由数据库兜底。
- `id` 为 `uuid.uuid4().hex`，创建后不变（修复现有 PUT 缺陷）。
- `publish_date` 存 `YYYY-MM-DD` 或 `NULL`；字符串比较等价于日期比较。
- 时间戳为 UTC ISO-8601，仅用于默认排序，不返回给前端。
- DB 文件路径：`BOOKS_DB_PATH` 环境变量，默认 `server/books.db`（加入 `.gitignore`）。
- 连接：每请求一个连接，`PRAGMA journal_mode=WAL`、`PRAGMA busy_timeout=5000`、`PRAGMA foreign_keys=ON`。

### 4.2 JSON 字段映射

| JSON（API/前端） | DB 列 | 类型 | 说明 |
| --- | --- | --- | --- |
| id | id | string | 只读 |
| title | title | string | — |
| isbn | isbn | string | 规范化值；修改不可变 |
| author | author | string | — |
| publisher | publisher | string | — |
| publishDate | publish_date | string\|null | `YYYY-MM-DD` |
| status | status | string | `normal` / `disabled` |
| total | total | integer | ≥1 |
| available | available | integer | 0≤available≤total |

### 4.3 ISBN 规则

1. 规范化：`re.sub(r'[\s-]', '', raw).upper()`。
2. ISBN-10：10 位，前 9 位数字、末位数字或 `X`；加权和 `Σ d_i × (10-i)` 能被 11 整除。
3. ISBN-13：13 位数字；加权和 `Σ d_i × (1 或 3)` 能被 10 整除。
4. 两种长度分别校验；ISBN-10 与 ISBN-13 不互相换算，唯一性作用于规范化字符串（PRD 12.3-6）。
5. 重复时返回 409 `ISBN 已存在`；并发插入由 UNIQUE 约束兜底。

### 4.4 初始化与种子数据

- 应用启动时 `init_schema()`；若 `books` 为空且 `SEED_DEMO_DATA=True`（默认），写入与原型一致的 8 本示例书（覆盖正常/禁用、在库 0/满/部分、有/无出版时间、ISBN-10/13），便于演示与 QA 验证禁用规则。
- 旧版 3 条内存示例数据（无 ISBN 等必填字段）不做迁移：其从未持久化，且无法补造合法书号。
- 重复启动不重复插入（以表计数为条件）。
- 测试通过 `create_app({'BOOKS_DB_PATH': tmp, 'SEED_DEMO_DATA': False})` 使用独立空库。

### 4.5 并发与一致性

- 借出/还回使用单条条件 `UPDATE`，由数据库保证原子性（详见 6.4）。
- 修改（需先读当前已借出数）与批量删除使用 `BEGIN IMMEDIATE` 事务，串行化写操作，避免“校验后库存被并发借走”。
- SQLite `CHECK` 约束 `0 ≤ available ≤ total` 作为最后防线；任何路径都不可能写出负库存。
- WAL + `busy_timeout=5000` 缓解写锁等待；超时返回 500 并记录日志。
- 适用边界：单机、单进程或多进程共享同一 DB 文件；多实例跨机部署超出本期范围（PRD NFR-02 仅要求不超卖）。

## 5. 后端方案

### 5.1 模块职责与关键函数

| 文件 | 内容 |
| --- | --- |
| `server/app.py` | `create_app(config=None)` 工厂；`app = create_app()`；`get_db()`/`close_db()`（`flask.g`）；7 个路由；`ValidationError`→400/409、`NotFound`→404、`sqlite3.IntegrityError`→409 的转换；404/405/500 JSON 错误处理；保留 `GET /ping` |
| `server/validation.py` | `normalize_isbn`、`is_valid_isbn10/13`、`validate_create_payload`、`validate_update_payload`、`validate_quantity`、`normalize_filters`、`ValidationError(errors: dict)` |
| `server/storage.py` | `init_schema`、`seed_demo_books`、`list_books(filters)`、`get_book`、`insert_book`、`update_book`、`delete_book`、`delete_many`、`borrow_book`、`return_book`、`row_to_book` |

- `app.py` 仅做参数解析与编排，不写 SQL、不重复校验规则。
- `validation.py` 与 `storage.py` 均为纯函数/数据访问，便于单测。
- 现有 `GET /ping` 保留，`Ping.vue` 不受影响。

### 5.2 校验规则（服务端为最终判定）

| 字段 | 规则 | 错误信息 |
| --- | --- | --- |
| title | 去首尾空格后 1–50 个字符 | `请输入书名` / `书名长度需为 1-50` |
| isbn | 必填；规范化后 ISBN-10/13 校验通过 | `请输入 ISBN` / `ISBN 格式不正确` |
| author | 1–50 个字符 | `请输入作者` / `作者长度需为 1-50` |
| publisher | 1–50 个字符 | `请输入出版社` / `出版社长度需为 1-50` |
| publishDate | 可空；`^\d{4}-\d{2}-\d{2}$` 且 `datetime.strptime` 合法 | `出版时间格式应为 YYYY-MM-DD` |
| status | 必须是 `normal` / `disabled` | `状态取值不合法` |
| total | JSON 整数（非 bool）且 ≥1，上限 999999 | `总数必须为不小于 1 的整数` |
| available | JSON 整数且 0 ≤ available ≤ total | `在库数必须为 0 到总数之间的整数` |
| 修改 total | `new_total >= current_total - current_available` | `总数不能小于已借出数（N）` |
| 借出数量 | 整数 1 ≤ q ≤ available；status 必须 normal | `借出数量必须为不小于 1 的整数` / `在库数不足` / `该图书已禁用，无法借出` |
| 还回数量 | 整数 1 ≤ q ≤ total - available | `还回数量必须为不小于 1 的整数` / `还回数量超过已借出数` |

- 字符长度按 Unicode 码点计数（Python `len`），前端用 `Array.from(str).length` 对齐，避免 emoji 长度不一致。
- 空字符串 `publishDate` 规范化为 `null`。
- 严格接受 JSON 原生整数；字符串、浮点、布尔一律 400。

### 5.3 创建/修改/删除处理

- **创建**：校验 → 插入（`id=uuid4().hex`，时间戳）→ 201。ISBN 冲突捕获 `IntegrityError` → 409。
- **修改**：`BEGIN IMMEDIATE` → 读取当前行（404）→ 校验（含已借出数）→ 原地 `UPDATE`（id 不变）→ 返回最新行。请求携带 `isbn` 且规范化值不等于原值 → 400 `ISBN 不可修改`；未携带则忽略。
- **删除**：不存在 → 404；存在则删除（不校验是否有借出，PRD 12.3-2）。
- **批量删除**：去重、限 100；逐个删除，收集 `deleted` / `failed`；不回滚（PRD 6.7）。

### 5.4 借出/还回原子流程

```mermaid
sequenceDiagram
  participant UI as Books.vue
  participant API as Flask API
  participant DB as SQLite
  UI->>API: POST /books/{id}/borrow {quantity}
  API->>API: 校验 quantity 为正整数
  API->>DB: UPDATE books SET available=available-?, updated_at=? WHERE id=? AND status='normal' AND available>=?
  alt rowcount = 1
    DB-->>API: 更新成功
    API->>DB: SELECT 最新记录
    API-->>UI: 200 {status, message, book}
  else rowcount = 0
    API->>DB: SELECT 当前记录
    alt 记录不存在
      API-->>UI: 404 图书不存在
    else status = disabled
      API-->>UI: 409 该图书已禁用，无法借出
    else available < quantity
      API-->>UI: 409 在库数不足（当前 N）
    end
    UI->>UI: 提示错误并刷新列表
  end
```

还回条件更新：

```sql
UPDATE books
SET available = available + :qty, updated_at = :now
WHERE id = :id AND total - available >= :qty;
```

- `rowcount=0` 时再查记录区分 404 与 `还回数量超过已借出数`。
- 条件更新 + `CHECK (available <= total)` 保证并发下不超卖、不超还。
- 无需显式锁；语句本身即事务。

### 5.5 权限与错误处理

- 本期无鉴权（PRD 11）；CORS 维持现有全开放配置，仅用于演示环境。
- 统一错误体：`{"status":"error","message":"...","errors":{"field":"..."}}`；`errors` 可选。
- 404/405 返回 JSON 而非 Flask HTML；500 记录服务端日志，响应不包含堆栈、SQL 或文件路径（NFR-05）。
- 所有 SQL 使用参数绑定，杜绝注入；`title` LIKE 参数转义 `%`、`_` 后以 `ESCAPE '\\'` 匹配。

## 6. 前端方案

### 6.1 页面与组件

```mermaid
flowchart TD
  APP[App.vue 导航：图书系统/书籍管理] --> BOOKS[Books.vue]
  BOOKS --> SEARCH[搜索区]
  BOOKS --> TOOLBAR[新增/批量删除/已选计数]
  BOOKS --> TABLE[表格：复选+8列+操作]
  BOOKS --> FORM[BookFormModal add/edit]
  BOOKS --> QTY[QuantityModal borrow/return]
  BOOKS --> CONF[ConfirmModal delete/batch]
  BOOKS --> ALERT[Alert.vue success/error]
```

- 路由保持 `/` → `Books`；`App.vue` 增加顶部导航，菜单项“图书系统 / 书籍管理”指向 `/`；`/ping` 保留但不在菜单。
- 表格列顺序与 PRD 6.2 一致；操作列按钮按库存/状态禁用。
- 弹窗使用 Bootstrap 5 样式与 `v-if` 自管理显示，不引入 Bootstrap JS；沿用现有 `Books.vue` 手动切换 modal 的方式。
- `Alert.vue` 增加 `variant` 属性（`success`/`danger`，默认 `success`），复用为操作成功/失败提示。

### 6.2 状态与数据流

`Books.vue`（Options API）状态：

| 状态 | 说明 |
| --- | --- |
| `books` | 当前查询结果 |
| `filters` | `{title, isbn, status, publishDateFrom, publishDateTo}` |
| `selectedIds` | 已选 id 数组（Set 语义） |
| `loading` / `saving` | 加载与提交中禁用按钮 |
| `alert` | `{message, variant, visible}`，3 秒自动隐藏 |
| `formModal` | `{visible, mode:'add'|'edit', book, error}` |
| `quantityModal` | `{visible, mode:'borrow'|'return', book, error}` |
| `confirmModal` | `{visible, title, message, action, payload}` |

数据流：

1. 挂载 → `listBooks(filters)` → 渲染表格与条数。
2. 搜索/重置 → 更新 `filters`、清空选择 → 请求列表。
3. 新增/修改 → 表单校验 → `createBook`/`updateBook` → 成功关闭弹窗、提示、重新加载列表；失败保留弹窗并展示服务端 `message`/`errors`。
4. 删除/批量删除 → 确认弹窗（固定文案）→ 接口 → 成功提示并刷新；批量结果显示成功/失败数量。
5. 借出/还回 → 数量校验 → 接口 → 成功提示并刷新；409 时提示原因并刷新，保证库存显示与服务器一致。

### 6.3 交互规则

- 借出按钮：`available <= 0 || status === 'disabled'` 时禁用。
- 还回按钮：`available >= total` 时禁用。
- 批量删除：`selectedIds.length === 0` 时禁用；表头复选框对当前结果全选/取消；搜索或刷新后清空选择。
- 状态徽标：正常绿色、禁用灰色；出版时间为空显示 `-`。
- 空态：`暂无数据`；加载中显示 `加载中…`。
- 删除文案：`确定要删除{title}({isbn})吗？`；批量：首行 `确定要批量删除这些图书吗？`，后续逐行 `{title}({isbn})`。使用文本插值，不使用 `v-html`。
- 修改表单 ISBN 只读；提交体不包含 `isbn`（服务端也拒绝变更）。
- 新增表单默认：状态正常、总数 1、在库数 1、出版时间为空；修改总数时若在库数超过总数，自动下调到总数（与原型一致）。

### 6.4 表单校验

- 客户端规则与 5.2 对齐：必填、长度（码点）、ISBN 校验位、整数与库存范围、修改时总数 ≥ 当前已借出数。
- ISBN 重复：客户端对比当前列表做提示；最终以服务端 409 为准。
- 提交时逐字段错误显示在字段下方；服务端 `errors` 覆盖同名字段错误。
- 数字输入使用 `type="number" step="1"`，提交前仍做 `Number.isInteger` 校验。

### 6.5 错误处理

`api/books.js` 统一提取错误：

```js
export function extractError(error) {
  const data = error.response && error.response.data
  if (data && data.message) return data.message
  return '网络异常，请稍后重试'
}
```

- 400/409：展示服务端 `message`，字段错误映射到表单。
- 404（记录已被他人删除）：提示“图书不存在”，刷新列表。
- 网络/超时：通用提示，保留表单内容。
- 所有写操作成功后重新拉取列表，避免前端状态与库存不一致（AC-15/17/20）。

### 6.6 复用与新增文件

| 文件 | 类型 | 复用依据 |
| --- | --- | --- |
| `client/src/components/Books.vue` | 重写 | 页面容器 |
| `client/src/App.vue` | 修改 | 新增导航布局，保留 RouterView |
| `client/src/components/Alert.vue` | 修改 | 现有提示组件，增加 `variant`，被成功/错误场景复用 |
| `client/src/components/BookFormModal.vue` | 新增 | 新增与修改共用同一表单与校验 |
| `client/src/components/QuantityModal.vue` | 新增 | 借出与还回共用数量交互，仅范围与文案不同 |
| `client/src/components/ConfirmModal.vue` | 新增 | 删除与批量删除共用确认交互 |
| `client/src/api/books.js` | 新增 | 7 个端点统一封装与错误提取 |

- 不引入 Pinia/Vuex、UI 组件库或 TypeScript 迁移；状态仅存在页面组件内。
- 现有 `Ping.vue`、`HelloWorld.vue` 不动。

## 7. 前后端接口契约

### 7.1 通用约定

- Base URL：`http://localhost:5001`（前端 `VITE_API_BASE` 可覆盖）。
- 请求/响应 `Content-Type: application/json; charset=utf-8`。
- 成功：2xx；错误：400 参数/校验、404 不存在、409 业务冲突（ISBN 重复、库存不足、已禁用）、500 服务器错误。
- Book JSON 字段固定为：`id,title,isbn,author,publisher,publishDate,status,total,available`；不返回时间戳。
- 错误体：

```json
{
  "status": "error",
  "message": "在库数不足（当前 2）",
  "errors": { "available": "在库数必须为 0 到总数之间的整数" }
}
```

### 7.2 GET /books — 列表与搜索

查询参数（均可选）：

| 参数 | 类型 | 规则 |
| --- | --- | --- |
| title | string | 去空格后模糊匹配，忽略大小写 |
| isbn | string | 规范化后精确匹配 |
| status | string | `normal` / `disabled` |
| publishDateFrom | string | `YYYY-MM-DD`，含边界 |
| publishDateTo | string | `YYYY-MM-DD`，含边界 |

- 多条件 AND；日期参数非法 → 400。有日期条件时，`publishDate` 为空的记录不命中。
- 排序：`created_at DESC, id DESC`。
- 响应 200：

```json
{
  "status": "success",
  "books": [
    {
      "id": "b1f0...",
      "title": "流畅的 Python",
      "isbn": "9787111213826",
      "author": "Luciano Ramalho",
      "publisher": "人民邮电出版社",
      "publishDate": "2017-05-01",
      "status": "normal",
      "total": 3,
      "available": 1
    }
  ],
  "total": 1
}
```

- `total` 为本次结果条数；未来分页可在不破坏现有字段的前提下增加 `page`/`pageSize`（本期不实现）。

### 7.3 POST /books — 新增

请求：

```json
{
  "title": "深入理解计算机系统",
  "isbn": "978-7-111-54493-7",
  "author": "Randal E. Bryant",
  "publisher": "机械工业出版社",
  "publishDate": "2016-11-01",
  "status": "normal",
  "total": 4,
  "available": 4
}
```

- 必填：title、isbn、author、publisher、status、total、available；`publishDate` 可空/省略。
- ISBN 以规范化值存储与返回。
- 成功 201：

```json
{ "status": "success", "message": "新增成功", "book": { "id": "...", "...": "..." } }
```

- 400 校验失败；409 `ISBN 已存在`。

### 7.4 PUT /books/{id} — 修改

请求：

```json
{
  "title": "深入理解计算机系统（原书第 3 版）",
  "author": "Randal E. Bryant",
  "publisher": "机械工业出版社",
  "publishDate": "2016-11-01",
  "status": "normal",
  "total": 5,
  "available": 4
}
```

- 必填：title、author、publisher、status、total、available。
- 不发送 `isbn`；若发送且规范化值与原值不同 → 400 `ISBN 不可修改`。
- 校验 `total >= 当前已借出数`；`0 <= available <= total`。
- 成功 200，`book.id` 与修改前一致；404 不存在。
- 示例错误（400）：`{"status":"error","message":"总数不能小于已借出数（3）","errors":{"total":"总数不能小于已借出数（3）"}}`。

### 7.5 DELETE /books/{id} — 删除

- 成功 200：`{"status":"success","message":"删除成功"}`。
- 404：`{"status":"error","message":"图书不存在"}`。
- 不校验借出数量（PRD 12.3-2）。

### 7.6 POST /books/batch-delete — 批量删除

请求：

```json
{ "ids": ["id1", "id2"] }
```

- `ids` 必须为非空字符串数组，去重后 ≤100，否则 400。
- 逐条删除，不回滚。
- 成功 200：

```json
{
  "status": "success",
  "message": "批量删除完成：成功 1 本，失败 1 本",
  "deleted": ["id1"],
  "failed": [{ "id": "id2", "message": "图书不存在" }]
}
```

### 7.7 POST /books/{id}/borrow — 借出

请求：`{"quantity": 2}`

- `quantity` 为正整数；图书存在；`status=normal`；`quantity <= available`。
- 成功 200：`{"status":"success","message":"借出成功","book":{...}}`。
- 404 不存在；409 已禁用或在库数不足（`message` 带当前在库数）。
- 并发下成功次数不超过原在库数（AC-20）。

### 7.8 POST /books/{id}/return — 还回

请求：`{"quantity": 1}`

- `quantity` 为正整数；`quantity <= total - available`。
- 成功 200：`{"status":"success","message":"还回成功","book":{...}}`。
- 404 不存在；409 `还回数量超过已借出数（N）`。
- 状态禁用不影响还回（PRD 12.3-1）。

### 7.9 错误码汇总

| HTTP | 场景 | 示例 message |
| --- | --- | --- |
| 400 | 字段缺失/格式/长度/整数/范围、非法日期参数、ISBN 修改 | `书名长度需为 1-50` / `出版时间格式应为 YYYY-MM-DD` |
| 404 | 单条操作的 id 不存在 | `图书不存在` |
| 409 | ISBN 重复、库存不足、超还、禁用借出 | `ISBN 已存在` / `在库数不足（当前 0）` |
| 500 | 未预期异常/数据库锁超时 | `服务器内部错误` |

## 8. 关键流程与边界情况

### 8.1 代表流程

- **新增**：表单默认值 → 客户端校验 → `POST /books` → 201 → 关闭并刷新。
- **修改**：回填（ISBN 只读）→ 客户端校验（总数 ≥ 已借出）→ `PUT` → 200 → 刷新；id 不变（AC-10）。
- **借出**：弹窗显示可借数 → `POST .../borrow` → 原子扣减 → 刷新；409 时提示并刷新。
- **还回**：弹窗显示可还数 → `POST .../return` → 原子增加 → 刷新。
- **删除/批删**：固定文案确认 → 接口 → 刷新；批删展示成功/失败数。

### 8.2 边界情况

| 场景 | 期望行为 |
| --- | --- |
| 新增/修改时多个字段同时非法 | 400，`errors` 返回全部字段错误；前端逐字段展示 |
| ISBN 带连字符/空格/x 小写 | 规范化后校验与唯一性判断；返回规范化值 |
| 并发插入相同 ISBN | UNIQUE 约束命中，后者 409 |
| 修改 total 小于当前已借出数 | 400，提示已借出数（PRD 12.3-4） |
| 修改 total 后 available > total | 400；前端修改总数时自动下调在库数 |
| 借出 available=0 / status=disabled | 409；按钮同时禁用 |
| 借出数量 0、负数、小数、超库存 | 400（非正整数）/ 409（超库存） |
| 还回 lent=0 / 超已借出 | 409；按钮同时禁用 |
| 两请求并发借出 | 条件 UPDATE 串行，成功总量 ≤ 原在库数，available ≥ 0 |
| 删除有借出记录的图书 | 允许，记录与其借出数一并删除 |
| 批量删除含不存在 id | 成功项删除，失败项列在 `failed`，不回滚 |
| 搜索无结果 | 200，`books: []`，前端显示“暂无数据” |
| 出版时间范围只有一端 | 单边过滤；空出版时间的记录不命中 |
| 非法日期参数（如 2025-13-40） | 400 |
| 请求体非 JSON/字段类型错误 | 400，不抛 500 |
| 记录被他人删除后操作 | 404，前端提示并刷新 |
| emoji 等 Unicode 书名 | 按码点计长，前后端一致 |

## 9. 现有能力复用与新增抽象

**复用**：

- Flask 路由、`flask_cors`、`status/message` JSON 风格（`server/app.py`）。
- Vue 3 + Options API、vue-router、axios、Bootstrap 5 CSS（`client/package.json`、`Books.vue`）。
- `Alert.vue` 提示组件（扩展 `variant`，默认行为不变）。
- 现有 modal 手动切换方式（`show d-block` + backdrop），避免引入 Bootstrap JS。

**新增抽象及依据**：

| 抽象 | 依据 |
| --- | --- |
| `validation.py` | 7 个写/查询端点共用 ISBN、字段、数量、日期规则；避免规则散落 |
| `storage.py` | 所有端点共用连接、事务、行映射；借还原子逻辑集中 |
| `BookFormModal.vue` | 新增与修改共用同一表单（字段、校验、错误显示） |
| `QuantityModal.vue` | 借出与还回共用数量输入与范围校验 |
| `ConfirmModal.vue` | 删除与批量删除共用固定文案确认 |
| `api/books.js` | 7 个端点共用 baseURL、超时与错误提取 |

不引入与本需求无关的框架、中间件或重构（无 ORM、无状态库、无 UI 库、无 TypeScript 迁移）。

## 10. 风险、依赖与发布

| 风险/依赖 | 影响 | 应对 |
| --- | --- | --- |
| SQLite 写并发 | 多写时可能出现 `database is locked` | WAL + `busy_timeout=5000`；写操作短事务；超时返回 500 并记录日志 |
| 多实例部署 | SQLite 跨机共享不可行 | 本期不涉及；部署单实例或后续换服务端数据库 |
| 种子数据 | 首次启动写入 8 本示例书 | 仅空表时执行；测试禁用；删除 DB 文件可重置 |
| 旧内存数据 | 无持久化数据可迁移 | 不迁移，已在 4.4 说明 |
| `PUT` 行为变化 | 旧前端仅传 title/author/read 将 400 | 前后端同批次发布；无外部调用方（演示应用） |
| Bootstrap 4/5 写法混用 | 旧弹窗样式风险 | 新组件统一 Bootstrap 5 语义；不改无关页面 |
| ISBN 规范化存储 | 展示值不含连字符 | 与 PRD 5.3 一致；搜索输入可带连字符 |
| 时间/时区 | 出版时间为纯日期 | 仅做字符串/日期比较，不做时区转换 |
| 网络错误/重复提交 | 数据重复或状态陈旧 | 提交中禁用按钮；成功后统一刷新列表 |

发布方式：随代码分支交付；后端无新依赖（`requirements.txt` 不变），前端无新依赖（`package.json` 不变）。运行方式不变：`flask run --port=5001` 与 `npm run dev`。

## 11. 验证要求

### 11.1 自动化（新增 `server/tests/test_books.py`，标准库 unittest + Flask test client）

| 测试组 | 覆盖 |
| --- | --- |
| ISBN | 合法 ISBN-10/13、非法校验位、连字符/空格/x 规范化、重复 409 |
| 列表/搜索 | 书名模糊（大小写）、ISBN 精确、状态、日期范围边界、无日期排除、组合 AND、非法日期 400 |
| 新增 | 必填/长度/整数/范围、201、默认数据、ISBN 唯一 |
| 修改 | id 不变、ISBN 不可改、总数 < 已借出 400、available > total 400、404 |
| 删除/批删 | 单删 200/404；批删成功/失败清单、超过 100 或空 400 |
| 借出 | 正常扣减、available=0、禁用、超量、非整数 |
| 还回 | 正常增加、lent=0、超量、禁用状态可还回 |
| 并发 | 多线程借出同一本书，成功数 ≤ 原 available，最终 available ≥ 0（AC-20） |
| 持久化 | 使用同一 DB 文件重建 app 后数据仍在（NFR-01） |

- 测试使用临时 DB 与 `SEED_DEMO_DATA=False`，互不污染。

### 11.2 手工/构建验证

1. `cd server && flask run --port=5001`，`cd client && npm install && npm run dev`；`npm run build` 必须通过。
2. 按 AC 清单逐项验证（见第 12 节）：重点检查固定确认文案、ISBN 只读、按钮禁用、借还边界、搜索组合。
3. 用浏览器开发者工具确认失败请求展示服务端 `message`，成功后列表刷新。
4. 并发验证：两个浏览器标签同时借出同一本书，库存不为负、成功总量不超过原在库数。

### 11.3 性能

- 常规数据量 ≤10,000：`title LIKE '%x%'` 全表扫描可接受；状态/日期列有索引；接口 P95 目标 ≤500ms。
- 若数据量增长，后续增加分页与全文/前缀索引（不在本期）。

## 12. 需求覆盖核对

| 需求 | 设计落点 |
| --- | --- |
| FR-01 菜单 | 6.1、App.vue |
| FR-02 列表 | 6.1、6.3、7.2 |
| FR-03 搜索 | 5.1、7.2、8.2 |
| FR-04 新增 | 5.3、6.2、7.3 |
| FR-05 修改 | 5.3、7.4（id 不变、ISBN 只读） |
| FR-06 删除 | 5.3、6.3、7.5（固定文案） |
| FR-07 批量删除 | 5.3、7.6（固定文案、失败清单） |
| FR-08 借出 | 5.4、7.7、8.2 |
| FR-09 还回 | 5.4、7.8、8.2 |
| 7.1 字段校验 | 5.2、6.4 |
| 7.2 库存规则 | 4.5、5.2、5.4 |
| 7.3 ISBN 唯一 | 4.3、5.3、7.9 |
| 7.4 固定文案 | 6.3 |
| NFR-01 持久化 | 4.1、4.4、11.1 |
| NFR-02 并发 | 4.5、5.4、11.1、11.2 |
| NFR-03 性能 | 11.3 |
| AC-01~AC-02 | 6.1、6.3、11.2 |
| AC-03~AC-07 | 7.2、11.1 |
| AC-08~AC-10 | 7.3、7.4、11.1 |
| AC-11~AC-13 | 6.3、7.5、7.6、11.1 |
| AC-14~AC-18 | 5.4、7.7、7.8、11.1 |
| AC-19 | 5.2、7.4 |
| AC-20 | 4.5、5.4、11.1（并发测试） |

## 13. 返工变更摘要

不适用：本需求为首次设计，无返工反馈。后续如有返工，将在此补充变更摘要及对前端、后端、QA 的影响。

## 14. 待确认事项状态

以下沿用 PRD 12.3 的产品推荐默认，设计中已按此实现；若业务方变更结论，影响点为标注模块：

| # | 事项 | 采用结论 | 变更影响 |
| --- | --- | --- | --- |
| 1 | 禁用状态借还 | 禁借、允许还 | 借出接口条件更新；前端借出按钮禁用 |
| 2 | 删除有未还图书 | 允许删除 | DELETE/批删逻辑 |
| 3 | 借阅流水 | 本期不做 | 无流水表；借还仅改在库数 |
| 4 | 修改总数低于已借出 | 拒绝 | PUT 校验与提示 |
| 5 | 分页与排序 | 不分页，创建时间倒序 | GET 全量返回 |
| 6 | ISBN-10/13 归一 | 不归一，各自唯一 | ISBN 校验与唯一约束 |

## 15. 设计自检

- [x] 覆盖 PRD FR-01～FR-09、7.1～7.4 与全部 AC。
- [x] 前后端字段名、类型、默认值、错误语义一致（第 4.2、7 节）。
- [x] 引用的现有文件与行为均来自实际代码（`server/app.py`、`client/src/**`）。
- [x] 新增模块均有复用依据（第 9 节）。
- [x] 并发、持久化、初始化、性能与发布风险已说明（第 4、10、11 节）。
- [x] 图表与文字一致；待确认事项按推荐默认明确标注，未作为已定业务结论伪装。
