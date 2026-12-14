"""书籍/复本/操作流水 SQLite 存储层：表结构、连接、迁移、种子与数据访问。

复本编号使用书籍级持久序列 books.last_copy_no（严格不复用）；
借出/还回使用 BEGIN IMMEDIATE 事务 + 单条条件 UPDATE 保证原子性与并发唯一。
本模块不处理 HTTP 语义。
"""

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from validation import validate_location_matches, validate_update_payload

COPY_NO_MAX = 999999
FLOW_PAGE_SIZE = 20


class NotFound(Exception):
    def __init__(self, message='图书不存在'):
        self.message = message
        super().__init__(message)


class Conflict(Exception):
    pass


BOOKS_TABLE_SQL = """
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
)
"""

BOOKS_V2_TABLE_SQL = """
CREATE TABLE books_v2 (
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
)
"""

COPIES_TABLE_SQL = """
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
)
"""

FLOWS_TABLE_SQL = """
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
)
"""

META_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
)
"""

INDEX_SQL = (
    'CREATE INDEX IF NOT EXISTS idx_books_status ON books(status)',
    'CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date)',
    'CREATE INDEX IF NOT EXISTS idx_copies_book ON copies(book_id)',
    'CREATE INDEX IF NOT EXISTS idx_copies_book_status ON copies(book_id, status)',
    'CREATE INDEX IF NOT EXISTS idx_copies_book_borrower ON copies(book_id, borrower)',
    'CREATE INDEX IF NOT EXISTS idx_flows_operated ON flows(operated_at DESC, id DESC)',
    'CREATE INDEX IF NOT EXISTS idx_flows_copy ON flows(copy_id, operated_at DESC)',
    'CREATE INDEX IF NOT EXISTS idx_flows_book ON flows(book_id, operated_at DESC)',
    'CREATE INDEX IF NOT EXISTS idx_flows_action ON flows(action, operated_at DESC)',
)

BOOK_COLUMNS = (
    'b.id, b.title, b.isbn, b.author, b.publisher, b.publish_date, '
    'b.status, b.created_at, b.updated_at, '
    'COALESCE(c.total, 0) AS total, '
    'COALESCE(c.available, 0) AS available, '
    'COALESCE(c.borrowed, 0) AS borrowed'
)

BOOKS_FROM = """
FROM books b
LEFT JOIN (
  SELECT book_id,
         COUNT(*) AS total,
         SUM(CASE WHEN status = 'normal' AND borrower IS NULL THEN 1 ELSE 0 END) AS available,
         SUM(CASE WHEN borrower IS NOT NULL THEN 1 ELSE 0 END) AS borrowed
  FROM copies GROUP BY book_id
) c ON c.book_id = b.id
"""

SEED_BOOKS = [
    {'title': 'Python 编程：从入门到实践', 'isbn': '9787115428028', 'author': 'Eric Matthes',
     'publisher': '人民邮电出版社', 'publish_date': '2016-07-01', 'status': 'normal',
     'total': 5, 'available': 5},
    {'title': '流畅的 Python', 'isbn': '9787111213826', 'author': 'Luciano Ramalho',
     'publisher': '人民邮电出版社', 'publish_date': '2017-05-01', 'status': 'normal',
     'total': 3, 'available': 1},
    {'title': '活着', 'isbn': '9787506365437', 'author': '余华',
     'publisher': '作家出版社', 'publish_date': '2012-08-01', 'status': 'normal',
     'total': 2, 'available': 0},
    {'title': 'C 程序设计语言', 'isbn': '0131103628', 'author': 'Brian W. Kernighan',
     'publisher': 'Prentice Hall', 'publish_date': '1988-03-22', 'status': 'disabled',
     'total': 1, 'available': 1},
    {'title': '深入理解计算机系统', 'isbn': '0306406152', 'author': 'Randal E. Bryant',
     'publisher': '机械工业出版社', 'publish_date': '2016-11-01', 'status': 'normal',
     'total': 4, 'available': 2},
    {'title': '红楼梦', 'isbn': '9787020002207', 'author': '曹雪芹',
     'publisher': '人民文学出版社', 'publish_date': '1996-12-01', 'status': 'normal',
     'total': 2, 'available': 2},
    {'title': '百年孤独', 'isbn': '9787544253994', 'author': '加西亚·马尔克斯',
     'publisher': '南海出版公司', 'publish_date': None, 'status': 'normal',
     'total': 1, 'available': 1},
    {'title': 'JavaScript 高级程序设计', 'isbn': '9787108009821', 'author': 'Nicholas C. Zakas',
     'publisher': '人民邮电出版社', 'publish_date': '2020-06-01', 'status': 'disabled',
     'total': 3, 'available': 3},
]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def now_local_iso():
    return datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def connect(db_path):
    connection = sqlite3.connect(db_path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA busy_timeout=5000')
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA foreign_keys=ON')
    return connection


def _table_exists(connection, name):
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,)).fetchone()
    return row is not None


def _table_columns(connection, name):
    return [row['name'] for row in connection.execute(
        'PRAGMA table_info(%s)' % name)]


def init_schema(db_path):
    connection = connect(db_path)
    try:
        connection.execute(META_TABLE_SQL)
        connection.execute(COPIES_TABLE_SQL)
        connection.execute(FLOWS_TABLE_SQL)
        if not _table_exists(connection, 'books'):
            connection.execute(BOOKS_TABLE_SQL)
        elif 'total' in _table_columns(connection, 'books'):
            _migrate_legacy_books(connection)
        elif 'last_copy_no' not in _table_columns(connection, 'books'):
            connection.execute(
                'ALTER TABLE books ADD COLUMN last_copy_no INTEGER NOT NULL DEFAULT 0')
        connection.execute(
            "INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('schema_version', '2')")
        for statement in INDEX_SQL:
            connection.execute(statement)
    finally:
        connection.close()


def _insert_migrated_copies(connection, book_id, total, available):
    timestamp = now_iso()
    for copy_no in range(1, total + 1):
        borrower = None if copy_no <= available else '历史数据'
        connection.execute(
            'INSERT INTO copies '
            '(id, book_id, copy_no, location, status, remark, borrower, '
            'created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (uuid.uuid4().hex, book_id, copy_no, None, 'normal', None,
             borrower, timestamp, timestamp))


def _migrate_legacy_books(connection):
    """把含 total/available 的旧 books 重建为 last_copy_no 结构并生成复本。"""
    connection.execute('BEGIN IMMEDIATE')
    try:
        rows = connection.execute('SELECT * FROM books').fetchall()
        connection.execute(BOOKS_V2_TABLE_SQL)
        for row in rows:
            connection.execute(
                'INSERT INTO books_v2 '
                '(id, title, isbn, author, publisher, publish_date, status, '
                'last_copy_no, created_at, updated_at) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (row['id'], row['title'], row['isbn'], row['author'],
                 row['publisher'], row['publish_date'], row['status'],
                 row['total'], row['created_at'], row['updated_at']))
        connection.execute('DROP TABLE books')
        connection.execute('ALTER TABLE books_v2 RENAME TO books')
        connection.execute(
            'CREATE INDEX IF NOT EXISTS idx_books_status ON books(status)')
        connection.execute(
            'CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date)')
        for row in rows:
            _insert_migrated_copies(
                connection, row['id'], row['total'], row['available'])
        connection.execute(
            "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', '2')")
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise


def seed_demo_books(db_path):
    connection = connect(db_path)
    try:
        count = connection.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        if count:
            return
        base_time = datetime.now(timezone.utc)
        connection.execute('BEGIN IMMEDIATE')
        try:
            for offset, seed in enumerate(SEED_BOOKS):
                timestamp = (base_time - timedelta(seconds=offset)).isoformat(
                    timespec='microseconds')
                book_id = uuid.uuid4().hex
                connection.execute(
                    'INSERT INTO books '
                    '(id, title, isbn, author, publisher, publish_date, status, '
                    'last_copy_no, created_at, updated_at) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (book_id, seed['title'], seed['isbn'], seed['author'],
                     seed['publisher'], seed['publish_date'], seed['status'],
                     0, timestamp, timestamp))
                _insert_migrated_copies(
                    connection, book_id, seed['total'], seed['available'])
                connection.execute(
                    'UPDATE books SET last_copy_no = ? WHERE id = ?',
                    (seed['total'], book_id))
            connection.execute('COMMIT')
        except Exception:
            if connection.in_transaction:
                connection.execute('ROLLBACK')
            raise
    finally:
        connection.close()


def row_to_book(row):
    return {
        'id': row['id'],
        'title': row['title'],
        'isbn': row['isbn'],
        'author': row['author'],
        'publisher': row['publisher'],
        'publishDate': row['publish_date'],
        'status': row['status'],
        'total': row['total'],
        'available': row['available'],
        'borrowed': row['borrowed'],
    }


def row_to_copy(row):
    return {
        'id': row['id'],
        'bookId': row['book_id'],
        'copyNo': row['copy_no'],
        'location': row['location'],
        'status': row['status'],
        'remark': row['remark'],
        'borrower': row['borrower'],
    }


def row_to_flow(row):
    return {
        'id': row['id'],
        'bookId': row['book_id'],
        'copyId': row['copy_id'],
        'isbnSnapshot': row['isbn_snapshot'],
        'titleSnapshot': row['title_snapshot'],
        'copyNoSnapshot': row['copy_no_snapshot'],
        'locationSnapshot': row['location_snapshot'],
        'action': row['action'],
        'operator': row['operator'],
        'remark': row['remark'],
        'operatedAt': row['operated_at'],
        'batchId': row['batch_id'],
    }


def _escape_like(value):
    return (value.replace('\\', '\\\\')
            .replace('%', '\\%')
            .replace('_', '\\_'))


def _display_location(location):
    return location if location else '-'


def list_books(connection, filters):
    clauses = []
    params = []
    if filters.get('title'):
        clauses.append("b.title LIKE ? ESCAPE '\\'")
        params.append('%' + _escape_like(filters['title']) + '%')
    if filters.get('isbn'):
        clauses.append('b.isbn = ?')
        params.append(filters['isbn'])
    if filters.get('status'):
        clauses.append('b.status = ?')
        params.append(filters['status'])
    if filters.get('publish_date_from'):
        clauses.append('b.publish_date IS NOT NULL AND b.publish_date >= ?')
        params.append(filters['publish_date_from'])
    if filters.get('publish_date_to'):
        clauses.append('b.publish_date IS NOT NULL AND b.publish_date <= ?')
        params.append(filters['publish_date_to'])

    sql = 'SELECT ' + BOOK_COLUMNS + ' ' + BOOKS_FROM
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY b.created_at DESC, b.id DESC'
    rows = connection.execute(sql, params).fetchall()
    return [row_to_book(row) for row in rows]


def get_book(connection, book_id):
    row = connection.execute(
        'SELECT ' + BOOK_COLUMNS + ' ' + BOOKS_FROM + ' WHERE b.id = ?',
        (book_id,)).fetchone()
    return row_to_book(row) if row is not None else None


def insert_book(connection, data):
    book_id = uuid.uuid4().hex
    timestamp = now_iso()
    connection.execute(
        'INSERT INTO books '
        '(id, title, isbn, author, publisher, publish_date, status, '
        'last_copy_no, created_at, updated_at) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (book_id, data['title'], data['isbn'], data['author'],
         data['publisher'], data['publish_date'], data['status'],
         0, timestamp, timestamp))
    return get_book(connection, book_id)


def update_book(connection, book_id, payload):
    connection.execute('BEGIN IMMEDIATE')
    try:
        row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        if row is None:
            raise NotFound()
        current = {
            'id': row['id'],
            'title': row['title'],
            'isbn': row['isbn'],
            'author': row['author'],
            'publisher': row['publisher'],
            'publishDate': row['publish_date'],
            'status': row['status'],
        }
        data = validate_update_payload(payload, current)
        connection.execute(
            'UPDATE books SET title = ?, author = ?, publisher = ?, '
            'publish_date = ?, status = ?, updated_at = ? WHERE id = ?',
            (data['title'], data['author'], data['publisher'],
             data['publish_date'], data['status'], now_iso(), book_id))
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return get_book(connection, book_id)


def delete_book(connection, book_id):
    connection.execute('BEGIN IMMEDIATE')
    try:
        row = connection.execute(
            'SELECT id FROM books WHERE id = ?', (book_id,)).fetchone()
        if row is None:
            raise NotFound()
        borrowed = connection.execute(
            'SELECT COUNT(*) FROM copies WHERE book_id = ? AND borrower IS NOT NULL',
            (book_id,)).fetchone()[0]
        if borrowed:
            raise Conflict('存在借出中的复本，无法删除')
        connection.execute('DELETE FROM books WHERE id = ?', (book_id,))
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return True


def delete_many(connection, ids):
    deleted = []
    failed = []
    connection.execute('BEGIN IMMEDIATE')
    try:
        for book_id in ids:
            row = connection.execute(
                'SELECT id FROM books WHERE id = ?', (book_id,)).fetchone()
            if row is None:
                failed.append({'id': book_id, 'message': '图书不存在'})
                continue
            borrowed = connection.execute(
                'SELECT COUNT(*) FROM copies WHERE book_id = ? AND borrower IS NOT NULL',
                (book_id,)).fetchone()[0]
            if borrowed:
                failed.append(
                    {'id': book_id, 'message': '存在借出中的复本，无法删除'})
                continue
            connection.execute('DELETE FROM books WHERE id = ?', (book_id,))
            deleted.append(book_id)
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return deleted, failed


def get_copies(connection, book_id):
    book = get_book(connection, book_id)
    if book is None:
        raise NotFound()
    rows = connection.execute(
        'SELECT * FROM copies WHERE book_id = ? ORDER BY copy_no ASC',
        (book_id,)).fetchall()
    stats = {
        'total': len(rows),
        'available': sum(1 for row in rows
                         if row['status'] == 'normal' and row['borrower'] is None),
        'borrowed': sum(1 for row in rows if row['borrower'] is not None),
        'disabled': sum(1 for row in rows if row['status'] == 'disabled'),
    }
    last_no = connection.execute(
        'SELECT last_copy_no FROM books WHERE id = ?',
        (book_id,)).fetchone()['last_copy_no']
    return {
        'book': book,
        'copies': [row_to_copy(row) for row in rows],
        'stats': stats,
        'nextCopyNo': last_no + 1,
    }


def get_copy(connection, book_id, copy_id):
    row = connection.execute(
        'SELECT * FROM copies WHERE id = ? AND book_id = ?',
        (copy_id, book_id)).fetchone()
    return row_to_copy(row) if row is not None else None


def _write_flow(connection, book_row, copy_row, action, operator, remark,
                operated_at, batch_id):
    connection.execute(
        'INSERT INTO flows '
        '(id, book_id, copy_id, isbn_snapshot, title_snapshot, '
        'copy_no_snapshot, location_snapshot, action, operator, remark, '
        'operated_at, batch_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (uuid.uuid4().hex, book_row['id'],
         copy_row['id'] if copy_row is not None else None,
         book_row['isbn'], book_row['title'],
         copy_row['copy_no'] if copy_row is not None else 0,
         _display_location(copy_row['location']) if copy_row is not None else '-',
         action, operator, remark, operated_at, batch_id))


def create_copy(connection, book_id, data):
    connection.execute('BEGIN IMMEDIATE')
    try:
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        if book_row is None:
            raise NotFound()
        next_no = book_row['last_copy_no'] + 1
        if next_no > COPY_NO_MAX:
            raise Conflict('复本编号已达上限')
        if int(data['location'].rsplit('-', 1)[1]) != next_no:
            raise Conflict('复本编号已更新，请刷新后重试')
        timestamp = now_iso()
        connection.execute(
            'UPDATE books SET last_copy_no = ? WHERE id = ?',
            (next_no, book_id))
        copy_id = uuid.uuid4().hex
        connection.execute(
            'INSERT INTO copies '
            '(id, book_id, copy_no, location, status, remark, borrower, '
            'created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (copy_id, book_id, next_no, data['location'], 'normal',
             data['remark'], None, timestamp, timestamp))
        copy_row = connection.execute(
            'SELECT * FROM copies WHERE id = ?', (copy_id,)).fetchone()
        _write_flow(connection, book_row, copy_row, 'copyCreate',
                    data['operator'], '新增复本（位置 %s）' % data['location'],
                    now_local_iso(), uuid.uuid4().hex)
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return get_copy(connection, book_id, copy_id)


def update_copy(connection, book_id, copy_id, data):
    connection.execute('BEGIN IMMEDIATE')
    try:
        copy_row = connection.execute(
            'SELECT * FROM copies WHERE id = ? AND book_id = ?',
            (copy_id, book_id)).fetchone()
        if copy_row is None:
            raise NotFound('复本不存在')
        validate_location_matches(data['location'], copy_row['copy_no'])
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        changes = []
        if data['location'] != copy_row['location']:
            changes.append('位置：%s→%s' % (
                _display_location(copy_row['location']), data['location']))
        if data['remark'] != copy_row['remark']:
            changes.append('备注：%s→%s' % (
                copy_row['remark'] if copy_row['remark'] else '无',
                data['remark'] if data['remark'] else '无'))
        summary = '；'.join(changes) if changes else '无字段变化'
        connection.execute(
            'UPDATE copies SET location = ?, remark = ?, updated_at = ? '
            'WHERE id = ? AND book_id = ?',
            (data['location'], data['remark'], now_iso(), copy_id, book_id))
        new_row = connection.execute(
            'SELECT * FROM copies WHERE id = ?', (copy_id,)).fetchone()
        _write_flow(connection, book_row, new_row, 'copyUpdate',
                    data['operator'], summary, now_local_iso(),
                    uuid.uuid4().hex)
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return get_copy(connection, book_id, copy_id)


def delete_copy(connection, book_id, copy_id):
    connection.execute('BEGIN IMMEDIATE')
    try:
        copy_row = connection.execute(
            'SELECT * FROM copies WHERE id = ? AND book_id = ?',
            (copy_id, book_id)).fetchone()
        if copy_row is None:
            raise NotFound('复本不存在')
        if copy_row['borrower'] is not None:
            raise Conflict('借出中的复本不可删除')
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        summary = '删除复本：编号 %d，位置 %s，备注 %s' % (
            copy_row['copy_no'], _display_location(copy_row['location']),
            copy_row['remark'] if copy_row['remark'] else '无')
        _write_flow(connection, book_row, copy_row, 'copyDelete', None,
                    summary, now_local_iso(), uuid.uuid4().hex)
        connection.execute('DELETE FROM copies WHERE id = ?', (copy_id,))
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return True


def borrow_copies(connection, book_id, copy_ids, operator, remark):
    connection.execute('BEGIN IMMEDIATE')
    try:
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        if book_row is None:
            raise NotFound()
        operated_at = now_local_iso()
        batch_id = uuid.uuid4().hex
        book_disabled = book_row['status'] == 'disabled'
        succeeded = []
        failed = []
        for copy_id in copy_ids:
            row = connection.execute(
                'SELECT * FROM copies WHERE id = ? AND book_id = ?',
                (copy_id, book_id)).fetchone()
            if row is None:
                failed.append({'copyId': copy_id, 'copyNo': None,
                               'message': '复本不存在'})
                continue
            if book_disabled:
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': '书籍已禁用'})
                continue
            if row['status'] == 'disabled':
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': '复本已禁用'})
                continue
            if row['borrower'] is not None:
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': '复本已在借出中'})
                continue
            cursor = connection.execute(
                "UPDATE copies SET borrower = ?, updated_at = ? "
                "WHERE id = ? AND book_id = ? AND status = 'normal' "
                "AND borrower IS NULL",
                (operator, now_iso(), copy_id, book_id))
            if cursor.rowcount != 1:
                message = _borrow_failure_reason(
                    connection, book_id, copy_id)
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': message})
                continue
            _write_flow(connection, book_row, row, 'borrow', operator,
                        remark, operated_at, batch_id)
            succeeded.append({'copyId': copy_id, 'copyNo': row['copy_no']})
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return {
        'batchId': batch_id,
        'operatedAt': operated_at,
        'succeeded': succeeded,
        'failed': failed,
    }


def _borrow_failure_reason(connection, book_id, copy_id):
    row = connection.execute(
        'SELECT * FROM copies WHERE id = ? AND book_id = ?',
        (copy_id, book_id)).fetchone()
    if row is None:
        return '复本不存在'
    if row['status'] == 'disabled':
        return '复本已禁用'
    if row['borrower'] is not None:
        return '复本已在借出中'
    return '复本不可借出'


def return_copies(connection, book_id, copy_ids, operator, remark):
    connection.execute('BEGIN IMMEDIATE')
    try:
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        if book_row is None:
            raise NotFound()
        operated_at = now_local_iso()
        batch_id = uuid.uuid4().hex
        succeeded = []
        failed = []
        for copy_id in copy_ids:
            row = connection.execute(
                'SELECT * FROM copies WHERE id = ? AND book_id = ?',
                (copy_id, book_id)).fetchone()
            if row is None:
                failed.append({'copyId': copy_id, 'copyNo': None,
                               'message': '复本不存在'})
                continue
            if row['status'] == 'disabled':
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': '复本已禁用，无法还回'})
                continue
            if row['borrower'] is None:
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': '复本不在借出状态'})
                continue
            cursor = connection.execute(
                'UPDATE copies SET borrower = NULL, updated_at = ? '
                "WHERE id = ? AND book_id = ? AND status = 'normal' "
                'AND borrower IS NOT NULL',
                (now_iso(), copy_id, book_id))
            if cursor.rowcount != 1:
                message = _return_failure_reason(
                    connection, book_id, copy_id)
                failed.append({'copyId': copy_id, 'copyNo': row['copy_no'],
                               'message': message})
                continue
            _write_flow(connection, book_row, row, 'return', operator,
                        remark, operated_at, batch_id)
            succeeded.append({'copyId': copy_id, 'copyNo': row['copy_no']})
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return {
        'batchId': batch_id,
        'operatedAt': operated_at,
        'succeeded': succeeded,
        'failed': failed,
    }


def _return_failure_reason(connection, book_id, copy_id):
    row = connection.execute(
        'SELECT * FROM copies WHERE id = ? AND book_id = ?',
        (copy_id, book_id)).fetchone()
    if row is None:
        return '复本不存在'
    if row['status'] == 'disabled':
        return '复本已禁用，无法还回'
    if row['borrower'] is None:
        return '复本不在借出状态'
    return '复本不可还回'


def set_copy_status(connection, book_id, copy_id, action, operator,
                    reason=None):
    connection.execute('BEGIN IMMEDIATE')
    try:
        copy_row = connection.execute(
            'SELECT * FROM copies WHERE id = ? AND book_id = ?',
            (copy_id, book_id)).fetchone()
        if copy_row is None:
            raise NotFound('复本不存在')
        book_row = connection.execute(
            'SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        operated_at = now_local_iso()
        batch_id = uuid.uuid4().hex
        if action == 'disable':
            if copy_row['status'] == 'disabled':
                raise Conflict('复本已禁用')
            if copy_row['borrower'] is not None:
                raise Conflict('借出中的复本不可禁用')
            connection.execute(
                "UPDATE copies SET status = 'disabled', remark = ?, "
                'updated_at = ? WHERE id = ? AND book_id = ?',
                (reason, now_iso(), copy_id, book_id))
        else:
            if copy_row['status'] != 'disabled':
                raise Conflict('复本未处于禁用状态')
            connection.execute(
                "UPDATE copies SET status = 'normal', updated_at = ? "
                'WHERE id = ? AND book_id = ?',
                (now_iso(), copy_id, book_id))
        new_row = connection.execute(
            'SELECT * FROM copies WHERE id = ?', (copy_id,)).fetchone()
        if action == 'disable':
            _write_flow(connection, book_row, new_row, 'disable', operator,
                        reason, operated_at, batch_id)
        else:
            _write_flow(connection, book_row, new_row, 'enable', operator,
                        None, operated_at, batch_id)
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return row_to_copy(new_row)


def _flow_filters(filters):
    clauses = ['operated_at >= ?', 'operated_at <= ?']
    params = [filters['from'] + 'T00:00:00', filters['to'] + 'T23:59:59']
    columns = {
        'isbn': 'isbn_snapshot',
        'title': 'title_snapshot',
        'location': 'location_snapshot',
        'operator': 'operator',
        'remark': 'remark',
    }
    for key, column in columns.items():
        if filters.get(key):
            clauses.append(column + " LIKE ? ESCAPE '\\'")
            params.append('%' + _escape_like(filters[key]) + '%')
    if filters.get('action'):
        clauses.append('action = ?')
        params.append(filters['action'])
    return ' AND '.join(clauses), params


def _flow_page(connection, where, params, page):
    total = connection.execute(
        'SELECT COUNT(*) FROM flows WHERE ' + where, params).fetchone()[0]
    offset = (page - 1) * FLOW_PAGE_SIZE
    rows = connection.execute(
        'SELECT * FROM flows WHERE ' + where +
        ' ORDER BY operated_at DESC, id DESC LIMIT ? OFFSET ?',
        params + [FLOW_PAGE_SIZE, offset]).fetchall()
    total_pages = (total + FLOW_PAGE_SIZE - 1) // FLOW_PAGE_SIZE
    return {
        'flows': [row_to_flow(row) for row in rows],
        'page': page,
        'pageSize': FLOW_PAGE_SIZE,
        'total': total,
        'totalPages': total_pages,
    }


def list_flows(connection, filters):
    where, params = _flow_filters(filters)
    return _flow_page(connection, where, params, filters['page'])


def list_copy_flows(connection, book_id, copy_id, page):
    row = connection.execute(
        'SELECT id FROM copies WHERE id = ? AND book_id = ?',
        (copy_id, book_id)).fetchone()
    if row is None:
        raise NotFound('复本不存在')
    return _flow_page(connection, 'copy_id = ?', [copy_id], page)
