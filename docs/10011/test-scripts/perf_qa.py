#!/usr/bin/env python3
"""列表/搜索性能抽样验证（NFR-03 / TC-102）。

先用 sqlite3 直接写入 N 条数据（绕过 API），再对 GET /books 与
GET /books?title=PERFTOKEN 各采样 M 次，输出 P95。
前置：服务与脚本使用同一 BOOKS_DB_PATH；建议在服务启动后执行。

用法：
    python3 perf_qa.py --db-path /tmp/qa_books.db --base-url http://127.0.0.1:5001
"""

import argparse
import json
import math
import sqlite3
import time
import urllib.request
import urllib.error

BASE_URL = "http://127.0.0.1:5001"
TOKEN = "PERFTOKEN"


def ensure_schema(conn):
    conn.executescript(
        """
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
        """
    )


def seed(db_path, rows):
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        ensure_schema(conn)
        now = "2026-01-01T00:00:00Z"
        existing = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        inserted = 0
        for offset in range(rows):
            book_id = "perf-%06d" % offset
            if conn.execute("SELECT 1 FROM books WHERE id=?", (book_id,)).fetchone():
                continue
            conn.execute(
                "INSERT OR IGNORE INTO books (id,title,isbn,author,publisher,"
                "publish_date,status,total,available,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (book_id, "性能测试图书 %06d %s" % (offset, TOKEN),
                 "978%010d" % offset, "性能作者", "性能出版社",
                 "2025-01-01", "normal", 5, 5, now, now),
            )
            inserted += 1
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        print("seed OK: existing=%d inserted=%d total=%d"
              % (existing, inserted, total))
    finally:
        conn.close()


def measure(path, samples):
    timings = []
    for _ in range(samples):
        request = urllib.request.Request(BASE_URL + path,
                                         headers={"Accept": "application/json"})
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=30) as resp:
                resp.read()
                timings.append((time.perf_counter() - started) * 1000)
        except urllib.error.HTTPError as exc:
            exc.read()
            raise SystemExit("请求失败 %s: HTTP %s" % (path, exc.code))
    timings.sort()
    index = max(0, math.ceil(0.95 * len(timings)) - 1)
    return timings[index], sum(timings) / len(timings)


def main():
    global BASE_URL
    parser = argparse.ArgumentParser(description="列表/搜索性能抽样")
    parser.add_argument("--db-path", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:5001")
    parser.add_argument("--rows", type=int, default=10000)
    parser.add_argument("--requests", type=int, default=30)
    parser.add_argument("--max-p95-ms", type=float, default=500.0)
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")

    seed(args.db_path, args.rows)
    failed = False
    for path in ("/books", "/books?title=" + TOKEN):
        p95, avg = measure(path, args.requests)
        verdict = "PASS" if p95 <= args.max_p95_ms else "FAIL"
        print("%s GET %s: p95=%.1fms avg=%.1fms (limit %.0fms)"
              % (verdict, path, p95, avg, args.max_p95_ms))
        failed = failed or p95 > args.max_p95_ms
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
