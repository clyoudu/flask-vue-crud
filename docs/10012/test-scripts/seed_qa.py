#!/usr/bin/env python3
"""种子初始化用例（对应 docs/10012/test-case.md 4.11，TC-227、TC-228）。

仅使用 Python 标准库。需以空库 + SEED_DEMO_DATA=1 启动后端：
    cd server && BOOKS_DB_PATH=<empty.db> SEED_DEMO_DATA=1 flask run --no-reload --port 5001
    python3 seed_qa.py --mode verify --base-url http://127.0.0.1:5001 --state <state.json>
    python3 seed_qa.py --mode add-book --base-url ... --state ...
    # 重启同一 DB 后
    python3 seed_qa.py --mode verify-restart --base-url ... --state ...

实现未交付时本脚本不执行；仅做语法检查。
"""

import argparse
import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()
SEED_ISBNS = ["9787115428028", "9787111213826", "9787506365437",
              "0131103628", "0306406152", "9787020002207",
              "9787544253994", "9787108009821"]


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


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


def assert_seed_counts(expect_books):
    code, body = api("GET", "/books")
    check(code == 200, "TC-227 GET /books 失败: %s" % body)
    books = body["books"]
    check(len(books) == expect_books,
          "TC-227 期望 %d 本书，实际 %d" % (expect_books, len(books)))
    seed_rows = [row for row in books if row["isbn"] in SEED_ISBNS]
    check(len(seed_rows) == len(SEED_ISBNS),
          "TC-228 种子书缺失或重复: %d" % len(seed_rows))
    total = sum(row["total"] for row in seed_rows)
    available = sum(row["available"] for row in seed_rows)
    borrowed = sum(row["borrowed"] for row in seed_rows)
    check((total, available, borrowed) == (21, 15, 6),
          "TC-227 种子派生应为 21/15/6，实际 %d/%d/%d"
          % (total, available, borrowed))
    for row in seed_rows:
        code, data = api("GET", "/books/%s/copies" % row["id"])
        check(code == 200, "TC-227 取复本失败")
        copies = data["copies"]
        check(len(copies) == row["total"],
              "TC-227 %s 复本数不符" % row["isbn"])
        check([c["copyNo"] for c in copies] ==
              list(range(1, row["total"] + 1)),
              "TC-227 %s 编号不连续" % row["isbn"])
        check(data["nextCopyNo"] == row["total"] + 1,
              "TC-227 %s nextCopyNo 应为 total+1" % row["isbn"])
        for copy in copies:
            check(copy["location"] is None, "TC-227 位置应为空")
            check(copy["remark"] is None, "TC-227 备注应为空")
    today = time.strftime("%Y-%m-%d")
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - 91 * 86400))
    code, body = api("GET", "/flows?" + urllib.parse.urlencode(
        {"from": start, "to": today}))
    check(code == 200, "TC-227 GET /flows 失败")
    check(body["total"] == 0, "TC-227 种子不应生成流水，实际 %d" % body["total"])
    print("seed counts PASS：8 书 / 21 复本 / 15 在库 / 6 借出 / 无流水")


def verify(state_path):
    assert_seed_counts(8)
    with open(state_path, "w", encoding="utf-8") as handle:
        json.dump({"seedIsbns": SEED_ISBNS}, handle)


def add_book(state_path):
    with open(state_path, "r", encoding="utf-8") as handle:
        state = json.load(handle)
    payload = {"title": "QA-种子后新增-%d" % int(time.time() * 1000),
               "isbn": isbn13(), "author": "QA", "publisher": "QA",
               "status": "normal"}
    code, body = api("POST", "/books", payload)
    check(code == 201, "新增书籍失败: %s %s" % (code, body))
    state["addedBookId"] = body["book"]["id"]
    state["addedIsbn"] = body["book"]["isbn"]
    with open(state_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    print("seed add-book PASS id=%s" % body["book"]["id"])


def verify_restart(state_path):
    with open(state_path, "r", encoding="utf-8") as handle:
        state = json.load(handle)
    assert_seed_counts(9)
    code, body = api("GET", "/books?" + urllib.parse.urlencode(
        {"isbn": state["addedIsbn"]}))
    check(code == 200, "TC-228 重启后查询新增书失败")
    check(len(body["books"]) == 1, "TC-228 新增书丢失")
    check(body["books"][0]["id"] == state["addedBookId"],
          "TC-228 新增书 id 变化")
    print("seed restart PASS：不重复写入种子、自建数据保留")


def main():
    global BASE_URL
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True,
                        choices=("verify", "add-book", "verify-restart"))
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--state", default="/tmp/qa10012_seed_state.json")
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")
    if args.mode == "verify":
        verify(args.state)
    elif args.mode == "add-book":
        add_book(args.state)
    else:
        verify_restart(args.state)


if __name__ == "__main__":
    main()
