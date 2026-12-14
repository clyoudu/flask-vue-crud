#!/usr/bin/env python3
"""性能抽样（对应 docs/10012/test-case.md TC-275、TC-276，NFR-03）。

    # 1) 直接生成 10k 书 / 100k 复本 / 200k 流水 的新结构 DB
    python3 perf_qa.py --mode seed --db /tmp/qa_perf.db
    # 2) 以 BOOKS_DB_PATH=/tmp/qa_perf.db 启动后端后测量 P95
    python3 perf_qa.py --mode measure --base-url http://127.0.0.1:5001

实现未交付时本脚本不执行；仅做语法检查。
"""

import argparse
import json
import math
import random
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta

BASE_URL = "http://127.0.0.1:5001"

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
  last_copy_no INTEGER NOT NULL DEFAULT 0 CHECK (last_copy_no >= 0),
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
CREATE INDEX IF NOT EXISTS idx_books_publish_date ON books(publish_date);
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
CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""


def api(method, path, timeout=30):
    req = urllib.request.Request(BASE_URL + path,
                                 headers={"Accept": "application/json"},
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def seed(db_path, books=10000, copies_per_book=10, flows=200000):
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript(SCHEMA)
    random.seed(10012)
    now = datetime.now()
    book_rows = []
    copy_rows = []
    flow_rows = []
    copy_pool = []
    for index in range(books):
        book_id = uuid.uuid4().hex
        isbn = "978%010d" % index
        title = "性能测试书-%05d" % index
        timestamp = (now - timedelta(seconds=index)).isoformat(
            timespec="seconds")
        book_rows.append((book_id, title, isbn, "QA作者", "QA出版社",
                          "2020-01-01", "normal", copies_per_book,
                          timestamp, timestamp))
        for copy_no in range(1, copies_per_book + 1):
            copy_id = uuid.uuid4().hex
            location = "F1-Z18-S2-L5-%d-%d" % (copy_no, copy_no)
            copy_rows.append((copy_id, book_id, copy_no, location, "normal",
                              None, None, timestamp, timestamp))
            copy_pool.append((book_id, isbn, title, copy_id, copy_no, location))
    for index in range(flows):
        book_id, isbn, title, copy_id, copy_no, location = \
            copy_pool[index % len(copy_pool)]
        operated = (now - timedelta(seconds=index * 30)).isoformat(
            timespec="seconds")
        flow_rows.append((uuid.uuid4().hex, book_id, copy_id, isbn, title,
                          copy_no, location, "borrow", "性能用户", "性能备注",
                          operated, uuid.uuid4().hex))
    connection.execute("BEGIN")
    connection.executemany(
        "INSERT INTO books (id,title,isbn,author,publisher,publish_date,"
        "status,last_copy_no,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)", book_rows)
    connection.executemany(
        "INSERT INTO copies (id,book_id,copy_no,location,status,remark,"
        "borrower,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        copy_rows)
    connection.executemany(
        "INSERT INTO flows (id,book_id,copy_id,isbn_snapshot,title_snapshot,"
        "copy_no_snapshot,location_snapshot,action,operator,remark,"
        "operated_at,batch_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", flow_rows)
    connection.execute(
        "INSERT OR REPLACE INTO schema_meta (key,value) VALUES ('schema_version','2')")
    connection.commit()
    connection.close()
    print("perf db seeded: %s books=%d copies=%d flows=%d"
          % (db_path, len(book_rows), len(copy_rows), len(flow_rows)))


def p95(samples):
    ordered = sorted(samples)
    index = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
    return ordered[index]


def percentile(samples, ratio):
    ordered = sorted(samples)
    index = max(0, min(len(ordered) - 1,
                       math.ceil(ratio * len(ordered)) - 1))
    return ordered[index]


def measure(base_url, rounds=20, threshold_ms=500):
    global BASE_URL
    BASE_URL = base_url.rstrip("/")
    today = datetime.now().date()
    from_date = (today - timedelta(days=91)).isoformat()
    to_date = today.isoformat()
    books_samples = []
    flows_samples = []
    for _ in range(rounds):
        start = time.perf_counter()
        code, _ = api("GET", "/books")
        books_samples.append((time.perf_counter() - start) * 1000)
        if code != 200:
            raise SystemExit("GET /books 返回 %s" % code)
        start = time.perf_counter()
        query = urllib.parse.urlencode({"from": from_date, "to": to_date,
                                        "page": 1})
        code, _ = api("GET", "/flows?" + query)
        flows_samples.append((time.perf_counter() - start) * 1000)
        if code != 200:
            raise SystemExit("GET /flows 返回 %s" % code)
    books_p95 = p95(books_samples)
    flows_p95 = p95(flows_samples)
    print("books P95=%.1fms P99=%.1fms (n=%d)"
          % (books_p95, percentile(books_samples, 0.99), rounds))
    print("flows P95=%.1fms P99=%.1fms (n=%d)"
          % (flows_p95, percentile(flows_samples, 0.99), rounds))
    if books_p95 > threshold_ms or flows_p95 > threshold_ms:
        raise SystemExit("NFR-03 未达标：P95 阈值 %dms" % threshold_ms)
    print("PERF PASS：书籍列表与全局流水 P95 <= %dms" % threshold_ms)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=("seed", "measure"))
    parser.add_argument("--db", default="/tmp/qa10012_perf.db")
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--threshold-ms", type=int, default=500)
    parser.add_argument("--books", type=int, default=10000)
    parser.add_argument("--copies-per-book", type=int, default=10)
    parser.add_argument("--flows", type=int, default=200000)
    args = parser.parse_args()
    if args.mode == "seed":
        seed(args.db, args.books, args.copies_per_book, args.flows)
    else:
        measure(args.base_url, args.rounds, args.threshold_ms)


if __name__ == "__main__":
    main()
