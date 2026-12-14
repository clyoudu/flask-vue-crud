#!/usr/bin/env python3
"""重启持久化用例（对应 docs/10012/test-case.md TC-277）。

两阶段执行，由 run_qa.sh 在两次启动之间调用：
    python3 persistence_qa.py --mode prepare --state /tmp/qa_state.json
    # 重启服务（同一 BOOKS_DB_PATH）
    python3 persistence_qa.py --mode verify  --state /tmp/qa_state.json

实现未交付时本脚本不执行；仅做语法检查。
"""

import argparse
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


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


def prepare(state_path):
    token = int(time.time() * 1000)
    payload = {
        "title": "QA-持久化-%d" % token,
        "isbn": isbn13(),
        "author": "QA作者",
        "publisher": "QA出版社",
        "publishDate": "2025-06-25",
        "status": "normal",
    }
    code, body = api("POST", "/books", payload)
    check(code == 201, "prepare 建书失败: %s %s" % (code, body))
    book = body["book"]
    copies = []
    for grid in (5, 6):
        copy_no = api("GET", "/books/%s/copies" % book["id"])[1]["nextCopyNo"]
        code, body = api("POST", "/books/%s/copies" % book["id"],
                         {"location": "F1-Z18-S2-L%d-5-%d"
                          % (grid, copy_no),
                          "remark": "持久化复本"})
        check(code == 201, "prepare 新增复本失败: %s %s" % (code, body))
        copies.append(body["copy"])
    code, body = api("POST", "/books/%s/borrow" % book["id"],
                     {"copyIds": [copies[0]["id"]], "operator": "持久化借出人",
                      "remark": "重启前借出"})
    check(code == 200 and body["succeeded"], "prepare 借出失败: %s" % body)
    code, data = api("GET", "/books/%s/copies" % book["id"])
    state = {
        "bookId": book["id"],
        "isbn": book["isbn"],
        "title": book["title"],
        "copies": data["copies"],
        "stats": data["stats"],
        "nextCopyNo": data["nextCopyNo"],
        "borrowBatchId": body.get("batchId"),
        "borrower": "持久化借出人",
        "remark": "重启前借出",
    }
    with open(state_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    print("prepare OK id=%s nextCopyNo=%d" % (book["id"], state["nextCopyNo"]))


def verify(state_path):
    with open(state_path, "r", encoding="utf-8") as handle:
        saved = json.load(handle)
    code, body = api("GET", "/books/%s" % saved["bookId"])
    check(code == 200, "verify 书籍丢失: %s" % body)
    book = body["book"]
    check(book["isbn"] == saved["isbn"], "verify ISBN 变化")
    check(book["total"] == saved["stats"]["total"], "verify total 变化")
    check(book["available"] == saved["stats"]["available"],
          "verify available 变化")
    check(book["borrowed"] == saved["stats"]["borrowed"],
          "verify borrowed 变化")
    code, data = api("GET", "/books/%s/copies" % saved["bookId"])
    check(code == 200, "verify 复本接口失败")
    check(data["nextCopyNo"] == saved["nextCopyNo"],
          "verify nextCopyNo 变化: %s != %s"
          % (data["nextCopyNo"], saved["nextCopyNo"]))
    by_id = {copy["id"]: copy for copy in data["copies"]}
    for expected in saved["copies"]:
        actual = by_id.get(expected["id"])
        check(actual is not None, "verify 复本丢失 %s" % expected["id"])
        for field in ("copyNo", "location", "status", "remark", "borrower"):
            check(actual[field] == expected[field],
                  "verify 复本 %s 字段 %s 变化: %r != %r"
                  % (expected["copyNo"], field, actual[field],
                     expected[field]))
    borrow_id = saved["copies"][0]["id"]
    code, flows = api("GET", "/books/%s/copies/%s/flows"
                      % (saved["bookId"], borrow_id))
    check(code == 200, "verify 复本流水失败")
    borrows = [f for f in flows["flows"] if f["action"] == "borrow"]
    check(len(borrows) == 1,
          "verify borrow 流水应唯一，实际 %d" % len(borrows))
    check(borrows[0]["operator"] == saved["borrower"], "verify 借出人流水变化")
    check(borrows[0]["remark"] == saved["remark"], "verify 备注流水变化")
    if saved.get("borrowBatchId"):
        check(borrows[0]["batchId"] == saved["borrowBatchId"],
              "verify batchId 变化")
    code, global_body = api("GET", "/flows?" + urllib.parse.urlencode({
        "isbn": saved["isbn"],
        "from": (date.today() - timedelta(days=91)).isoformat(),
        "to": date.today().isoformat(),
        "action": "borrow"}))
    check(code == 200, "verify 全局流水失败")
    check(global_body["total"] == 1,
          "verify 全局流水应 1 条，实际 %d" % global_body["total"])
    api("POST", "/books/%s/return" % saved["bookId"],
        {"copyIds": [borrow_id], "operator": "QA清理"})
    api("DELETE", "/books/%s" % saved["bookId"])
    print("verify OK id=%s 重启后书籍/复本/流水/序列一致" % saved["bookId"])


def main():
    global BASE_URL
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=("prepare", "verify"))
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--state", default="/tmp/qa10012_persistence_state.json")
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")
    if args.mode == "prepare":
        prepare(args.state)
    else:
        verify(args.state)


if __name__ == "__main__":
    main()
