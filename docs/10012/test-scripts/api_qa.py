#!/usr/bin/env python3
"""书籍复本管理 API 黑盒用例（对应 docs/10012/test-case.md 4.2～4.10、4.13、4.14）。

仅使用 Python 标准库；需先启动后端：
    cd server && BOOKS_DB_PATH=<temp.db> SEED_DEMO_DATA=0 flask run --no-reload --port 5001
用法：
    python3 api_qa.py --base-url http://127.0.0.1:5001

说明：
    - 每条用例自建唯一数据并在结束时清理，不依赖种子数据总量。
    - 方法名与 test-case.md 编号对应（test_tc010_*）。
    - 实现未交付时本脚本不执行；仅做语法检查。
"""

import argparse
import json
import random
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()
_UID = 0


def unique_token():
    global _UID
    _UID += 1
    return "%d%03d" % (int(time.time() * 1000) % 10 ** 9, _UID)


def isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return "".join(str(d) for d in digits)


def with_hyphens(isbn):
    return "%s-%s-%s-%s-%s" % (isbn[:3], isbn[3], isbn[4:7],
                               isbn[7:12], isbn[12])


def location_for(copy_no, grid=5, zone=18):
    return "F1-Z%d-S2-L5-%d-%d" % (zone, grid, copy_no)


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


def api_raw(method, path, body=None, content_type="application/json",
            timeout=20):
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = {"Accept": "application/json", "Content-Type": content_type}
    req = urllib.request.Request(BASE_URL + path, data=data,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def query(params):
    return urllib.parse.urlencode(
        {k: v for k, v in params.items() if v is not None})


class QABase(unittest.TestCase):
    def setUp(self):
        self.books = []

    def tearDown(self):
        for book_id in self.books:
            status, body = api("GET", "/books/%s/copies" % book_id)
            if status == 200:
                for copy in body.get("copies", []):
                    if copy.get("borrower"):
                        api("POST", "/books/%s/return" % book_id,
                            {"copyIds": [copy["id"]],
                             "operator": "QA清理"})
            api("DELETE", "/books/%s" % book_id)

    # ---- 数据构造 ----
    def new_book(self, status="normal", title=None, token=None):
        token = token or unique_token()
        payload = {
            "title": title or ("QA-%s-复本" % token),
            "isbn": isbn13(),
            "author": "QA作者",
            "publisher": "QA出版社",
            "publishDate": "2025-06-01",
            "status": status,
        }
        code, body = api("POST", "/books", payload)
        self.assertEqual(code, 201, body)
        self.books.append(body["book"]["id"])
        return body["book"]

    def get_copies(self, book_id):
        return api("GET", "/books/%s/copies" % book_id)

    def next_copy_no(self, book_id):
        code, body = self.get_copies(book_id)
        self.assertEqual(code, 200, body)
        return body["nextCopyNo"]

    def add_copy(self, book_id, location=None, remark=None, operator=None,
                 expected=201):
        if location is None:
            location = location_for(self.next_copy_no(book_id))
        payload = {"location": location}
        if remark is not None:
            payload["remark"] = remark
        if operator is not None:
            payload["operator"] = operator
        code, body = api("POST", "/books/%s/copies" % book_id, payload)
        if expected == 201:
            self.assertEqual(code, 201, body)
            return body["copy"]
        self.assertEqual(code, expected, body)
        return code, body

    def borrow(self, book_id, copy_ids, operator="张三", remark=None):
        payload = {"copyIds": copy_ids, "operator": operator}
        if remark is not None:
            payload["remark"] = remark
        return api("POST", "/books/%s/borrow" % book_id, payload)

    def do_return(self, book_id, copy_ids, operator="李四", remark=None):
        payload = {"copyIds": copy_ids, "operator": operator}
        if remark is not None:
            payload["remark"] = remark
        return api("POST", "/books/%s/return" % book_id, payload)

    def book_row(self, isbn):
        return api("GET", "/books?" + query({"isbn": isbn}))

    def copy_flows(self, book_id, copy_id, page=None):
        path = "/books/%s/copies/%s/flows" % (book_id, copy_id)
        if page is not None:
            path += "?page=%s" % page
        return api("GET", path)

    def global_flows(self, **params):
        params.setdefault("from", (date.today() - timedelta(days=91)).isoformat())
        params.setdefault("to", date.today().isoformat())
        return api("GET", "/flows?" + query(params))

    def assert_semantic(self, body, *keywords):
        message = str(body.get("message", ""))
        self.assertTrue(any(word in message for word in keywords),
                        "message=%r 期望包含 %r" % (message, keywords))


class BooksTest(QABase):
    def test_tc010_list_derived_counts(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.add_copy(book["id"])
        self.assertEqual(self.borrow(book["id"], [c2["id"]])[0], 200)
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], self.add_copy(book["id"])["id"]),
                         {"operator": "王五", "reason": "测试禁用"})
        self.assertEqual(code, 200, body)
        code, body = self.book_row(book["isbn"])
        self.assertEqual(code, 200, body)
        row = body["books"][0]
        self.assertEqual((row["total"], row["available"], row["borrowed"]),
                         (4, 2, 1))

    def test_tc011_counts_change_with_copy_ops(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        row = self.book_row(book["isbn"])[1]["books"][0]
        self.assertEqual((row["total"], row["available"]), (1, 1))
        self.borrow(book["id"], [copy["id"]])
        row = self.book_row(book["isbn"])[1]["books"][0]
        self.assertEqual((row["total"], row["available"], row["borrowed"]),
                         (1, 0, 1))
        self.do_return(book["id"], [copy["id"]])
        row = self.book_row(book["isbn"])[1]["books"][0]
        self.assertEqual((row["total"], row["available"], row["borrowed"]),
                         (1, 1, 0))
        self.assertEqual(api("DELETE", "/books/%s/copies/%s"
                             % (book["id"], copy["id"]))[0], 200)
        row = self.book_row(book["isbn"])[1]["books"][0]
        self.assertEqual((row["total"], row["available"]), (0, 0))

    def test_tc012_new_book_zero_counts(self):
        book = self.new_book()
        self.assertEqual((book["total"], book["available"], book["borrowed"]),
                         (0, 0, 0))
        code, body = self.get_copies(book["id"])
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copies"], [])
        self.assertEqual(body["stats"], {"total": 0, "available": 0,
                                         "borrowed": 0, "disabled": 0})
        self.assertEqual(body["nextCopyNo"], 1)

    def test_tc014_total_available_ignored(self):
        token = unique_token()
        payload = {"title": "QA-%s-忽略数量" % token, "isbn": isbn13(),
                   "author": "QA", "publisher": "QA", "status": "normal",
                   "total": 99, "available": 99}
        code, body = api("POST", "/books", payload)
        self.assertEqual(code, 201, body)
        self.books.append(body["book"]["id"])
        self.assertEqual(body["book"]["total"], 0)
        code, body = api("PUT", "/books/%s" % self.books[-1],
                         {"title": "QA-%s-忽略数量2" % token,
                          "author": "QA", "publisher": "QA",
                          "status": "normal", "total": 88, "available": 88})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["book"]["total"], 0)
        self.assertEqual(body["book"]["available"], 0)

    def test_tc018_book_search_regression(self):
        token = unique_token()
        book = self.new_book(title="QA-%s-Alpha" % token)
        code, body = api("GET", "/books?" + query({"title": "qa-%s-alpha" % token}))
        self.assertEqual(code, 200)
        self.assertEqual([row["id"] for row in body["books"]], [book["id"]])
        code, body = api("GET", "/books?" + query({"isbn": with_hyphens(book["isbn"])}))
        self.assertEqual([row["id"] for row in body["books"]], [book["id"]])
        code, body = api("GET", "/books?" + query({"status": "normal",
                                                   "title": token}))
        self.assertIn(book["id"], [row["id"] for row in body["books"]])
        code, body = api("GET", "/books?" + query({
            "publishDateFrom": "2025-06-01", "publishDateTo": "2025-06-01"}))
        self.assertIn(book["id"], [row["id"] for row in body["books"]])

    def test_tc019_list_created_desc(self):
        token = unique_token()
        first = self.new_book(title="QA-%s-1" % token)
        time.sleep(0.01)
        second = self.new_book(title="QA-%s-2" % token)
        code, body = api("GET", "/books?" + query({"title": token}))
        ids = [row["id"] for row in body["books"]]
        self.assertEqual(ids[:2], [second["id"], first["id"]])

    def test_tc020_get_book(self):
        book = self.new_book()
        code, body = api("GET", "/books/%s" % book["id"])
        self.assertEqual(code, 200, body)
        self.assertEqual(body["book"]["id"], book["id"])
        code, body = api("GET", "/books/not-exist-%s" % unique_token())
        self.assertEqual(code, 404)
        self.assertIn("图书不存在", body["message"])

    def test_tc022_update_book_keeps_copies(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        before = self.get_copies(book["id"])[1]
        code, body = api("PUT", "/books/%s" % book["id"],
                         {"title": book["title"] + "-改", "author": "QA",
                          "publisher": "QA出版社", "status": "normal"})
        self.assertEqual(code, 200, body)
        after = self.get_copies(book["id"])[1]
        self.assertEqual(after["copies"], before["copies"])
        self.assertEqual(after["nextCopyNo"], before["nextCopyNo"])
        code, flows = self.copy_flows(book["id"], copy["id"])
        self.assertEqual(code, 200, flows)
        self.assertEqual(len(flows["flows"]), 1)

    def test_tc023_book_disable_keeps_copy_state(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = api("PUT", "/books/%s" % book["id"],
                         {"title": book["title"], "author": "QA",
                          "publisher": "QA出版社", "status": "disabled"})
        self.assertEqual(code, 200, body)
        copies = self.get_copies(book["id"])[1]["copies"]
        self.assertEqual(copies[0]["status"], "normal")
        self.assertIsNone(copies[0]["borrower"])
        code, body = self.borrow(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 0)
        self.assert_semantic(body["failed"][0], "书籍已禁用")

    def test_tc024_isbn_immutable(self):
        book = self.new_book()
        code, body = api("PUT", "/books/%s" % book["id"],
                         {"title": book["title"], "author": "QA",
                          "publisher": "QA出版社", "status": "normal",
                          "isbn": isbn13()})
        self.assertIn(code, (400, 409), body)
        code, body = api("GET", "/books/%s" % book["id"])
        self.assertEqual(body["book"]["isbn"], book["isbn"])
        code, body = api("PUT", "/books/%s" % book["id"],
                         {"title": book["title"], "author": "QA",
                          "publisher": "QA出版社", "status": "normal",
                          "isbn": with_hyphens(book["isbn"])})
        self.assertEqual(code, 200, body)

    def test_tc025_book_validation(self):
        bad = [
            {"title": "x", "isbn": "123", "author": "a", "publisher": "p",
             "status": "normal"},
            {"title": "x", "isbn": isbn13(), "author": "a", "publisher": "p",
             "status": "normal", "publishDate": "2025-02-30"},
            {"title": "x" * 51, "isbn": isbn13(), "author": "a",
             "publisher": "p", "status": "normal"},
        ]
        for payload in bad:
            code, body = api("POST", "/books", payload)
            self.assertEqual(code, 400, (payload, body))


class CopiesTest(QABase):
    def test_tc034_copies_contract(self):
        book = self.new_book()
        for _ in range(3):
            self.add_copy(book["id"])
        code, body = self.get_copies(book["id"])
        self.assertEqual(code, 200, body)
        self.assertEqual([c["copyNo"] for c in body["copies"]], [1, 2, 3])
        self.assertEqual(body["book"]["id"], book["id"])
        self.assertEqual(body["stats"]["total"], 3)
        self.assertEqual(body["nextCopyNo"], 4)

    def test_tc035_copies_book_404(self):
        code, body = self.get_copies("not-exist-%s" % unique_token())
        self.assertEqual(code, 404)
        self.assertIn("图书不存在", body["message"])

    def test_tc040_first_copy(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.assertEqual(copy["copyNo"], 1)
        self.assertEqual(copy["status"], "normal")
        self.assertIsNone(copy["borrower"])
        code, flows = self.copy_flows(book["id"], copy["id"])
        self.assertEqual(code, 200)
        self.assertEqual(flows["flows"][0]["action"], "copyCreate")
        self.assertEqual(flows["flows"][0]["copyNoSnapshot"], 1)

    def test_tc041_copy_numbers_sequential(self):
        book = self.new_book()
        numbers = [self.add_copy(book["id"])["copyNo"] for _ in range(3)]
        self.assertEqual(numbers, [1, 2, 3])

    def test_tc042_location_required(self):
        book = self.new_book()
        for payload in ({}, {"location": ""}, {"location": "   "}):
            code, body = api("POST", "/books/%s/copies" % book["id"], payload)
            self.assertEqual(code, 400, (payload, body))
            self.assert_semantic(body, "位置")
        self.assertEqual(self.next_copy_no(book["id"]), 1)

    def test_tc043_invalid_locations(self):
        book = self.new_book()
        bad = ["F1-Z18-S2-L5-5", "F1-Z18-S2-L5-5-2", "X1-Z18-S2-L5-5-1",
               "F1-Z18-S2-L5-0-1", "F1-Z18-S2-L5-5-1-1", "位置", " "]
        for location in bad:
            code, body = self.add_copy(book["id"], location=location,
                                       expected=400)
            self.assert_semantic(body, "位置")
        self.assertEqual(self.next_copy_no(book["id"]), 1)

    def test_tc044_last_segment_mismatch(self):
        book = self.new_book()
        code, body = self.add_copy(book["id"], location=location_for(2),
                                   expected=409)
        self.assert_semantic(body, "复本编号已更新")
        self.assertEqual(self.next_copy_no(book["id"]), 1)
        self.add_copy(book["id"])
        self.assertEqual(len(self.get_copies(book["id"])[1]["copies"]), 1)

    def test_tc045_location_length(self):
        book = self.new_book()
        n = self.next_copy_no(book["id"])
        grid32 = "0" * 17 + "1"
        self.add_copy(book["id"], location="F1-Z1-S1-L1-%s-%d" % (grid32, n))
        n = self.next_copy_no(book["id"])
        grid33 = "0" * 18 + "1"
        code, body = self.add_copy(
            book["id"], location="F1-Z1-S1-L1-%s-%d" % (grid33, n),
            expected=400)
        self.assert_semantic(body, "位置")

    def test_tc046_numeric_bounds(self):
        book = self.new_book()
        n = self.next_copy_no(book["id"])
        self.add_copy(book["id"], location="F1-Z18-S2-L5-5-%d" % n)
        for location in ("F0-Z18-S2-L5-5-%d" % self.next_copy_no(book["id"]),
                         "F1-Z1000000-S2-L5-5-%d" % self.next_copy_no(book["id"]),
                         "F1-Z18-S2-L5-0-%d" % self.next_copy_no(book["id"])):
            code, body = self.add_copy(book["id"], location=location,
                                       expected=400)
            self.assert_semantic(body, "位置")
        n = self.next_copy_no(book["id"])
        copy = self.add_copy(book["id"],
                             location="F01-Z018-S02-L05-005-%d" % n)
        self.assertEqual(copy["copyNo"], n)

    def test_tc047_location_uppercase(self):
        book = self.new_book()
        n = self.next_copy_no(book["id"])
        copy = self.add_copy(book["id"],
                             location=("f1-z18-s2-l5-5-%d" % n))
        self.assertEqual(copy["location"], ("F1-Z18-S2-L5-5-%d" % n))

    def test_tc048_remark_boundary(self):
        book = self.new_book()
        self.add_copy(book["id"], remark="a" * 200)
        code, body = self.add_copy(book["id"], remark="a" * 201,
                                   expected=400)
        self.assert_semantic(body, "备注")

    def test_tc049_operator_boundary(self):
        book = self.new_book()
        self.add_copy(book["id"])
        self.add_copy(book["id"], operator="a")
        self.add_copy(book["id"], operator="a" * 50)
        code, body = self.add_copy(book["id"], operator="a" * 51,
                                   expected=400)
        self.assert_semantic(body, "操作人")

    def test_tc051_copyno_field_ignored(self):
        book = self.new_book()
        n = self.next_copy_no(book["id"])
        code, body = api("POST", "/books/%s/copies" % book["id"],
                         {"location": location_for(n), "copyNo": 99})
        self.assertEqual(code, 201, body)
        self.assertEqual(body["copy"]["copyNo"], n)

    def test_tc052_failure_does_not_consume_number(self):
        book = self.new_book()
        code, body = self.add_copy(book["id"], location=location_for(2),
                                   expected=409)
        self.assertEqual(self.next_copy_no(book["id"]), 1)
        copy = self.add_copy(book["id"])
        self.assertEqual(copy["copyNo"], 1)
        code, flows = self.copy_flows(book["id"], copy["id"])
        self.assertEqual(len(flows["flows"]), 1)

    def test_tc053_update_copy(self):
        book = self.new_book()
        copy = self.add_copy(book["id"], remark="旧备注")
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": location_for(1, grid=6),
                          "remark": "新备注", "operator": "馆藏"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["location"], location_for(1, grid=6))
        code, flows = self.copy_flows(book["id"], copy["id"])
        update = [f for f in flows["flows"] if f["action"] == "copyUpdate"]
        self.assertEqual(len(update), 1)
        self.assertIn("位置", update[0]["remark"])
        self.assertIn("备注", update[0]["remark"])

    def test_tc054_no_change_summary(self):
        book = self.new_book()
        copy = self.add_copy(book["id"], remark="同")
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": copy["location"], "remark": "同"})
        self.assertEqual(code, 200, body)
        code, flows = self.copy_flows(book["id"], copy["id"])
        update = [f for f in flows["flows"] if f["action"] == "copyUpdate"][0]
        self.assertIn("无字段变化", update["remark"])

    def test_tc055_history_snapshot_stable(self):
        book = self.new_book()
        old_location = location_for(1)
        copy = self.add_copy(book["id"], location=old_location)
        api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
            {"location": location_for(1, grid=6)})
        api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
            {"location": location_for(1, grid=7)})
        code, flows = self.copy_flows(book["id"], copy["id"])
        create = [f for f in flows["flows"] if f["action"] == "copyCreate"][0]
        self.assertEqual(create["locationSnapshot"], old_location)

    def test_tc056_update_mismatch(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": location_for(2)})
        self.assertEqual(code, 400, body)
        self.assert_semantic(body, "位置")

    def test_tc057_update_404(self):
        book = self.new_book()
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], "no-%s" % unique_token()),
                         {"location": location_for(1)})
        self.assertEqual(code, 404, body)
        other = self.new_book()
        copy = self.add_copy(other["id"])
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": location_for(copy["copyNo"])})
        self.assertEqual(code, 404, body)

    def test_tc058_update_borrowed_allowed(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": location_for(1, grid=6),
                          "remark": "借出中修改"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["borrower"], "张三")

    def test_tc059_update_disabled_allowed(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = api("PUT", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]),
                         {"location": location_for(1, grid=6),
                          "remark": "禁用后修改"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["status"], "disabled")

    def test_tc061_delete_copy(self):
        book = self.new_book()
        self.add_copy(book["id"])
        copy2 = self.add_copy(book["id"])
        code, body = api("DELETE", "/books/%s/copies/%s"
                         % (book["id"], copy2["id"]))
        self.assertEqual(code, 200, body)
        data = self.get_copies(book["id"])[1]
        self.assertEqual(data["stats"]["total"], 1)
        self.assertEqual(data["nextCopyNo"], 3)
        code, flows = self.global_flows(title=book["title"],
                                        action="copyDelete")
        self.assertEqual(len(flows["flows"]), 1)
        self.assertEqual(flows["flows"][0]["copyNoSnapshot"], 2)

    def test_tc062_delete_borrowed_rejected(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = api("DELETE", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]))
        self.assertEqual(code, 409, body)
        self.assert_semantic(body, "借出中的复本不可删除")

    def test_tc063_delete_copy_404(self):
        book = self.new_book()
        code, body = api("DELETE", "/books/%s/copies/%s"
                         % (book["id"], "no-%s" % unique_token()))
        self.assertEqual(code, 404, body)

    def test_tc064_delete_highest_no_reuse(self):
        book = self.new_book()
        copies = [self.add_copy(book["id"]) for _ in range(3)]
        api("DELETE", "/books/%s/copies/%s"
            % (book["id"], copies[2]["id"]))
        self.assertEqual(self.next_copy_no(book["id"]), 4)
        self.assertEqual(self.add_copy(book["id"])["copyNo"], 4)

    def test_tc065_delete_all_no_reuse(self):
        book = self.new_book()
        copies = [self.add_copy(book["id"]) for _ in range(3)]
        api("DELETE", "/books/%s/copies/%s" % (book["id"], copies[2]["id"]))
        fourth = self.add_copy(book["id"])
        self.assertEqual(fourth["copyNo"], 4)
        for copy in copies[:2] + [fourth]:
            self.assertEqual(api("DELETE", "/books/%s/copies/%s"
                                 % (book["id"], copy["id"]))[0], 200)
        self.assertEqual(self.next_copy_no(book["id"]), 5)
        self.assertEqual(self.add_copy(book["id"])["copyNo"], 5)

    def test_tc066_next_copy_no_not_rollback(self):
        book = self.new_book()
        copies = [self.add_copy(book["id"]) for _ in range(3)]
        api("DELETE", "/books/%s/copies/%s"
            % (book["id"], copies[2]["id"]))
        data = self.get_copies(book["id"])[1]
        self.assertEqual(data["nextCopyNo"], 4)
        self.assertEqual(max(c["copyNo"] for c in data["copies"]), 2)

    def test_tc070_recreate_same_isbn(self):
        token = unique_token()
        book = self.new_book(title="QA-%s-重建" % token)
        self.add_copy(book["id"])
        self.assertEqual(api("DELETE", "/books/%s" % book["id"])[0], 200)
        self.books.remove(book["id"])
        payload = {"title": "QA-%s-重建" % token, "isbn": book["isbn"],
                   "author": "QA", "publisher": "QA", "status": "normal"}
        code, body = api("POST", "/books", payload)
        self.assertEqual(code, 201, body)
        self.books.append(body["book"]["id"])
        self.assertNotEqual(body["book"]["id"], book["id"])
        self.assertEqual(self.add_copy(body["book"]["id"])["copyNo"], 1)

    def test_tc073_delete_disabled_allowed(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = api("DELETE", "/books/%s/copies/%s"
                         % (book["id"], copy["id"]))
        self.assertEqual(code, 200, body)


class BorrowReturnTest(QABase):
    def test_tc081_selection_and_operator_required(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.assertEqual(self.borrow(book["id"], [])[0], 400)
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": [copy["id"]]})
        self.assertEqual(code, 400, body)

    def test_tc082_borrower_boundary(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": [c1["id"]], "operator": ""})
        self.assertEqual(code, 400, body)
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"copyIds": [c1["id"]], "operator": "a" * 51})
        self.assertEqual(code, 400, body)
        self.assertEqual(self.borrow(book["id"], [c1["id"]],
                                     operator="张")[0], 200)
        self.assertEqual(self.borrow(book["id"], [c2["id"]],
                                     operator="a" * 50)[0], 200)

    def test_tc083_batch_borrow(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        code, body = self.borrow(book["id"], [c1["id"], c2["id"]],
                                 operator="张三", remark="批量借阅")
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 2)
        self.assertEqual(body["failed"], [])
        copies = self.get_copies(book["id"])[1]["copies"]
        self.assertTrue(all(c["borrower"] == "张三" for c in copies))
        self.assertEqual(self.get_copies(book["id"])[1]["stats"]["available"], 0)
        batches = set()
        for copy in (c1, c2):
            flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
            borrow = [f for f in flows if f["action"] == "borrow"][0]
            batches.add((borrow["batchId"], borrow["operatedAt"],
                         borrow["operator"], borrow["remark"]))
        self.assertEqual(len(batches), 1)
        self.assertEqual(list(batches)[0][2:], ("张三", "批量借阅"))

    def test_tc085_borrow_flow_snapshot(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], remark="快照")
        flow = [f for f in self.copy_flows(book["id"], copy["id"])[1]["flows"]
                if f["action"] == "borrow"][0]
        self.assertEqual(flow["isbnSnapshot"], book["isbn"])
        self.assertEqual(flow["titleSnapshot"], book["title"])
        self.assertEqual(flow["copyNoSnapshot"], copy["copyNo"])
        self.assertEqual(flow["locationSnapshot"], copy["location"])
        self.assertEqual(flow["operator"], "张三")

    def test_tc086_partial_failure(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.borrow(book["id"], [c1["id"]], operator="先借")
        code, body = self.borrow(book["id"], [c1["id"], c2["id"]],
                                 operator="后借")
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 1)
        self.assertEqual(len(body["failed"]), 1)
        self.assert_semantic(body["failed"][0], "借出")
        copies = self.get_copies(book["id"])[1]["copies"]
        by_no = {c["copyNo"]: c for c in copies}
        self.assertEqual(by_no[1]["borrower"], "先借")
        self.assertEqual(by_no[2]["borrower"], "后借")

    def test_tc088_disabled_book_borrow_rejected(self):
        book = self.new_book(status="disabled")
        copy = self.add_copy(book["id"])
        code, body = self.borrow(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assertEqual(body["succeeded"], [])
        self.assert_semantic(body["failed"][0], "书籍已禁用")
        copies = self.get_copies(book["id"])[1]["copies"]
        self.assertIsNone(copies[0]["borrower"])

    def test_tc089_disabled_copy_borrow_rejected(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = self.borrow(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assert_semantic(body["failed"][0], "复本已禁用")

    def test_tc090_borrow_book_404(self):
        code, body = api("POST", "/books/no-%s/borrow" % unique_token(),
                         {"copyIds": ["x"], "operator": "张三"})
        self.assertEqual(code, 404, body)

    def test_tc091_cross_book_copy(self):
        book_a = self.new_book()
        book_b = self.new_book()
        copy = self.add_copy(book_a["id"])
        code, body = self.borrow(book_b["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assert_semantic(body["failed"][0], "复本不存在")

    def test_tc092_copy_ids_validation(self):
        book = self.new_book()
        for copy_ids in ([], "abc", [123], [None]):
            code, body = api("POST", "/books/%s/borrow" % book["id"],
                             {"copyIds": copy_ids, "operator": "张三"})
            self.assertEqual(code, 400, (copy_ids, body))

    def test_tc093_duplicates_deduped(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = self.borrow(book["id"],
                                 [copy["id"], copy["id"], copy["id"]])
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 1)
        flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
        self.assertEqual(len([f for f in flows if f["action"] == "borrow"]), 1)

    def test_tc094_borrow_remark_boundary(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.assertEqual(self.borrow(book["id"], [c1["id"]],
                                     remark="a" * 200)[0], 200)
        code, body = self.borrow(book["id"], [c2["id"]], remark="a" * 201)
        self.assertEqual(code, 400, body)

    def test_tc096_all_failed_still_200(self):
        book = self.new_book(status="disabled")
        self.add_copy(book["id"])
        self.add_copy(book["id"])
        copies = self.get_copies(book["id"])[1]["copies"]
        code, body = self.borrow(book["id"], [c["id"] for c in copies])
        self.assertEqual(code, 200, body)
        self.assertEqual(body["succeeded"], [])
        self.assertEqual(len(body["failed"]), 2)

    def test_tc099_already_borrowed_reason(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = self.borrow(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assert_semantic(body["failed"][0], "复本已在借出中")

    def test_tc106_returner_required(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = api("POST", "/books/%s/return" % book["id"],
                         {"copyIds": [copy["id"]]})
        self.assertEqual(code, 400, body)

    def test_tc107_batch_return(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.borrow(book["id"], [c1["id"], c2["id"]], operator="借出人")
        code, body = self.do_return(book["id"], [c1["id"], c2["id"]],
                                    operator="李四", remark="批量还回")
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 2)
        copies = self.get_copies(book["id"])[1]["copies"]
        self.assertTrue(all(c["borrower"] is None for c in copies))
        self.assertEqual(self.get_copies(book["id"])[1]["stats"]["available"], 2)

    def test_tc109_return_flow_operator(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], operator="借出人")
        self.do_return(book["id"], [copy["id"]], operator="还回人")
        flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
        ret = [f for f in flows if f["action"] == "return"][0]
        self.assertEqual(ret["operator"], "还回人")

    def test_tc110_disabled_book_can_return(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        api("PUT", "/books/%s" % book["id"],
            {"title": book["title"], "author": "QA",
             "publisher": "QA出版社", "status": "disabled"})
        code, body = self.do_return(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 1)

    def test_tc111_disabled_copy_cannot_return(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = self.do_return(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assert_semantic(body["failed"][0], "禁用")

    def test_tc112_not_borrowed_return(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = self.do_return(book["id"], [copy["id"]])
        self.assertEqual(code, 200, body)
        self.assert_semantic(body["failed"][0], "不在借出状态")

    def test_tc113_return_book_404_and_cross(self):
        code, body = api("POST", "/books/no-%s/return" % unique_token(),
                         {"copyIds": ["x"], "operator": "李四"})
        self.assertEqual(code, 404, body)
        book_a = self.new_book()
        book_b = self.new_book()
        copy = self.add_copy(book_a["id"])
        self.borrow(book_a["id"], [copy["id"]])
        code, body = self.do_return(book_b["id"], [copy["id"]])
        self.assert_semantic(body["failed"][0], "复本不存在")

    def test_tc114_partial_return(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.borrow(book["id"], [c1["id"], c2["id"]])
        self.do_return(book["id"], [c1["id"]])
        code, body = self.do_return(book["id"], [c1["id"], c2["id"]])
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["succeeded"]), 1)
        self.assertEqual(len(body["failed"]), 1)

    def test_tc115_return_remark_boundary(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.borrow(book["id"], [c1["id"], c2["id"]])
        self.assertEqual(self.do_return(book["id"], [c1["id"]],
                                        remark="a" * 200)[0], 200)
        code, body = self.do_return(book["id"], [c2["id"]], remark="a" * 201)
        self.assertEqual(code, 400, body)

    def test_tc117_total_unchanged(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        self.do_return(book["id"], [copy["id"]])
        row = self.book_row(book["isbn"])[1]["books"][0]
        self.assertEqual((row["total"], row["borrowed"], row["available"]),
                         (1, 0, 1))


class StatusTest(QABase):
    def test_tc120_disable_success(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], copy["id"]),
                         {"operator": "王五", "reason": "封面破损"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["status"], "disabled")
        self.assertEqual(body["copy"]["remark"], "封面破损")
        flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
        flow = [f for f in flows if f["action"] == "disable"][0]
        self.assertEqual((flow["operator"], flow["remark"]),
                         ("王五", "封面破损"))

    def test_tc121_disable_validation(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        path = "/books/%s/copies/%s/disable" % (book["id"], copy["id"])
        cases = [
            {"reason": "x"},
            {"operator": "王五"},
            {"operator": "", "reason": "x"},
            {"operator": "a" * 51, "reason": "x"},
            {"operator": "王五", "reason": ""},
            {"operator": "王五", "reason": "a" * 51},
        ]
        for payload in cases:
            code, body = api("POST", path, payload)
            self.assertEqual(code, 400, (payload, body))
        code, body = api("POST", path,
                         {"operator": "a" * 50, "reason": "b" * 50})
        self.assertEqual(code, 200, body)

    def test_tc122_disable_borrowed(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], copy["id"]),
                         {"operator": "王五", "reason": "破损"})
        self.assertEqual(code, 409, body)
        self.assert_semantic(body, "借出中的复本不可禁用")

    def test_tc123_disable_twice(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        path = "/books/%s/copies/%s/disable" % (book["id"], copy["id"])
        api("POST", path, {"operator": "王五", "reason": "破损"})
        code, body = api("POST", path, {"operator": "王五", "reason": "再次"})
        self.assertEqual(code, 409, body)

    def test_tc124_disable_overwrites_remark(self):
        book = self.new_book()
        copy = self.add_copy(book["id"], remark="轻微磨损")
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], copy["id"]),
                         {"operator": "王五", "reason": "丢失"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["remark"], "丢失")

    def test_tc125_enable_success(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = api("POST", "/books/%s/copies/%s/enable"
                         % (book["id"], copy["id"]), {"operator": "赵六"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["copy"]["status"], "normal")
        flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
        flow = [f for f in flows if f["action"] == "enable"][0]
        self.assertEqual(flow["operator"], "赵六")

    def test_tc126_enable_keeps_reason(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "书页缺失"})
        api("POST", "/books/%s/copies/%s/enable" % (book["id"], copy["id"]),
            {"operator": "赵六"})
        copies = self.get_copies(book["id"])[1]["copies"]
        self.assertEqual(copies[0]["remark"], "书页缺失")

    def test_tc127_enable_non_disabled(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        code, body = api("POST", "/books/%s/copies/%s/enable"
                         % (book["id"], copy["id"]), {"operator": "赵六"})
        self.assertEqual(code, 409, body)

    def test_tc128_enable_operator_required(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        path = "/books/%s/copies/%s/enable" % (book["id"], copy["id"])
        for payload in ({}, {"operator": ""}, {"operator": "a" * 51}):
            code, body = api("POST", path, payload)
            self.assertEqual(code, 400, (payload, body))

    def test_tc129_disabled_book_copy_disable(self):
        book = self.new_book(status="disabled")
        copy = self.add_copy(book["id"])
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book["id"], copy["id"]),
                         {"operator": "王五", "reason": "破损"})
        self.assertEqual(code, 200, body)

    def test_tc131_disabled_copy_cannot_borrow_return(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = self.borrow(book["id"], [copy["id"]])
        self.assert_semantic(body["failed"][0], "复本已禁用")
        code, body = self.do_return(book["id"], [copy["id"]])
        self.assert_semantic(body["failed"][0], "禁用")

    def test_tc134_enable_flow_remark_empty(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], copy["id"]),
            {"operator": "王五", "reason": "破损"})
        api("POST", "/books/%s/copies/%s/enable" % (book["id"], copy["id"]),
            {"operator": "赵六"})
        flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
        flow = [f for f in flows if f["action"] == "enable"][0]
        self.assertIn(flow["remark"], (None, ""))


class CopyFlowTest(QABase):
    def test_tc140_copy_flows_fields_desc(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
            {"location": location_for(1, grid=6)})
        self.borrow(book["id"], [copy["id"]])
        code, body = self.copy_flows(book["id"], copy["id"])
        self.assertEqual(code, 200, body)
        self.assertGreaterEqual(len(body["flows"]), 3)
        for field in ("operatedAt", "action", "operator", "remark"):
            self.assertIn(field, body["flows"][0])
        times = [f["operatedAt"] for f in body["flows"]]
        self.assertEqual(times, sorted(times, reverse=True))

    def test_tc141_copy_flows_pagination(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        for i in range(20):
            api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
                {"location": location_for(1, grid=i + 2)})
        code, page1 = self.copy_flows(book["id"], copy["id"], page=1)
        code, page2 = self.copy_flows(book["id"], copy["id"], page=2)
        self.assertEqual(len(page1["flows"]), 20)
        self.assertEqual(len(page2["flows"]), 1)
        self.assertEqual(page1["total"], 21)
        self.assertEqual(page1["totalPages"], 2)

    def test_tc143_copy_flows_404(self):
        book = self.new_book()
        code, body = self.copy_flows(book["id"], "no-%s" % unique_token())
        self.assertEqual(code, 404, body)

    def test_tc145_copy_flows_invalid_page(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        for page in (0, -1, "abc"):
            code, body = self.copy_flows(book["id"], copy["id"], page=page)
            self.assertEqual(code, 400, (page, body))

    def test_tc147_deleted_copy_flow_404(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("DELETE", "/books/%s/copies/%s" % (book["id"], copy["id"]))
        code, body = self.copy_flows(book["id"], copy["id"])
        self.assertEqual(code, 404, body)
        code, flows = self.global_flows(title=book["title"],
                                        action="copyDelete")
        self.assertEqual(len(flows["flows"]), 1)

    def test_tc149_batch_shared_fields(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        self.borrow(book["id"], [c1["id"], c2["id"]], operator="张三",
                    remark="同批")
        records = []
        for copy in (c1, c2):
            flows = self.copy_flows(book["id"], copy["id"])[1]["flows"]
            records.append([f for f in flows if f["action"] == "borrow"][0])
        self.assertEqual(records[0]["batchId"], records[1]["batchId"])
        self.assertEqual(records[0]["operatedAt"], records[1]["operatedAt"])
        self.assertEqual(records[0]["operator"], records[1]["operator"])
        self.assertEqual(records[0]["remark"], records[1]["remark"])

    def test_tc150_snapshot_not_current(self):
        book = self.new_book()
        old = location_for(1)
        copy = self.add_copy(book["id"], location=old)
        api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
            {"location": location_for(1, grid=9)})
        create = [f for f in self.copy_flows(book["id"], copy["id"])[1]["flows"]
                  if f["action"] == "copyCreate"][0]
        self.assertEqual(create["locationSnapshot"], old)


class GlobalFlowTest(QABase):
    def test_tc162_isbn_fuzzy(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = self.global_flows(isbn=book["isbn"][:8])
        self.assertEqual(code, 200, body)
        self.assertTrue(body["flows"])
        self.assertTrue(all(f["isbnSnapshot"] == book["isbn"]
                            for f in body["flows"]))

    def test_tc163_title_fuzzy(self):
        token = unique_token()
        book = self.new_book(title="QA-%s-Beta" % token)
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = self.global_flows(title="qa-%s-beta" % token)
        self.assertTrue(body.get("flows"))
        self.assertTrue(all(token in f["titleSnapshot"]
                            for f in body["flows"]))

    def test_tc164_location_fuzzy(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = self.global_flows(title=book["title"], location="Z18")
        self.assertTrue(body.get("flows"))

    def test_tc165_operator_fuzzy(self):
        operator = "张三" + unique_token()
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], operator=operator)
        token = operator[2:]
        code, body = self.global_flows(operator=token, title=book["title"])
        self.assertTrue(body.get("flows"))
        self.assertTrue(all(f["operator"] == operator
                            for f in body["flows"]))

    def test_tc166_remark_fuzzy(self):
        remark = "特别备注" + unique_token()
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], remark=remark)
        code, body = self.global_flows(remark=remark[4:],
                                       title=book["title"])
        self.assertTrue(body.get("flows"))

    def test_tc167_multi_condition_and(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], operator="并发人",
                    remark="交集")
        code, body = self.global_flows(isbn=book["isbn"], title=book["title"],
                                       action="borrow", operator="并发人",
                                       location="Z18", remark="交集")
        self.assertEqual(len(body["flows"]), 1)
        self.assertEqual(body["flows"][0]["action"], "borrow")

    def test_tc168_no_cross_field_match(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], remark="干净备注")
        code, body = self.global_flows(title=book["isbn"])
        self.assertEqual(body["flows"], [])
        code, body = self.global_flows(remark=book["title"])
        self.assertEqual(body["flows"], [])

    def test_tc169_action_exact_all_types(self):
        token = unique_token()
        book = self.new_book(title="QA-%s-动作" % token)
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        c3 = self.add_copy(book["id"])
        c4 = self.add_copy(book["id"])
        api("PUT", "/books/%s/copies/%s" % (book["id"], c1["id"]),
            {"location": location_for(1, grid=6)})
        self.borrow(book["id"], [c2["id"]])
        self.do_return(book["id"], [c2["id"]])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], c3["id"]),
            {"operator": "王五", "reason": "破损"})
        api("POST", "/books/%s/copies/%s/enable" % (book["id"], c3["id"]),
            {"operator": "赵六"})
        api("DELETE", "/books/%s/copies/%s" % (book["id"], c4["id"]))
        actions = ["copyCreate", "copyUpdate", "borrow", "return", "disable",
                   "enable", "copyDelete"]
        for action in actions:
            code, body = self.global_flows(title=token, action=action)
            self.assertEqual(code, 200, (action, body))
            self.assertTrue(body["flows"], "action %s 无结果" % action)
            self.assertTrue(all(f["action"] == action for f in body["flows"]))

    def test_tc170_invalid_action(self):
        for action in ("borr", "borrowX", "BORROW"):
            code, body = self.global_flows(action=action)
            self.assertEqual(code, 400, (action, body))
            self.assert_semantic(body, "操作类型")

    def test_tc173_range_92_vs_93(self):
        today = date.today()
        base = {"title": unique_token()}
        code, body = api("GET", "/flows?" + query(dict(
            base, **{"from": (today - timedelta(days=91)).isoformat(),
                     "to": today.isoformat()})))
        self.assertEqual(code, 200, body)
        code, body = api("GET", "/flows?" + query(dict(
            base, **{"from": (today - timedelta(days=92)).isoformat(),
                     "to": today.isoformat()})))
        self.assertEqual(code, 400, body)
        self.assert_semantic(body, "92")

    def test_tc174_inverted_range(self):
        today = date.today()
        code, body = api("GET", "/flows?" + query({
            "from": today.isoformat(),
            "to": (today - timedelta(days=1)).isoformat()}))
        self.assertEqual(code, 400, body)
        self.assert_semantic(body, "起始日期")

    def test_tc176_missing_or_bad_dates(self):
        code, body = api("GET", "/flows")
        self.assertEqual(code, 400, body)
        today = date.today()
        for from_value in ("2026/01/01", "2026-02-30", "abc"):
            code, body = api("GET", "/flows?" + query(
                {"from": from_value, "to": today.isoformat()}))
            self.assertEqual(code, 400, (from_value, body))

    def test_tc177_like_escaping(self):
        token = unique_token()
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]],
                    remark="ABC100%_wild-%s" % token)
        code, body = self.global_flows(remark="100%", title=book["title"])
        self.assertEqual(len(body["flows"]), 1)
        code, body = self.global_flows(remark="100_", title=book["title"])
        self.assertEqual(body["flows"], [])
        code, body = self.global_flows(remark="_wild", title=book["title"])
        self.assertEqual(len(body["flows"]), 1)

    def test_tc178_empty_result(self):
        code, body = self.global_flows(remark="none-%s" % unique_token())
        self.assertEqual(code, 200, body)
        self.assertEqual(body["flows"], [])

    def test_tc180_total_matches_filter(self):
        token = unique_token()
        book = self.new_book()
        copy = self.add_copy(book["id"])
        for i in range(3):
            self.borrow(book["id"], [copy["id"]], remark="计数%s" % token)
            self.do_return(book["id"], [copy["id"]],
                           remark="计数%s" % token)
        code, body = self.global_flows(remark=token)
        self.assertEqual(body["total"], 6)
        self.assertEqual(len(body["flows"]), 6)

    def test_tc182_snapshot_after_book_delete(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]], remark="删除前")
        self.do_return(book["id"], [copy["id"]])
        self.assertEqual(api("DELETE", "/books/%s" % book["id"])[0], 200)
        self.books.remove(book["id"])
        code, body = self.global_flows(isbn=book["isbn"], title=book["title"],
                                       remark="删除前")
        self.assertEqual(len(body["flows"]), 1)
        flow = body["flows"][0]
        self.assertEqual(flow["titleSnapshot"], book["title"])
        self.assertEqual(flow["isbnSnapshot"], book["isbn"])
        self.assertEqual(flow["copyNoSnapshot"], 1)
        self.assertEqual(flow["locationSnapshot"], copy["location"])

    def test_tc186_time_boundaries(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        today = date.today()
        code, body = self.global_flows(title=book["title"],
                                       **{"from": today.isoformat(),
                                          "to": today.isoformat()})
        self.assertTrue(body["flows"])
        code, body = self.global_flows(
            title=book["title"],
            **{"from": (today - timedelta(days=1)).isoformat(),
               "to": (today - timedelta(days=1)).isoformat()})
        self.assertEqual(body["flows"], [])

    def test_tc187_isbn_hyphen_equivalent(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = self.global_flows(isbn=with_hyphens(book["isbn"]))
        self.assertTrue(body["flows"])

    def test_tc189_maintenance_actions_filter(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        api("PUT", "/books/%s/copies/%s" % (book["id"], copy["id"]),
            {"location": location_for(1, grid=6)})
        api("DELETE", "/books/%s/copies/%s" % (book["id"], copy["id"]))
        for action in ("copyCreate", "copyUpdate", "copyDelete"):
            code, body = self.global_flows(title=book["title"], action=action)
            self.assertEqual(len(body["flows"]), 1, (action, body))


class DeleteBookTest(QABase):
    def test_tc201_delete_with_borrowed(self):
        book = self.new_book()
        copy = self.add_copy(book["id"])
        self.borrow(book["id"], [copy["id"]])
        code, body = api("DELETE", "/books/%s" % book["id"])
        self.assertEqual(code, 409, body)
        self.assert_semantic(body, "存在借出中的复本")
        self.assertEqual(api("GET", "/books/%s" % book["id"])[0], 200)

    def test_tc202_delete_cascades_copies(self):
        book = self.new_book()
        self.add_copy(book["id"])
        disabled = self.add_copy(book["id"])
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], disabled["id"]),
            {"operator": "王五", "reason": "破损"})
        code, body = api("DELETE", "/books/%s" % book["id"])
        self.assertEqual(code, 200, body)
        self.books.remove(book["id"])
        self.assertEqual(api("GET", "/books/%s" % book["id"])[0], 404)
        self.assertEqual(self.get_copies(book["id"])[0], 404)

    def test_tc203_delete_zero_copies(self):
        book = self.new_book()
        self.assertEqual(api("DELETE", "/books/%s" % book["id"])[0], 200)
        self.books.remove(book["id"])

    def test_tc204_delete_404(self):
        code, body = api("DELETE", "/books/no-%s" % unique_token())
        self.assertEqual(code, 404, body)

    def test_tc206_batch_partial(self):
        ok = self.new_book()
        blocked = self.new_book()
        copy = self.add_copy(blocked["id"])
        self.borrow(blocked["id"], [copy["id"]])
        code, body = api("POST", "/books/batch-delete",
                         {"ids": [ok["id"], blocked["id"]]})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["deleted"], [ok["id"]])
        self.books.remove(ok["id"])
        self.assertEqual(len(body["failed"]), 1)
        self.assertIn("存在借出中的复本", body["failed"][0]["message"])

    def test_tc207_batch_all_failed(self):
        ids = []
        for _ in range(2):
            book = self.new_book()
            copy = self.add_copy(book["id"])
            self.borrow(book["id"], [copy["id"]])
            ids.append(book["id"])
        code, body = api("POST", "/books/batch-delete", {"ids": ids})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["deleted"], [])
        self.assertEqual(len(body["failed"]), 2)

    def test_tc209_batch_validation_and_dedupe(self):
        code, body = api("POST", "/books/batch-delete", {"ids": []})
        self.assertEqual(code, 400, body)
        code, body = api("POST", "/books/batch-delete",
                         {"ids": ["x-%d" % i for i in range(101)]})
        self.assertEqual(code, 400, body)
        book = self.new_book()
        code, body = api("POST", "/books/batch-delete",
                         {"ids": [book["id"], book["id"]]})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["deleted"], [book["id"]])
        self.books.remove(book["id"])

    def test_tc212_copies_after_delete_404(self):
        book = self.new_book()
        self.add_copy(book["id"])
        api("DELETE", "/books/%s" % book["id"])
        self.books.remove(book["id"])
        self.assertEqual(self.get_copies(book["id"])[0], 404)

    def test_tc213_search_after_delete(self):
        book = self.new_book()
        api("DELETE", "/books/%s" % book["id"])
        self.books.remove(book["id"])
        code, body = self.book_row(book["isbn"])
        self.assertEqual(body["books"], [])


class ValidationSecurityTest(QABase):
    def test_tc250_operator_table(self):
        book = self.new_book()
        c1 = self.add_copy(book["id"])
        c2 = self.add_copy(book["id"])
        # 借出人
        self.assertEqual(api("POST", "/books/%s/borrow" % book["id"],
                             {"copyIds": [c1["id"]],
                              "operator": "a" * 51})[0], 400)
        # 还回人
        self.borrow(book["id"], [c1["id"]])
        self.assertEqual(api("POST", "/books/%s/return" % book["id"],
                             {"copyIds": [c1["id"]],
                              "operator": ""})[0], 400)
        # 禁用人
        self.assertEqual(api("POST", "/books/%s/copies/%s/disable"
                             % (book["id"], c2["id"]),
                             {"operator": "a" * 51, "reason": "x"})[0], 400)
        # 启用人
        api("POST", "/books/%s/copies/%s/disable" % (book["id"], c2["id"]),
            {"operator": "王五", "reason": "x"})
        self.assertEqual(api("POST", "/books/%s/copies/%s/enable"
                             % (book["id"], c2["id"]),
                             {"operator": "a" * 51})[0], 400)

    def test_tc253_254_server_validation(self):
        book = self.new_book()
        code, body = api("POST", "/books/%s/copies" % book["id"],
                         {"location": "bad"})
        self.assertEqual(code, 400, body)
        self.assertIn("位置", body["message"])

    def test_tc255_no_internal_leak(self):
        cases = [
            ("GET", "/books/no-%s" % unique_token()),
            ("POST", "/books/%s/copies" % "no-%s" % unique_token(),
             {"location": "bad"}),
        ]
        for case in cases:
            method, path = case[0], case[1]
            payload = case[2] if len(case) > 2 else None
            code, raw = api_raw(method, path,
                                json.dumps(payload) if payload else None)
            for needle in ("Traceback", "sqlite3", "/Users/", "SELECT "):
                self.assertNotIn(needle, raw)

    def test_tc256_injection_literal(self):
        token = unique_token()
        payload = {"title": "Robert'); DROP TABLE copies;--%s" % token[:4],
                   "isbn": isbn13(), "author": "QA", "publisher": "QA",
                   "status": "normal"}
        code, body = api("POST", "/books", payload)
        self.assertEqual(code, 201, body)
        self.books.append(body["book"]["id"])
        code, body = self.get_copies(body["book"]["id"])
        self.assertEqual(code, 200, body)
        code, body = api("GET", "/books")
        self.assertEqual(code, 200, body)

    def test_tc258_non_json_body(self):
        code, body = api_raw("POST", "/books", "abc", "text/plain")
        self.assertEqual(code, 400)
        self.assertIn("JSON", body)

    def test_tc259_copy_ids_types(self):
        book = self.new_book()
        for copy_ids in ("abc", {"a": 1}, [None], [1, 2]):
            code, body = api("POST", "/books/%s/borrow" % book["id"],
                             {"copyIds": copy_ids, "operator": "张三"})
            self.assertEqual(code, 400, (copy_ids, body))

    def test_tc260_404_405_json(self):
        code, body = api("GET", "/no-such-%s" % unique_token())
        self.assertEqual(code, 404)
        self.assertIn("message", body)
        code, body = api("PATCH", "/books")
        self.assertEqual(code, 405, body)
        self.assertIn("message", body)

    def test_tc262_cross_book_copy(self):
        book_a = self.new_book()
        book_b = self.new_book()
        copy = self.add_copy(book_a["id"])
        code, body = api("POST", "/books/%s/copies/%s/disable"
                         % (book_b["id"], copy["id"]),
                         {"operator": "王五", "reason": "x"})
        self.assertEqual(code, 404, body)

    def test_tc264_query_param_types(self):
        today = date.today()
        code, body = api("GET", "/flows?" + query({
            "from": (today - timedelta(days=1)).isoformat(),
            "to": today.isoformat(), "page": "abc"}))
        self.assertEqual(code, 400, body)
        code, body = api("GET", "/flows?" + query({
            "from": (today - timedelta(days=1)).isoformat(),
            "to": today.isoformat(), "action": "nope"}))
        self.assertEqual(code, 400, body)

    def test_tc281_legacy_quantity_request(self):
        book = self.new_book()
        self.add_copy(book["id"])
        code, body = api("POST", "/books/%s/borrow" % book["id"],
                         {"quantity": 1, "operator": "张三"})
        self.assertEqual(code, 400, body)


class RegressionTest(QABase):
    def test_tc270_ping(self):
        code, body = api("GET", "/ping")
        self.assertEqual(code, 200)

    def test_tc282_legacy_book_fields(self):
        book = self.new_book()
        code, body = api("PUT", "/books/%s" % book["id"],
                         {"title": book["title"], "author": "QA",
                          "publisher": "QA出版社", "status": "normal",
                          "total": 5, "available": 5})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["book"]["total"], 0)


def main():
    global BASE_URL
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=BASE_URL)
    args, _ = parser.parse_known_args()
    BASE_URL = args.base_url.rstrip("/")
    print("API QA base_url=%s" % BASE_URL)
    program = unittest.main(argv=[sys.argv[0], "-v"], exit=False)
    if not program.result.wasSuccessful():
        sys.exit(1)


if __name__ == "__main__":
    main()
