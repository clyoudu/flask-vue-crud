#!/usr/bin/env python3
"""存量迁移用例（对应 docs/10012/test-case.md 4.11，TC-220～TC-230）。

仅使用 Python 标准库。两阶段：
    # 1) 生成旧结构 DB（books 含 total/available）
    python3 migration_qa.py --mode build --db /tmp/legacy.db
    # 2) 以 BOOKS_DB_PATH=/tmp/legacy.db 启动新版本后端后校验
    python3 migration_qa.py --mode verify --base-url http://127.0.0.1:5001 \
        --state /tmp/migration_state.json
    # 3) 重启同一 DB 后再校验幂等
    python3 migration_qa.py --mode verify-restart --base-url http://127.0.0.1:5001 \
        --state /tmp/migration_state.json

实现未交付时本脚本不执行；仅做语法检查。
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta

BASE_URL = "http://127.0.0.1:5001"

SEED_BOOKS = [
    ("Python 编程：从入门到实践", "9787115428028", "Eric Matthes",
     "人民邮电出版社", "2016-07-01", "normal", 5, 5),
    ("流畅的 Python", "9787111213826", "Luciano Ramalho",
     "人民邮电出版社", "2017-05-01", "normal", 3, 1),
    ("活着", "9787506365437", "余华",
     "作家出版社", "2012-08-01", "normal", 2, 0),
    ("C 程序设计语言", "0131103628", "Brian W. Kernighan",
     "Prentice Hall", "1988-03-22", "disabled", 1, 1),
    ("深入理解计算机系统", "0306406152", "Randal E. Bryant",
     "机械工业出版社", "2016-11-01", "normal", 4, 2),
    ("红楼梦", "9787020002207", "曹雪芹",
     "人民文学出版社", "1996-12-01", "normal", 2, 2),
    ("百年孤独", "9787544253994", "加西亚·马尔克斯",
     "南海出版公司", None, "normal", 1, 1),
    ("JavaScript 高级程序设计", "9787108009821", "Nicholas C. Zakas",
     "人民邮电出版社", "2020-06-01", "disabled", 3, 3),
]

LEGACY_SCHEMA = """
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


def api(method, path, payload=None, timeout=20):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE_URL + path, data=data,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def build_legacy(db_path, force=False):
    if os.path.exists(db_path):
        if not force:
            raise SystemExit("目标已存在：%s（使用 --force 覆盖）" % db_path)
        os.remove(db_path)
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    connection = sqlite3.connect(db_path)
    try:
        connection.executescript(LEGACY_SCHEMA)
        for index, seed in enumerate(SEED_BOOKS):
            title, isbn, author, publisher, publish_date, status, total, \
                available = seed
            stamp = "2026-12-13T10:00:%02d" % index
            connection.execute(
                "INSERT INTO books (id,title,isbn,author,publisher,"
                "publish_date,status,total,available,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, title, isbn, author, publisher,
                 publish_date, status, total, available, stamp, stamp))
        connection.commit()
    finally:
        connection.close()
    print("legacy db built: %s (8 books, 21 copies, 15 available)"
          % db_path)


def expected_map():
    return {seed[1]: seed for seed in SEED_BOOKS}


def assert_schema(db_path):
    connection = sqlite3.connect(db_path)
    try:
        columns = [row[1] for row in
                   connection.execute("PRAGMA table_info(books)")]
        check("total" not in columns, "TC-029 books 仍有 total 列: %r" % columns)
        check("available" not in columns,
              "TC-029 books 仍有 available 列: %r" % columns)
        check("last_copy_no" in columns,
              "TC-223 books 缺少 last_copy_no: %r" % columns)
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]
        for table in ("copies", "flows", "schema_meta"):
            check(table in tables, "缺少表 %s: %r" % (table, tables))
    finally:
        connection.close()


def verify_initial(state):
    expected = expected_map()
    code, body = api("GET", "/books")
    check(code == 200, "TC-222 GET /books 失败: %s" % body)
    books = body["books"]
    check(len(books) == 8, "TC-222 期望 8 本书，实际 %d" % len(books))
    sum_total = sum(row["total"] for row in books)
    sum_available = sum(row["available"] for row in books)
    check((sum_total, sum_available) == (21, 15),
          "TC-222 合计 total/available 应为 21/15，实际 %d/%d"
          % (sum_total, sum_available))
    for row in books:
        seed = expected[row["isbn"]]
        check((row["total"], row["available"]) == (seed[6], seed[7]),
              "TC-222 %s 计数不符: %r != %r"
              % (row["isbn"], (row["total"], row["available"]),
                 (seed[6], seed[7])))
    code, body = api("GET", "/flows?" + urllib.parse.urlencode({
        "from": (date.today() - timedelta(days=91)).isoformat(),
        "to": date.today().isoformat()}))
    check(code == 200, "TC-229 GET /flows 失败: %s" % body)
    check(body["total"] == 0, "TC-229 迁移不应生成流水，实际 %d" % body["total"])
    for row in books:
        seed = expected[row["isbn"]]
        total, available = seed[6], seed[7]
        code, data = api("GET", "/books/%s/copies" % row["id"])
        check(code == 200, "TC-220 取复本失败: %s" % data)
        copies = data["copies"]
        check([c["copyNo"] for c in copies] == list(range(1, total + 1)),
              "TC-220 %s 复本编号应为 1..%d，实际 %r"
              % (row["isbn"], total, [c["copyNo"] for c in copies]))
        check(data["nextCopyNo"] == total + 1,
              "TC-223 %s nextCopyNo 应为 %d，实际 %d"
              % (row["isbn"], total + 1, data["nextCopyNo"]))
        check(data["stats"]["total"] == total,
              "TC-220 %s stats.total 不符" % row["isbn"])
        for entry in copies:
            check(entry["status"] == "normal",
                  "TC-220 %s 迁移复本应为 normal" % row["isbn"])
            check(entry["location"] is None,
                  "TC-221 %s 迁移复本位置应为 null" % row["isbn"])
            check(entry["remark"] is None,
                  "TC-221 %s 迁移复本备注应为 null" % row["isbn"])
            if entry["copyNo"] <= available:
                check(entry["borrower"] is None,
                      "TC-220 %s 前 %d 个应为在库"
                      % (row["isbn"], available))
            else:
                check(entry["borrower"] == "历史数据",
                      "TC-226 %s 借出中复本 borrower 应为“历史数据”，实际 %r"
                      % (row["isbn"], entry["borrower"]))
        if seed[5] == "disabled":
            copy = copies[0]
            code, result = api("POST", "/books/%s/borrow" % row["id"],
                               {"copyIds": [copy["id"]],
                                "operator": "QA迁移"})
            check(code == 200, "TC-225 禁用书借出接口应 200: %s" % result)
            check(not result["succeeded"], "TC-225 禁用书不应借出成功")
            check(any("书籍已禁用" in item.get("message", "")
                      for item in result["failed"]),
                  "TC-225 禁用书借出失败原因不符: %r" % result["failed"])
    fluently = next(row for row in books if row["isbn"] == "9787111213826")
    code, data = api("GET", "/books/%s/copies" % fluently["id"])
    next_no = data["nextCopyNo"]
    code, body = api("POST", "/books/%s/copies" % fluently["id"],
                     {"location": "F1-Z18-S2-L5-5-%d" % next_no})
    check(code == 201, "TC-223 迁移后新增复本失败: %s" % body)
    check(body["copy"]["copyNo"] == 4,
          "TC-223 迁移后首个新增编号应为 4，实际 %d"
          % body["copy"]["copyNo"])
    code, data = api("GET", "/books/%s/copies" % fluently["id"])
    check(data["nextCopyNo"] == 5,
          "TC-223 新增后 nextCopyNo 应为 5，实际 %d" % data["nextCopyNo"])
    state.update({
        "dbPath": state.get("dbPath"),
        "fluentlyBookId": fluently["id"],
        "fluentlyIsbn": fluently["isbn"],
        "expectedTotal": 22,
        "expectedAvailable": 16,
        "nextCopyNo": 5,
        "copyCount": 22,
    })
    print("migration initial verify PASS：21 复本、序列 total+1、禁用书禁借")
    return state


def verify_restart(state):
    code, body = api("GET", "/books")
    check(code == 200, "TC-224 重启后 GET /books 失败")
    sum_total = sum(row["total"] for row in body["books"])
    sum_available = sum(row["available"] for row in body["books"])
    check((sum_total, sum_available) ==
          (state["expectedTotal"], state["expectedAvailable"]),
          "TC-224 重启后合计应为 %d/%d，实际 %d/%d"
          % (state["expectedTotal"], state["expectedAvailable"],
             sum_total, sum_available))
    code, data = api("GET", "/books/%s/copies" % state["fluentlyBookId"])
    check(code == 200, "TC-224 重启后取复本失败")
    numbers = [c["copyNo"] for c in data["copies"]]
    check(numbers == [1, 2, 3, 4],
          "TC-224 重启后复本编号重复/异常: %r" % numbers)
    check(data["nextCopyNo"] == state["nextCopyNo"],
          "TC-224 重启后 nextCopyNo 应为 %d，实际 %d"
          % (state["nextCopyNo"], data["nextCopyNo"]))
    if state.get("dbPath"):
        assert_schema(state["dbPath"])
    print("migration restart verify PASS：幂等、序列不回退")


def main():
    global BASE_URL
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True,
                        choices=("build", "verify", "verify-restart"))
    parser.add_argument("--db", default="/tmp/qa10012_legacy.db")
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--state", default="/tmp/qa10012_migration_state.json")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")
    if args.mode == "build":
        build_legacy(args.db, force=args.force)
        with open(args.state, "w", encoding="utf-8") as handle:
            json.dump({"dbPath": os.path.abspath(args.db)}, handle)
        return
    with open(args.state, "r", encoding="utf-8") as handle:
        state = json.load(handle)
    if args.mode == "verify":
        state = verify_initial(state)
        with open(args.state, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False)
    else:
        verify_restart(state)


if __name__ == "__main__":
    main()
