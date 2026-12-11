#!/usr/bin/env python3
"""重启持久化验证（NFR-01 / TC-093）。

两阶段执行，由 run_qa.sh 在两次启动之间调用：
    python3 persistence_qa.py --mode prepare --state /tmp/qa_state.json
    # 重启服务（同一 BOOKS_DB_PATH）
    python3 persistence_qa.py --mode verify  --state /tmp/qa_state.json
"""

import argparse
import json
import random
import time
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()
FIELDS = ("title", "isbn", "author", "publisher", "publishDate",
          "status", "total", "available")


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


def api(method, path, payload=None, timeout=15):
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


def prepare(state_path):
    payload = {
        "title": "QA-持久化-%s" % int(time.time() * 1000),
        "isbn": isbn13(),
        "author": "持久化作者",
        "publisher": "持久化出版社",
        "publishDate": "2025-06-25",
        "status": "normal",
        "total": 3,
        "available": 1,
    }
    status, body = api("POST", "/books", payload)
    if status != 201:
        raise SystemExit("prepare 失败: %s %s" % (status, body))
    book = body["book"]
    with open(state_path, "w", encoding="utf-8") as handle:
        json.dump(book, handle, ensure_ascii=False)
    print("prepare OK id=%s isbn=%s" % (book["id"], book["isbn"]))


def verify(state_path):
    with open(state_path, "r", encoding="utf-8") as handle:
        saved = json.load(handle)
    status, body = api(
        "GET", "/books?isbn=" + saved["isbn"])
    if status != 200:
        raise SystemExit("verify 失败: GET %s" % status)
    books = body.get("books", [])
    if len(books) != 1:
        raise SystemExit("verify 失败: 期望 1 条记录，实际 %d" % len(books))
    found = books[0]
    if found.get("id") != saved.get("id"):
        raise SystemExit("verify 失败: id 变化 %s != %s"
                         % (found.get("id"), saved.get("id")))
    for field in FIELDS:
        if found.get(field) != saved.get(field):
            raise SystemExit("verify 失败: 字段 %s 不一致 %r != %r"
                             % (field, found.get(field), saved.get(field)))
    api("DELETE", "/books/" + found["id"])
    print("verify OK id=%s 重启后字段一致" % found["id"])


def main():
    global BASE_URL
    parser = argparse.ArgumentParser(description="重启持久化验证")
    parser.add_argument("--mode", choices=("prepare", "verify"), required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:5001")
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")
    if args.mode == "prepare":
        prepare(args.state)
    else:
        verify(args.state)


if __name__ == "__main__":
    main()
