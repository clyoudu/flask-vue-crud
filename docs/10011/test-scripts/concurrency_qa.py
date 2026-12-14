#!/usr/bin/env python3
"""并发借出/还回一致性验证（AC-20 / NFR-02）。

用法：
    python3 concurrency_qa.py --base-url http://127.0.0.1:5001
对应用例：TC-090、TC-091、TC-092。
"""

import argparse
import json
import random
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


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


def create_book(total, available, status="normal"):
    payload = {
        "title": "QA-并发-%d" % int(time.time() * 1000),
        "isbn": isbn13(),
        "author": "测试作者",
        "publisher": "测试出版社",
        "publishDate": "2025-06-25",
        "status": status,
        "total": total,
        "available": available,
    }
    status_code, body = api("POST", "/books", payload)
    if status_code != 201:
        raise RuntimeError("创建并发测试书失败: %s %s" % (status_code, body))
    return body["book"]


def run_concurrently(target, count):
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(count)

    def worker():
        barrier.wait()
        status, _ = target()
        with lock:
            results.append(status)

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


class ConcurrencyCases(unittest.TestCase):
    def setUp(self):
        self.ids = []

    def tearDown(self):
        for book_id in self.ids:
            api("DELETE", "/books/" + book_id)

    def create(self, total, available):
        book = create_book(total, available)
        self.ids.append(book["id"])
        return book

    def fetch(self, book):
        status, body = api("GET", "/books?isbn=" + book["isbn"])
        self.assertEqual(status, 200, body)
        self.assertEqual(len(body["books"]), 1, body)
        return body["books"][0]

    def test_tc090_parallel_borrow_equal(self):
        book = self.create(10, 10)
        results = run_concurrently(
            lambda: api("POST", "/books/%s/borrow" % book["id"], {"quantity": 1}),
            20)
        successes = results.count(200)
        failures = [code for code in results if code != 200]
        self.assertEqual(successes, 10, results)
        self.assertTrue(all(code == 409 for code in failures), results)
        latest = self.fetch(book)
        self.assertEqual(latest["available"], 0)
        self.assertGreaterEqual(latest["available"], 0)

    def test_tc091_parallel_borrow_unequal(self):
        book = self.create(10, 10)
        results = run_concurrently(
            lambda: api("POST", "/books/%s/borrow" % book["id"], {"quantity": 3}),
            10)
        successes = results.count(200)
        self.assertEqual(successes, 3, results)
        latest = self.fetch(book)
        self.assertEqual(latest["available"], 1)
        self.assertLessEqual(successes * 3, 10)

    def test_tc092_parallel_return(self):
        book = self.create(10, 2)
        results = run_concurrently(
            lambda: api("POST", "/books/%s/return" % book["id"], {"quantity": 3}),
            10)
        successes = results.count(200)
        self.assertEqual(successes, 2, results)
        latest = self.fetch(book)
        self.assertEqual(latest["available"], 8)
        self.assertLessEqual(latest["available"], latest["total"])


def main():
    global BASE_URL
    parser = argparse.ArgumentParser(description="并发借出/还回一致性验证")
    parser.add_argument("--base-url", default="http://127.0.0.1:5001")
    args, _ = parser.parse_known_args()
    BASE_URL = args.base_url.rstrip("/")
    unittest.main(argv=[sys.argv[0]], verbosity=2)


if __name__ == "__main__":
    main()
