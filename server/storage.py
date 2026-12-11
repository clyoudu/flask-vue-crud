"""书籍 SQLite 存储层：表结构、连接、种子数据与数据访问。

借出/还回使用单条条件 UPDATE 保证原子性；修改与批量删除使用
BEGIN IMMEDIATE 事务串行化写入。本模块不处理 HTTP 语义。
"""

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from validation import validate_update_payload


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
  id           TEXT PRIMARY KEY,
  title        TEXT NOT NULL,
  isbn         TEXT NOT NULL UNIQUE,
  author       TEXT NOT NULL,
  publisher    TEXT NOT NULL,
  publish_date TEXT NULL,
  status       TEXT NOT NULL DEFAULT 'normal'
               CHECK (status IN ('normal','disabled')),
  total        INTEGER NOT NULL CHECK (total >= 1),
  available    INTEGER NOT NULL CHECK (available >= 0 AND available <= total),
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date);
"""

INSERT_SQL = (
    'INSERT INTO books '
    '(id, title, isbn, author, publisher, publish_date, status, total, available, created_at, updated_at) '
    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
)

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


def connect(db_path):
    connection = sqlite3.connect(db_path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA busy_timeout=5000')
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA foreign_keys=ON')
    return connection


def init_schema(db_path):
    connection = connect(db_path)
    try:
        connection.executescript(SCHEMA)
    finally:
        connection.close()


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
                connection.execute(INSERT_SQL, (
                    uuid.uuid4().hex,
                    seed['title'],
                    seed['isbn'],
                    seed['author'],
                    seed['publisher'],
                    seed['publish_date'],
                    seed['status'],
                    seed['total'],
                    seed['available'],
                    timestamp,
                    timestamp,
                ))
            connection.execute('COMMIT')
        except Exception:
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
    }


def list_books(connection, filters):
    clauses = []
    params = []
    if filters.get('title'):
        escaped = (
            filters['title']
            .replace('\\', '\\\\')
            .replace('%', '\\%')
            .replace('_', '\\_')
        )
        clauses.append("title LIKE ? ESCAPE '\\'")
        params.append('%' + escaped + '%')
    if filters.get('isbn'):
        clauses.append('isbn = ?')
        params.append(filters['isbn'])
    if filters.get('status'):
        clauses.append('status = ?')
        params.append(filters['status'])
    if filters.get('publish_date_from'):
        clauses.append('publish_date IS NOT NULL AND publish_date >= ?')
        params.append(filters['publish_date_from'])
    if filters.get('publish_date_to'):
        clauses.append('publish_date IS NOT NULL AND publish_date <= ?')
        params.append(filters['publish_date_to'])

    sql = 'SELECT * FROM books'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY created_at DESC, id DESC'
    rows = connection.execute(sql, params).fetchall()
    return [row_to_book(row) for row in rows]


def get_book(connection, book_id):
    row = connection.execute('SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
    return row_to_book(row) if row is not None else None


def insert_book(connection, data):
    book_id = uuid.uuid4().hex
    timestamp = now_iso()
    connection.execute(INSERT_SQL, (
        book_id,
        data['title'],
        data['isbn'],
        data['author'],
        data['publisher'],
        data['publish_date'],
        data['status'],
        data['total'],
        data['available'],
        timestamp,
        timestamp,
    ))
    return get_book(connection, book_id)


def update_book(connection, book_id, payload):
    connection.execute('BEGIN IMMEDIATE')
    try:
        row = connection.execute('SELECT * FROM books WHERE id = ?', (book_id,)).fetchone()
        if row is None:
            connection.execute('ROLLBACK')
            raise NotFound(book_id)
        data = validate_update_payload(payload, row_to_book(row))
        connection.execute(
            'UPDATE books SET title = ?, author = ?, publisher = ?, publish_date = ?, '
            'status = ?, total = ?, available = ?, updated_at = ? WHERE id = ?',
            (
                data['title'],
                data['author'],
                data['publisher'],
                data['publish_date'],
                data['status'],
                data['total'],
                data['available'],
                now_iso(),
                book_id,
            ),
        )
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return get_book(connection, book_id)


def delete_book(connection, book_id):
    cursor = connection.execute('DELETE FROM books WHERE id = ?', (book_id,))
    return cursor.rowcount > 0


def delete_many(connection, ids):
    deleted = []
    failed = []
    connection.execute('BEGIN IMMEDIATE')
    try:
        for book_id in ids:
            cursor = connection.execute('DELETE FROM books WHERE id = ?', (book_id,))
            if cursor.rowcount:
                deleted.append(book_id)
            else:
                failed.append({'id': book_id, 'message': '图书不存在'})
        connection.execute('COMMIT')
    except Exception:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    return deleted, failed


def borrow_book(connection, book_id, quantity):
    cursor = connection.execute(
        "UPDATE books SET available = available - ?, updated_at = ? "
        "WHERE id = ? AND status = 'normal' AND available >= ?",
        (quantity, now_iso(), book_id, quantity),
    )
    if cursor.rowcount == 1:
        return get_book(connection, book_id)
    book = get_book(connection, book_id)
    if book is None:
        raise NotFound(book_id)
    if book['status'] == 'disabled':
        raise Conflict('该图书已禁用，无法借出')
    raise Conflict('在库数不足（当前 %d）' % book['available'])


def return_book(connection, book_id, quantity):
    cursor = connection.execute(
        'UPDATE books SET available = available + ?, updated_at = ? '
        'WHERE id = ? AND total - available >= ?',
        (quantity, now_iso(), book_id, quantity),
    )
    if cursor.rowcount == 1:
        return get_book(connection, book_id)
    book = get_book(connection, book_id)
    if book is None:
        raise NotFound(book_id)
    raise Conflict('还回数量超过已借出数（%d）' % (book['total'] - book['available']))
