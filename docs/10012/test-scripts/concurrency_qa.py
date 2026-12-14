#!/usr/bin/env python3
"""书籍复本管理并发用例（对应 docs/10012/test-case.md 4.12）。

仅使用 Python 标准库；需先启动后端（独立临时库）：
    cd server && BOOKS_DB_PATH=<temp.db> SEED_DEMO_DATA=0 flask run --no-reload --port 5001
用法：
    python3 concurrency_qa.py --base-url http://127.0.0.1:5001

断言不变量：成功次数、唯一借出、编号连续唯一、无 500。实现未交付时
本脚本不执行；仅做语法检查。
"""

import argparse
import json
import random
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()
LOCK = threading.Lock()
_UID = 0


def unique_token():
    global _UID
    with LOCK:
        _UID += 1
    return "%d%03d" % (int(time.time() * 1000) % 10 ** 9, _UID)


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


def location_for(copy_no, grid=5):
    return "F1-Z18-S2-L5-%d-%d" % (grid, copy_no)


def api(method, path, payload=None, timeout=30):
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


def new_book():
    payload = {"title": "QA-并发-%s" % unique_token(), "isbn": isbn13(),
               "author": "QA", "publisher": "QA", "status": "normal"}
    code, body = api("POST", "/books", payload)
    check(code == 201, "建书失败: %s %s" % (code, body))
    return body["book"]


def add_copy(book_id, location=None):
    if location is None:
        code, body = api("GET", "/books/%s/copies" % book_id)
        check(code == 200, "取复本失败: %s" % body)
        location = location_for(body["nextCopyNo"])
    code, body = api("POST", "/books/%s/copies" % book_id,
                     {"location": location})
    check(code == 201, "新增复本失败: %s %s" % (code, body))
    return body["copy"]


def cleanup(book_ids):
    for book_id in book_ids:
        code, body = api("GET", "/books/%s/copies" % book_id)
        if code == 200:
            borrowed = [c["id"] for c in body.get("copies", [])
                        if c.get("borrower")]
            if borrowed:
                api("POST", "/books/%s/return" % book_id,
                    {"copyIds": borrowed, "operator": "QA清理"})
        api("DELETE", "/books/%s" % book_id)


def run_threads(targets):
    threads = [threading.Thread(target=target) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def scenario_same_copy_borrow():
    book = new_book()
    copy = add_copy(book["id"])
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(20)

    def worker(index):
        barrier.wait()
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": [copy["id"]], "operator": "并发%d" % index})
        with lock:
            results.append((code, body))

    run_threads([lambda i=i: worker(i) for i in range(20)])
    succeeded = sum(len(body.get("succeeded", [])) for code, body in results
                    if code == 200)
    check(succeeded == 1, "TC-240 期望恰 1 次借出成功，实际 %d" % succeeded)
    check(all(code == 200 for code, body in results),
          "TC-240 借出接口应 200 逐条返回: %r" % [(c, b) for c, b in results if c != 200])
    code, body = api("GET", "/books/%s/copies" % book["id"])
    borrower = body["copies"][0]["borrower"]
    check(borrower is not None, "TC-240 借出人未写入")
    code, flows = api("GET", "/books/%s/copies/%s/flows"
                      % (book["id"], copy["id"]))
    borrows = [f for f in flows["flows"] if f["action"] == "borrow"]
    check(len(borrows) == 1, "TC-240 期望 1 条 borrow 流水，实际 %d" % len(borrows))
    cleanup([book["id"]])
    print("TC-240 PASS 同一复本 20 线程抢借：1 成功")


def scenario_overlap_batch():
    book = new_book()
    copies = [add_copy(book["id"]) for _ in range(10)]
    ids = [c["id"] for c in copies]
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(10)

    def worker(index):
        barrier.wait()
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": ids, "operator": "批量%d" % index})
        with lock:
            results.append((code, body))

    run_threads([lambda i=i: worker(i) for i in range(10)])
    succeeded_ids = []
    for code, body in results:
        check(code == 200, "TC-241 批量借出应 200: %s %s" % (code, body))
        succeeded_ids.extend(item["copyId"] for item in body.get("succeeded", []))
    check(len(succeeded_ids) == 10,
          "TC-241 期望总成功 10 次，实际 %d" % len(succeeded_ids))
    check(len(set(succeeded_ids)) == 10,
          "TC-241 出现重复成功复本: %r" % succeeded_ids)
    code, body = api("GET", "/books/%s/copies" % book["id"])
    check(all(c["borrower"] for c in body["copies"]), "TC-241 存在未借出复本")
    cleanup([book["id"]])
    print("TC-241 PASS 交叉批量借出：每复本恰 1 次成功")


def scenario_same_copy_return():
    book = new_book()
    copy = add_copy(book["id"])
    code, body = api("POST", "/books/%s/borrow" % book["id"],
                     {"copyIds": [copy["id"]], "operator": "借出人"})
    check(code == 200, "TC-242 准备借出失败: %s" % body)
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(10)

    def worker(index):
        barrier.wait()
        code, body = api("POST", "/books/%s/return" % book["id"],
                         {"copyIds": [copy["id"]], "operator": "还回%d" % index})
        with lock:
            results.append((code, body))

    run_threads([lambda i=i: worker(i) for i in range(10)])
    succeeded = sum(len(body.get("succeeded", [])) for code, body in results)
    check(succeeded == 1, "TC-242 期望恰 1 次还回成功，实际 %d" % succeeded)
    code, flows = api("GET", "/books/%s/copies/%s/flows"
                      % (book["id"], copy["id"]))
    returns = [f for f in flows["flows"] if f["action"] == "return"]
    check(len(returns) == 1, "TC-242 期望 1 条 return 流水，实际 %d" % len(returns))
    cleanup([book["id"]])
    print("TC-242 PASS 同一复本 10 线程抢还：1 成功")


def scenario_same_next_copy_no():
    book = new_book()
    code, body = api("GET", "/books/%s/copies" % book["id"])
    check(code == 200, "TC-243 取 nextCopyNo 失败")
    next_no = body["nextCopyNo"]
    location = location_for(next_no)
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        code, body = api("POST", "/books/%s/copies" % book["id"],
                         {"location": location})
        with lock:
            results.append((code, body))

    run_threads([lambda: worker() for _ in range(2)])
    codes = sorted(code for code, body in results)
    check(codes == [201, 409], "TC-243 期望 201+409，实际 %r" % codes)
    code, body = api("GET", "/books/%s/copies" % book["id"])
    check(body["nextCopyNo"] == next_no + 1,
          "TC-243 序列应只推进 1，实际 next=%d" % body["nextCopyNo"])
    check(len(body["copies"]) == 1, "TC-243 期望仅 1 个复本")
    copy = add_copy(book["id"])
    check(copy["copyNo"] == next_no + 1,
          "TC-243 失败请求消耗编号：期望 %d，实际 %d"
          % (next_no + 1, copy["copyNo"]))
    cleanup([book["id"]])
    print("TC-243 PASS 并发同编号新增：1 成功 1 冲突，不消耗编号")


def scenario_unique_copy_numbers(threads=100):
    book = new_book()
    numbers = []
    errors = []
    lock = threading.Lock()
    barrier = threading.Barrier(threads)

    def worker(index):
        barrier.wait()
        for _ in range(1000):
            code, body = api("GET", "/books/%s/copies" % book["id"])
            if code != 200:
                with lock:
                    errors.append("GET copies %s %s" % (code, body))
                return
            next_no = body["nextCopyNo"]
            code, body = api("POST", "/books/%s/copies" % book["id"],
                             {"location": location_for(next_no, grid=index + 1)})
            if code == 201:
                with lock:
                    numbers.append(body["copy"]["copyNo"])
                return
            if code != 409:
                with lock:
                    errors.append("新增失败 %s %s" % (code, body))
                return
        with lock:
            errors.append("线程 %d 重试 1000 次仍冲突" % index)

    run_threads([lambda i=i: worker(i) for i in range(threads)])
    check(not errors, "TC-245 存在错误: %r" % errors[:3])
    check(len(numbers) == threads,
          "TC-245 期望 %d 个复本，实际 %d" % (threads, len(numbers)))
    check(sorted(numbers) == list(range(1, threads + 1)),
          "TC-245 编号不连续或重复: %r" % sorted(numbers)[:10])
    code, body = api("GET", "/books/%s/copies" % book["id"])
    check(body["nextCopyNo"] == threads + 1,
          "TC-245 nextCopyNo 应为 %d，实际 %d"
          % (threads + 1, body["nextCopyNo"]))
    cleanup([book["id"]])
    print("TC-245 PASS 并发新增 %d 个：编号唯一连续" % threads)


def scenario_mixed_writes_no_500():
    book = new_book()
    copies = [add_copy(book["id"]) for _ in range(10)]
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(20)

    def borrow_worker(index):
        barrier.wait()
        copy = copies[index % len(copies)]
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": [copy["id"]], "operator": "混%d" % index})
        with lock:
            results.append(("borrow", code, body))

    def status_worker(index):
        barrier.wait()
        copy = copies[(index + 5) % len(copies)]
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], copy["id"]),
                         {"operator": "王五", "reason": "并发禁用"})
        with lock:
            results.append(("disable", code, body))

    run_threads([lambda i=i: borrow_worker(i) for i in range(10)] +
                [lambda i=i: status_worker(i) for i in range(10)])
    codes = [code for _, code, _ in results]
    check(500 not in codes, "TC-247 出现 500: %r" % results)
    check(all(code in (200, 409) for code in codes),
          "TC-247 出现非预期状态码: %r" % codes)
    code, body = api("GET", "/books/%s/copies" % book["id"])
    check(code == 200, "TC-247 并发后读取失败")
    for copy in body["copies"]:
        check(not (copy["status"] == "disabled" and copy["borrower"]),
              "TC-248 出现“禁用且借出中”矛盾状态: %r" % copy)
    cleanup([book["id"]])
    print("TC-247/248 PASS 混合并发写：无 500，状态自洽")


def main():
    global BASE_URL
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--add-threads", type=int, default=100)
    args = parser.parse_args()
    BASE_URL = args.base_url.rstrip("/")
    print("并发 QA base_url=%s" % BASE_URL)
    scenario_same_copy_borrow()
    scenario_overlap_batch()
    scenario_same_copy_return()
    scenario_same_next_copy_no()
    scenario_unique_copy_numbers(args.add_threads)
    scenario_mixed_writes_no_500()
    print("ALL CONCURRENCY CHECKS PASSED")


if __name__ == "__main__":
    main()
