#!/usr/bin/env python3
"""书籍管理 API 黑盒回归用例（对应 docs/10011/test-case.md）。

仅使用 Python 标准库；需先启动后端：cd server && flask run --port=5001
用法：
    python3 api_qa.py --base-url http://127.0.0.1:5001
说明：
    - 每条用例自建唯一数据并在结束时删除，不依赖种子数据总量。
    - 编号与 test-case.md 一一对应（test_tcXXX_*）。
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

BASE_URL = "http://127.0.0.1:5001"
RNG = random.SystemRandom()
_UID = 0


def unique_token():
    global _UID
    _UID += 1
    return "%d-%03d" % (int(time.time() * 1000) % 10 ** 9, _UID)


def isbn13(valid=True):
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    code = "".join(str(d) for d in digits)
    if not valid:
        code = code[:-1] + str((int(code[-1]) + 1) % 10)
    return code


def with_hyphens(isbn):
    return "%s-%s-%s-%s-%s" % (isbn[:3], isbn[3], isbn[4:7], isbn[7:12], isbn[12])


def api(method, path, payload=None, timeout=15):
    url = BASE_URL + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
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


def search(**params):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    return api("GET", "/books" + (("?" + query) if query else ""))


def find_by_isbn(isbn):
    status, body = search(isbn=isbn)
    if status != 200:
        return None
    books = body.get("books", [])
    return books[0] if books else None


def put_body(book, **over):
    payload = {
        key: book.get(key)
        for key in ("title", "author", "publisher", "publishDate",
                    "status", "total", "available")
    }
    payload.update(over)
    return payload


class BooksApiBase(unittest.TestCase):
    def setUp(self):
        self.ids = []

    def tearDown(self):
        for book_id in self.ids:
            api("DELETE", "/books/" + book_id)

    def book_payload(self, **over):
        token = unique_token()
        payload = {
            "title": "QA-%s-测试书" % token,
            "isbn": isbn13(),
            "author": "测试作者",
            "publisher": "测试出版社",
            "publishDate": "2025-06-25",
            "status": "normal",
            "total": 4,
            "available": 4,
        }
        payload.update(over)
        return payload

    def create_ok(self, **over):
        payload = self.book_payload(**over)
        status, body = api("POST", "/books", payload)
        self.assertEqual(status, 201, body)
        book = body.get("book") or body.get("data") or {}
        self.assertIn("id", book, body)
        self.ids.append(book["id"])
        return book, payload

    def try_create(self, **over):
        payload = self.book_payload(**over)
        return api("POST", "/books", payload) + (payload,)


class HealthAndMenu(BooksApiBase):
    def test_tc104_ping_kept(self):
        status, body = api("GET", "/ping")
        self.assertEqual(status, 200, body)


class CreateCases(BooksApiBase):
    def test_tc031_isbn_normalized(self):
        digits = isbn13()
        book, _ = self.create_ok(isbn=with_hyphens(digits))
        self.assertEqual(book["isbn"], digits)

    def test_tc032_required_fields(self):
        for field in ("title", "isbn", "author", "publisher",
                      "status", "total", "available"):
            payload = self.book_payload()
            payload.pop(field)
            status, body = api("POST", "/books", payload)
            with self.subTest(field=field):
                self.assertEqual(status, 400, body)
                self.assertIn(field, body.get("errors", {}), body)

    def test_tc033_length_bounds(self):
        ok, _ = self.create_ok(title="a" * 50)
        self.assertEqual(len(ok["title"]), 50)
        status, body, _ = self.try_create(title="a" * 51)
        self.assertEqual(status, 400, body)
        ok, _ = self.create_ok(author="b" * 50, publisher="c" * 50)
        self.assertEqual(len(ok["author"]), 50)
        status, body, _ = self.try_create(author="b" * 51)
        self.assertEqual(status, 400, body)
        status, body, _ = self.try_create(publisher="c" * 51)
        self.assertEqual(status, 400, body)
        status, body, _ = self.try_create(title="   ")
        self.assertEqual(status, 400, body)
        ok, _ = self.create_ok(title="\U0001F4DA" * 50)
        self.assertEqual(len(ok["title"]), 50)
        status, body, _ = self.try_create(title="\U0001F4DA" * 51)
        self.assertEqual(status, 400, body)

    def test_tc034_isbn_invalid(self):
        for bad in ("9787111213827", "0306406153", "1234567890123", "abc", "978-7"):
            status, body, _ = self.try_create(isbn=bad)
            with self.subTest(isbn=bad):
                self.assertEqual(status, 400, body)
                self.assertIn("isbn", body.get("errors", {}), body)

    def test_tc035_isbn_duplicate_variants(self):
        digits = isbn13()
        self.create_ok(isbn=with_hyphens(digits))
        status, body, _ = self.try_create(isbn=digits)
        self.assertEqual(status, 409, body)
        self.assertIn("已存在", body.get("message", ""))

    def test_tc036_isbn10_and_isbn13_distinct(self):
        self.create_ok(isbn="0306406152")
        self.create_ok(isbn="9780306406157")

    def test_tc037_publish_date(self):
        book, _ = self.create_ok(publishDate="")
        self.assertIsNone(book["publishDate"])
        payload = self.book_payload()
        payload.pop("publishDate")
        status, body = api("POST", "/books", payload)
        self.assertEqual(status, 201, body)
        self.ids.append(body["book"]["id"])
        self.assertIsNone(body["book"]["publishDate"])
        for bad in ("2025/06/25", "2025-02-30", "2025-13-01", "abc"):
            status, body, _ = self.try_create(publishDate=bad)
            with self.subTest(date=bad):
                self.assertEqual(status, 400, body)
                self.assertIn("publishDate", body.get("errors", {}), body)

    def test_tc038_total_available(self):
        for over in ({"total": 0}, {"total": -1}, {"total": 1.5}, {"total": "3"},
                     {"total": True}, {"total": 1000000}, {"total": 2, "available": 3},
                     {"available": -1}):
            status, body, _ = self.try_create(**over)
            with self.subTest(over=over):
                self.assertEqual(status, 400, body)
        self.create_ok(total=1, available=0)

    def test_tc041_multi_field_errors(self):
        payload = self.book_payload(title="x" * 51, isbn="abc", total=1, available=2)
        status, body = api("POST", "/books", payload)
        self.assertEqual(status, 400, body)
        errors = body.get("errors", {})
        for field in ("title", "isbn", "available"):
            self.assertIn(field, errors, body)


class SearchCases(BooksApiBase):
    def test_tc010_title_fuzzy(self):
        token = unique_token()
        book, _ = self.create_ok(title="QA-%s-Alpha" % token)
        for query in ("  qa-%s-alpha  " % token, "%s-Alp" % token):
            status, body = search(title=query)
            self.assertEqual(status, 200, body)
            ids = [b["id"] for b in body["books"]]
            with self.subTest(query=query):
                self.assertIn(book["id"], ids)

    def test_tc011_isbn_exact_and_normalized(self):
        digits = isbn13()
        book, _ = self.create_ok(isbn=digits)
        for query in (digits, with_hyphens(digits)):
            status, body = search(isbn=query)
            self.assertEqual(status, 200, body)
            with self.subTest(query=query):
                self.assertEqual([b["id"] for b in body["books"]], [book["id"]])

    def test_tc012_status_filter(self):
        token = unique_token()
        normal, _ = self.create_ok(title="QA-%s-normal" % token)
        disabled, _ = self.create_ok(title="QA-%s-disabled" % token, status="disabled")
        status, body = search(title=token, status="disabled")
        self.assertEqual([b["id"] for b in body["books"]], [disabled["id"]])
        status, body = search(title=token, status="normal")
        self.assertEqual([b["id"] for b in body["books"]], [normal["id"]])

    def test_tc013_date_range_boundaries(self):
        token = unique_token()
        first, _ = self.create_ok(title="QA-%s-D1" % token, publishDate="2025-06-01")
        second, _ = self.create_ok(title="QA-%s-D2" % token, publishDate="2025-06-30")
        status, body = search(title=token, publishDateFrom="2025-06-01",
                              publishDateTo="2025-06-30")
        self.assertEqual({b["id"] for b in body["books"]},
                         {first["id"], second["id"]})
        status, body = search(title=token, publishDateFrom="2025-06-02")
        self.assertEqual([b["id"] for b in body["books"]], [second["id"]])
        status, body = search(title=token, publishDateTo="2025-05-31")
        self.assertEqual(body["books"], [])

    def test_tc014_no_publish_date_excluded(self):
        token = unique_token()
        book, _ = self.create_ok(title="QA-%s-nodate" % token, publishDate="")
        status, body = search(title=token, publishDateFrom="2025-01-01")
        self.assertNotIn(book["id"], [b["id"] for b in body["books"]])

    def test_tc015_combined_and(self):
        token = unique_token()
        hit, _ = self.create_ok(title="QA-%s-hit" % token, publishDate="2025-06-01")
        self.create_ok(title="QA-%s-old" % token, publishDate="2024-01-01")
        self.create_ok(title="QA-%s-dis" % token, publishDate="2025-06-01",
                       status="disabled")
        status, body = search(title=token, status="normal",
                              publishDateFrom="2025-01-01", publishDateTo="2025-12-31")
        self.assertEqual([b["id"] for b in body["books"]], [hit["id"]])

    def test_tc017_isbn_not_prefix(self):
        digits = isbn13()
        book, _ = self.create_ok(isbn=digits)
        status, body = search(isbn=digits[:-1])
        self.assertEqual(status, 200, body)
        self.assertNotIn(book["id"], [b["id"] for b in body["books"]])

    def test_tc018_invalid_date_params(self):
        status, body = search(publishDateFrom="2025-13-40")
        self.assertEqual(status, 400, body)
        status, body = search(publishDateTo="abc")
        self.assertEqual(status, 400, body)

    def test_tc019_no_result(self):
        status, body = search(title="no-such-" + unique_token())
        self.assertEqual(status, 200, body)
        self.assertEqual(body["books"], [])
        self.assertEqual(body["total"], 0)

    def test_tc020_default_sort_desc(self):
        token = unique_token()
        first, _ = self.create_ok(title="QA-%s-first" % token)
        time.sleep(1.1)
        second, _ = self.create_ok(title="QA-%s-second" % token)
        status, body = search(title=token)
        ids = [b["id"] for b in body["books"]]
        self.assertEqual(ids, [second["id"], first["id"]])


class UpdateCases(BooksApiBase):
    def test_tc050_update_keeps_id(self):
        book, payload = self.create_ok()
        status, body = api("PUT", "/books/" + book["id"],
                           put_body(book, title="QA-%s-改名" % unique_token(),
                                    publisher="新出版社"))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["book"]["id"], book["id"])
        found = find_by_isbn(book["isbn"])
        self.assertEqual(found["id"], book["id"])

    def test_tc052_isbn_change_rejected(self):
        book, _ = self.create_ok()
        status, body = api("PUT", "/books/" + book["id"],
                           put_body(book, isbn=isbn13()))
        self.assertEqual(status, 400, body)
        self.assertIn("ISBN 不可修改", body.get("message", ""))

    def test_tc053_same_isbn_allowed(self):
        digits = isbn13()
        book, _ = self.create_ok(isbn=digits)
        status, body = api("PUT", "/books/" + book["id"],
                           put_body(book, isbn=with_hyphens(digits)))
        self.assertEqual(status, 200, body)

    def test_tc054_total_less_than_lent(self):
        book, _ = self.create_ok(total=4, available=4)
        status, body = api("POST", "/books/%s/borrow" % book["id"], {"quantity": 2})
        self.assertEqual(status, 200, body)
        status, body = api("PUT", "/books/" + book["id"],
                           put_body(book, total=1, available=1))
        self.assertEqual(status, 400, body)
        self.assertIn("已借出", body.get("message", ""))

    def test_tc055_available_gt_total(self):
        book, _ = self.create_ok()
        status, body = api("PUT", "/books/" + book["id"],
                           put_body(book, total=2, available=3))
        self.assertEqual(status, 400, body)

    def test_tc056_update_404(self):
        payload = self.book_payload()
        status, body = api("PUT", "/books/not-exist-%s" % unique_token(), payload)
        self.assertEqual(status, 404, body)


class DeleteCases(BooksApiBase):
    def test_tc061_delete_and_404(self):
        book, _ = self.create_ok()
        status, body = api("DELETE", "/books/" + book["id"])
        self.assertEqual(status, 200, body)
        self.assertIn("删除成功", body.get("message", ""))
        self.ids.remove(book["id"])
        status, _ = api("DELETE", "/books/" + book["id"])
        self.assertEqual(status, 404)
        self.assertIsNone(find_by_isbn(book["isbn"]))

    def test_tc063_delete_with_lent_allowed(self):
        book, _ = self.create_ok(total=4, available=4)
        status, _ = api("POST", "/books/%s/borrow" % book["id"], {"quantity": 3})
        self.assertEqual(status, 200)
        status, body = api("DELETE", "/books/" + book["id"])
        self.assertEqual(status, 200, body)
        self.ids.remove(book["id"])

    def test_tc065_batch_delete(self):
        first, _ = self.create_ok()
        second, _ = self.create_ok()
        status, body = api("POST", "/books/batch-delete",
                           {"ids": [first["id"], second["id"]]})
        self.assertEqual(status, 200, body)
        self.assertEqual(set(body["deleted"]), {first["id"], second["id"]})
        self.ids.clear()
        self.assertIsNone(find_by_isbn(first["isbn"]))

    def test_tc067_batch_delete_mixed(self):
        keep, _ = self.create_ok()
        gone, _ = self.create_ok()
        missing = "missing-" + unique_token()
        status, body = api("POST", "/books/batch-delete",
                           {"ids": [gone["id"], missing]})
        self.assertEqual(status, 200, body)
        self.assertIn(gone["id"], body["deleted"])
        self.assertIn(missing, [f.get("id") for f in body["failed"]])
        self.ids.remove(gone["id"])
        self.assertIsNotNone(find_by_isbn(keep["isbn"]))
        self.assertIsNone(find_by_isbn(gone["isbn"]))

    def test_tc068_batch_validation_and_dedup(self):
        for bad in ({}, {"ids": []}, {"ids": "abc"}, {"ids": [1, 2]},
                    {"ids": ["id-%d" % i for i in range(101)]}):
            status, body = api("POST", "/books/batch-delete", bad)
            with self.subTest(payload=bad):
                self.assertEqual(status, 400, body)
        book, _ = self.create_ok()
        status, body = api("POST", "/books/batch-delete",
                           {"ids": [book["id"], book["id"]]})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["deleted"], [book["id"]])
        self.ids.remove(book["id"])


class BorrowReturnCases(BooksApiBase):
    def test_tc070_borrow(self):
        book, _ = self.create_ok(total=5, available=5)
        status, body = api("POST", "/books/%s/borrow" % book["id"],
                           {"quantity": 2})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["book"]["available"], 3)
        self.assertEqual(body["book"]["total"], 5)
        self.assertEqual(find_by_isbn(book["isbn"])["available"], 3)

    def test_tc071_zero_available_borrow(self):
        book, _ = self.create_ok(total=2, available=0)
        status, body = api("POST", "/books/%s/borrow" % book["id"],
                           {"quantity": 1})
        self.assertEqual(status, 409, body)

    def test_tc072_borrow_invalid_quantity(self):
        book, _ = self.create_ok()
        for quantity in (0, -1, 1.5, "2", True):
            status, body = api("POST", "/books/%s/borrow" % book["id"],
                               {"quantity": quantity})
            with self.subTest(quantity=quantity):
                self.assertEqual(status, 400, body)
        status, body = api("POST", "/books/%s/borrow" % book["id"], {})
        self.assertEqual(status, 400, body)

    def test_tc073_borrow_insufficient(self):
        book, _ = self.create_ok(total=2, available=1)
        status, body = api("POST", "/books/%s/borrow" % book["id"],
                           {"quantity": 2})
        self.assertEqual(status, 409, body)
        self.assertIn("在库数不足", body.get("message", ""))

    def test_tc074_disabled_borrow(self):
        book, _ = self.create_ok(status="disabled", total=3, available=1)
        status, body = api("POST", "/books/%s/borrow" % book["id"],
                           {"quantity": 1})
        self.assertEqual(status, 409, body)
        self.assertIn("禁用", body.get("message", ""))

    def test_tc075_return(self):
        book, _ = self.create_ok(total=4, available=4)
        api("POST", "/books/%s/borrow" % book["id"], {"quantity": 3})
        status, body = api("POST", "/books/%s/return" % book["id"],
                           {"quantity": 2})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["book"]["available"], 3)
        self.assertEqual(body["book"]["total"], 4)

    def test_tc076_return_when_full(self):
        book, _ = self.create_ok(total=2, available=2)
        status, body = api("POST", "/books/%s/return" % book["id"],
                           {"quantity": 1})
        self.assertEqual(status, 409, body)
        self.assertIn("已借出", body.get("message", ""))

    def test_tc077_return_invalid_and_over(self):
        book, _ = self.create_ok(total=4, available=3)
        for quantity in (0, -1, 1.5, "2"):
            status, body = api("POST", "/books/%s/return" % book["id"],
                               {"quantity": quantity})
            with self.subTest(quantity=quantity):
                self.assertEqual(status, 400, body)
        status, body = api("POST", "/books/%s/return" % book["id"],
                           {"quantity": 2})
        self.assertEqual(status, 409, body)

    def test_tc078_disabled_return_allowed(self):
        book, _ = self.create_ok(status="disabled", total=3, available=1)
        status, body = api("POST", "/books/%s/return" % book["id"],
                           {"quantity": 2})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["book"]["available"], 3)

    def test_tc080_borrow_return_404(self):
        missing = "missing-" + unique_token()
        status, body = api("POST", "/books/%s/borrow" % missing, {"quantity": 1})
        self.assertEqual(status, 404, body)
        status, body = api("POST", "/books/%s/return" % missing, {"quantity": 1})
        self.assertEqual(status, 404, body)


class SecurityAndRegression(BooksApiBase):
    def test_tc100_error_shape(self):
        payload = self.book_payload(title="")
        status, body = api("POST", "/books", payload)
        self.assertEqual(status, 400, body)
        self.assertEqual(body.get("status"), "error")
        self.assertIsInstance(body.get("message"), str)
        raw = json.dumps(body, ensure_ascii=False)
        for leaked in ("Traceback", "/Users/", "site-packages", "sqlite3."):
            self.assertNotIn(leaked, raw)
        status, body = api("PUT", "/books/missing-" + unique_token(),
                           self.book_payload())
        self.assertEqual(status, 404, body)
        status, body = api("PATCH", "/books")
        self.assertEqual(status, 405, body)

    def test_tc101_injection_and_like_escape(self):
        injected, _ = self.create_ok(title="Robert'); DROP TABLE books;--")
        literal, _ = self.create_ok(title="100%%_wild-%s" % unique_token())
        status, body = search(title="100%_wild")
        self.assertEqual(status, 200, body)
        self.assertIn(literal["id"], [b["id"] for b in body["books"]])
        status, body = search(title="100X_wild")
        self.assertEqual(status, 200, body)
        self.assertNotIn(literal["id"], [b["id"] for b in body["books"]])
        status, body = search(isbn=injected["isbn"])
        self.assertEqual(status, 200, body)
        self.assertEqual(body["books"][0]["id"], injected["id"])

    def test_tc107_legacy_put_rejected(self):
        book, _ = self.create_ok()
        status, body = api("PUT", "/books/" + book["id"],
                           {"title": "旧载荷", "author": "旧作者", "read": True})
        self.assertEqual(status, 400, body)


def main():
    global BASE_URL
    parser = argparse.ArgumentParser(description="书籍管理 API 黑盒回归用例")
    parser.add_argument("--base-url", default="http://127.0.0.1:5001")
    args, _ = parser.parse_known_args()
    BASE_URL = args.base_url.rstrip("/")
    unittest.main(argv=[sys.argv[0]], verbosity=2)


if __name__ == "__main__":
    main()
