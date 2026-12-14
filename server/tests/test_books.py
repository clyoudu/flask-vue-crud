"""书籍复本管理后端单元测试（标准库 unittest + Flask test client）。

覆盖：书籍派生计数、复本 CRUD 与编号序列（严格不复用）、借出/还回批次、
禁用/启用、复本/全局流水、删除约束与快照、存量迁移、种子、并发唯一、持久化。
每个用例使用独立临时 SQLite，互不污染。
"""

import os
import random
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import uuid
from datetime import date, timedelta

_IMPORT_TMP = tempfile.mkdtemp(prefix='books-unit-import-')
os.environ['BOOKS_DB_PATH'] = os.path.join(_IMPORT_TMP, 'import.db')
os.environ['SEED_DEMO_DATA'] = '0'

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

RNG = random.SystemRandom()
ISBN10_VALID = '0306406152'
ISBN13_VALID = '9780306406157'
ISBN13_VALID_2 = '9787111213826'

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


def make_isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return ''.join(str(d) for d in digits)


def location_for(copy_no, grid=5):
    return 'F1-Z18-S2-L5-%d-%d' % (grid, copy_no)


def today_start():
    return (date.today() - timedelta(days=91)).isoformat()


def today_end():
    return date.today().isoformat()


def tearDownModule():
    shutil.rmtree(_IMPORT_TMP, ignore_errors=True)


class ApiTestBase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix='books-unit-')
        self.db_path = os.path.join(self.tmpdir, 'books.db')
        self.app = create_app({'BOOKS_DB_PATH': self.db_path,
                               'SEED_DEMO_DATA': False})
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def payload(self, **overrides):
        data = {
            'title': '测试书目-%d' % RNG.randint(100000, 999999),
            'isbn': make_isbn13(),
            'author': '测试作者',
            'publisher': '测试出版社',
            'publishDate': '2025-06-25',
            'status': 'normal',
        }
        data.update(overrides)
        return data

    def create(self, **overrides):
        response = self.client.post('/books', json=self.payload(**overrides))
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()['book']

    def put_body(self, book, **overrides):
        data = {key: book[key] for key in (
            'title', 'author', 'publisher', 'publishDate', 'status')}
        data.update(overrides)
        return data

    def find_by_isbn(self, isbn):
        response = self.client.get('/books', query_string={'isbn': isbn})
        self.assertEqual(response.status_code, 200, response.get_json())
        books = response.get_json()['books']
        return books[0] if books else None

    def next_copy_no(self, book_id):
        response = self.client.get('/books/%s/copies' % book_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()['nextCopyNo']

    def add_copy(self, book_id, location=None, remark=None, operator=None,
                 expected=201):
        if location is None:
            location = location_for(self.next_copy_no(book_id))
        payload = {'location': location}
        if remark is not None:
            payload['remark'] = remark
        if operator is not None:
            payload['operator'] = operator
        response = self.client.post('/books/%s/copies' % book_id, json=payload)
        self.assertEqual(response.status_code, expected, response.get_json())
        if expected == 201:
            return response.get_json()['copy']
        return response

    def borrow(self, book_id, copy_ids, operator='张三', remark=None):
        payload = {'copyIds': copy_ids, 'operator': operator}
        if remark is not None:
            payload['remark'] = remark
        return self.client.post('/books/%s/borrow' % book_id, json=payload)

    def do_return(self, book_id, copy_ids, operator='李四', remark=None):
        payload = {'copyIds': copy_ids, 'operator': operator}
        if remark is not None:
            payload['remark'] = remark
        return self.client.post('/books/%s/return' % book_id, json=payload)

    def copy_flows(self, book_id, copy_id, page=None):
        params = {} if page is None else {'page': page}
        return self.client.get(
            '/books/%s/copies/%s/flows' % (book_id, copy_id),
            query_string=params)

    def global_flows(self, **params):
        params.setdefault('from', today_start())
        params.setdefault('to', today_end())
        return self.client.get('/flows', query_string=params)


class PingAndErrorShapeTest(ApiTestBase):
    def test_ping_kept(self):
        response = self.client.get('/ping')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), 'pong!')

    def test_method_not_allowed_json(self):
        response = self.client.patch('/books')
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.get_json()['status'], 'error')

    def test_unknown_route_json_404(self):
        response = self.client.get('/no-such-%s' % uuid.uuid4().hex)
        self.assertEqual(response.status_code, 404)
        self.assertIn('message', response.get_json())

    def test_error_shape_no_leak(self):
        response = self.client.post('/books', json=self.payload(title=''))
        self.assertEqual(response.status_code, 400)
        body = response.get_json()
        self.assertEqual(body['status'], 'error')
        self.assertIsInstance(body['message'], str)
        self.assertNotIn('Traceback', str(body))

    def test_non_json_body_rejected(self):
        response = self.client.post(
            '/books', data='abc', content_type='text/plain')
        self.assertEqual(response.status_code, 400)
        self.assertIn('JSON', response.get_json()['message'])


class IsbnTest(ApiTestBase):
    def test_isbn10_and_isbn13_accepted(self):
        book10 = self.create(isbn=ISBN10_VALID)
        book13 = self.create(isbn=ISBN13_VALID)
        self.assertEqual(book10['isbn'], ISBN10_VALID)
        self.assertEqual(book13['isbn'], ISBN13_VALID)

    def test_invalid_checksum_rejected(self):
        for bad in ('9787111213827', '0306406153', '1234567890123', 'abc', '978-7'):
            response = self.client.post('/books', json=self.payload(isbn=bad))
            self.assertEqual(response.status_code, 400, bad)
            self.assertIn('isbn', response.get_json()['errors'], bad)

    def test_normalizes_hyphens_spaces_and_lowercase_x(self):
        book = self.create(isbn='978-0-306-40615-7')
        self.assertEqual(book['isbn'], ISBN13_VALID)
        book10 = self.create(isbn='0 97522980 x')
        self.assertEqual(book10['isbn'], '097522980X')

    def test_duplicate_isbn_conflict(self):
        self.create(isbn='978-7-111-21382-6')
        response = self.client.post('/books', json=self.payload(isbn='9787111213826'))
        self.assertEqual(response.status_code, 409)
        self.assertIn('已存在', response.get_json()['message'])


class SearchTest(ApiTestBase):
    def test_title_fuzzy_case_insensitive_and_trimmed(self):
        book = self.create(title='QA Alpha Beta')
        response = self.client.get('/books', query_string={'title': '  qa alpha  '})
        ids = [item['id'] for item in response.get_json()['books']]
        self.assertIn(book['id'], ids)

    def test_isbn_exact_matches_normalized(self):
        book = self.create(isbn=ISBN13_VALID)
        response = self.client.get('/books', query_string={'isbn': '978-0-306-40615-7'})
        self.assertEqual([item['id'] for item in response.get_json()['books']], [book['id']])
        response = self.client.get('/books', query_string={'isbn': ISBN13_VALID[:-1]})
        self.assertNotIn(book['id'], [item['id'] for item in response.get_json()['books']])

    def test_status_filter(self):
        normal = self.create(status='normal', title='状态-正常')
        disabled = self.create(status='disabled', title='状态-禁用')
        response = self.client.get('/books', query_string={'status': 'disabled'})
        ids = [item['id'] for item in response.get_json()['books']]
        self.assertEqual(ids, [disabled['id']])
        response = self.client.get('/books', query_string={'status': 'normal'})
        ids = [item['id'] for item in response.get_json()['books']]
        self.assertEqual(ids, [normal['id']])

    def test_date_range_inclusive(self):
        first = self.create(publishDate='2025-06-01', title='日期-1')
        second = self.create(publishDate='2025-06-30', title='日期-2')
        response = self.client.get('/books', query_string={
            'publishDateFrom': '2025-06-01', 'publishDateTo': '2025-06-30'})
        ids = {item['id'] for item in response.get_json()['books']}
        self.assertEqual(ids, {first['id'], second['id']})

    def test_no_publish_date_excluded_from_range(self):
        book = self.create(publishDate='', title='无日期')
        response = self.client.get('/books', query_string={'publishDateFrom': '2000-01-01'})
        self.assertNotIn(book['id'], [item['id'] for item in response.get_json()['books']])

    def test_invalid_date_param_rejected(self):
        for params in ({'publishDateFrom': '2025-13-40'}, {'publishDateTo': 'abc'}):
            response = self.client.get('/books', query_string=params)
            self.assertEqual(response.status_code, 400, params)

    def test_like_wildcards_escaped(self):
        literal = self.create(title='100%_wild')
        self.create(title='100Xwild')
        response = self.client.get('/books', query_string={'title': '100%_wild'})
        ids = [item['id'] for item in response.get_json()['books']]
        self.assertEqual(ids, [literal['id']])


class BookCrudTest(ApiTestBase):
    def test_create_success_zero_counts(self):
        book = self.create()
        self.assertEqual(set(book), {
            'id', 'title', 'isbn', 'author', 'publisher',
            'publishDate', 'status', 'total', 'available', 'borrowed'})
        self.assertEqual((book['total'], book['available'], book['borrowed']),
                         (0, 0, 0))

    def test_total_available_ignored(self):
        book = self.create(total=99, available=99)
        self.assertEqual((book['total'], book['available']), (0, 0))
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, total=5, available=5))
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['book']['total'], 0)

    def test_required_fields_missing(self):
        for field in ('title', 'isbn', 'author', 'publisher', 'status'):
            payload = self.payload()
            payload.pop(field)
            response = self.client.post('/books', json=payload)
            self.assertEqual(response.status_code, 400, field)
            self.assertIn(field, response.get_json()['errors'], field)

    def test_length_bounds(self):
        self.create(title='a' * 50, author='b' * 50, publisher='c' * 50)
        for overrides in ({'title': 'a' * 51}, {'author': 'b' * 51},
                          {'publisher': 'c' * 51}, {'title': '   '}):
            response = self.client.post('/books', json=self.payload(**overrides))
            self.assertEqual(response.status_code, 400, overrides)

    def test_unicode_code_point_length(self):
        self.create(title='\U0001F4DA' * 50)
        response = self.client.post('/books', json=self.payload(title='\U0001F4DA' * 51))
        self.assertEqual(response.status_code, 400)

    def test_publish_date_optional_and_invalid(self):
        book = self.create(publishDate='')
        self.assertIsNone(book['publishDate'])
        payload = self.payload()
        payload.pop('publishDate')
        response = self.client.post('/books', json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.get_json()['book']['publishDate'])
        for bad in ('2025/06/25', '2025-02-30', '2025-13-01', 'abc'):
            response = self.client.post('/books', json=self.payload(publishDate=bad))
            self.assertEqual(response.status_code, 400, bad)
            self.assertIn('publishDate', response.get_json()['errors'], bad)

    def test_get_book_detail(self):
        book = self.create()
        response = self.client.get('/books/' + book['id'])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['book']['id'], book['id'])
        response = self.client.get('/books/not-exist')
        self.assertEqual(response.status_code, 404)
        self.assertIn('图书不存在', response.get_json()['message'])

    def test_update_keeps_id_and_copies(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        before = self.client.get('/books/%s/copies' % book['id']).get_json()
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, title='改名'))
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['book']['id'], book['id'])
        after = self.client.get('/books/%s/copies' % book['id']).get_json()
        self.assertEqual(after['copies'], before['copies'])
        self.assertEqual(after['nextCopyNo'], before['nextCopyNo'])
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        self.assertEqual(len(flows), 1)

    def test_isbn_change_rejected(self):
        book = self.create()
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, isbn=make_isbn13()))
        self.assertEqual(response.status_code, 400)
        self.assertIn('ISBN 不可修改', response.get_json()['message'])

    def test_same_isbn_variant_allowed(self):
        book = self.create(isbn=ISBN13_VALID)
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, isbn='978-0-306-40615-7'))
        self.assertEqual(response.status_code, 200, response.get_json())

    def test_update_missing_book_404(self):
        response = self.client.put('/books/not-exist', json=self.payload())
        self.assertEqual(response.status_code, 404)

    def test_publish_date_omitted_keeps_value(self):
        book = self.create(publishDate='2020-01-02')
        body = self.put_body(book)
        body.pop('publishDate')
        response = self.client.put('/books/' + book['id'], json=body)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['book']['publishDate'], '2020-01-02')

    def test_legacy_payload_rejected(self):
        book = self.create()
        response = self.client.put('/books/' + book['id'],
                                   json={'title': '旧', 'author': '旧', 'read': True})
        self.assertEqual(response.status_code, 400)


class CopyCrudTest(ApiTestBase):
    def test_copies_contract(self):
        book = self.create()
        for _ in range(3):
            self.add_copy(book['id'])
        data = self.client.get('/books/%s/copies' % book['id']).get_json()
        self.assertEqual([c['copyNo'] for c in data['copies']], [1, 2, 3])
        self.assertEqual(data['book']['id'], book['id'])
        self.assertEqual(data['stats'], {
            'total': 3, 'available': 3, 'borrowed': 0, 'disabled': 0})
        self.assertEqual(data['nextCopyNo'], 4)

    def test_copies_book_404(self):
        response = self.client.get('/books/not-exist/copies')
        self.assertEqual(response.status_code, 404)
        self.assertIn('图书不存在', response.get_json()['message'])

    def test_first_copy_and_create_flow(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.assertEqual(copy['copyNo'], 1)
        self.assertEqual(copy['status'], 'normal')
        self.assertIsNone(copy['borrower'])
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        self.assertEqual(flows[0]['action'], 'copyCreate')
        self.assertEqual(flows[0]['copyNoSnapshot'], 1)

    def test_location_required(self):
        book = self.create()
        for payload in ({}, {'location': ''}, {'location': '   '}):
            response = self.client.post('/books/%s/copies' % book['id'], json=payload)
            self.assertEqual(response.status_code, 400, payload)
            self.assertIn('位置', response.get_json()['message'])
        self.assertEqual(self.next_copy_no(book['id']), 1)

    def test_invalid_location_format(self):
        book = self.create()
        bad = ['F1-Z18-S2-L5-5', 'X1-Z18-S2-L5-5-1', 'F1-Z18-S2-L5-0-1',
               'F1-Z18-S2-L5-5-1-1', '位置', ' ']
        for location in bad:
            response = self.add_copy(book['id'], location=location, expected=400)
            self.assertIn('位置', response.get_json()['message'])
        self.assertEqual(self.next_copy_no(book['id']), 1)

    def test_last_segment_mismatch_conflict(self):
        book = self.create()
        response = self.add_copy(book['id'], location=location_for(2), expected=409)
        self.assertIn('复本编号已更新', response.get_json()['message'])
        self.assertEqual(self.next_copy_no(book['id']), 1)
        self.add_copy(book['id'])
        data = self.client.get('/books/%s/copies' % book['id']).get_json()
        self.assertEqual(len(data['copies']), 1)

    def test_location_length_boundary(self):
        book = self.create()
        n = self.next_copy_no(book['id'])
        grid32 = '0' * 17 + '1'
        self.add_copy(book['id'], location='F1-Z1-S1-L1-%s-%d' % (grid32, n))
        n = self.next_copy_no(book['id'])
        grid33 = '0' * 18 + '1'
        response = self.add_copy(
            book['id'], location='F1-Z1-S1-L1-%s-%d' % (grid33, n), expected=400)
        self.assertIn('位置', response.get_json()['message'])

    def test_location_numeric_bounds_and_uppercase(self):
        book = self.create()
        n = self.next_copy_no(book['id'])
        for location in ('F0-Z18-S2-L5-5-%d' % n,
                         'F1-Z1000000-S2-L5-5-%d' % n,
                         'F1-Z18-S2-L5-0-%d' % n):
            response = self.add_copy(book['id'], location=location, expected=400)
            self.assertIn('位置', response.get_json()['message'])
        n = self.next_copy_no(book['id'])
        copy = self.add_copy(book['id'], location='F01-Z018-S02-L05-005-%d' % n)
        self.assertEqual(copy['copyNo'], n)
        n = self.next_copy_no(book['id'])
        copy = self.add_copy(book['id'], location='f1-z18-s2-l5-5-%d' % n)
        self.assertEqual(copy['location'], 'F1-Z18-S2-L5-5-%d' % n)

    def test_remark_and_operator_bounds(self):
        book = self.create()
        self.add_copy(book['id'], remark='a' * 200)
        response = self.add_copy(book['id'], remark='a' * 201, expected=400)
        self.assertIn('备注', response.get_json()['message'])
        self.add_copy(book['id'], operator='a')
        self.add_copy(book['id'], operator='a' * 50)
        response = self.add_copy(book['id'], operator='a' * 51, expected=400)
        self.assertIn('操作人', response.get_json()['message'])

    def test_failure_does_not_consume_number(self):
        book = self.create()
        self.add_copy(book['id'], location=location_for(2), expected=409)
        self.assertEqual(self.next_copy_no(book['id']), 1)
        copy = self.add_copy(book['id'])
        self.assertEqual(copy['copyNo'], 1)

    def test_update_copy_summary_and_snapshot(self):
        book = self.create()
        old_location = location_for(1)
        copy = self.add_copy(book['id'], location=old_location, remark='旧备注')
        response = self.client.put(
            '/books/%s/copies/%s' % (book['id'], copy['id']),
            json={'location': location_for(1, grid=6),
                  'remark': '新备注', 'operator': '馆藏'})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['copy']['location'],
                         location_for(1, grid=6))
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        update = [f for f in flows if f['action'] == 'copyUpdate'][0]
        self.assertIn('位置', update['remark'])
        self.assertIn('备注', update['remark'])
        create = [f for f in flows if f['action'] == 'copyCreate'][0]
        self.assertEqual(create['locationSnapshot'], old_location)

    def test_update_no_change_summary(self):
        book = self.create()
        copy = self.add_copy(book['id'], remark='同')
        response = self.client.put(
            '/books/%s/copies/%s' % (book['id'], copy['id']),
            json={'location': copy['location'], 'remark': '同'})
        self.assertEqual(response.status_code, 200, response.get_json())
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        update = [f for f in flows if f['action'] == 'copyUpdate'][0]
        self.assertIn('无字段变化', update['remark'])

    def test_update_location_mismatch_400(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        response = self.client.put(
            '/books/%s/copies/%s' % (book['id'], copy['id']),
            json={'location': location_for(2)})
        self.assertEqual(response.status_code, 400, response.get_json())
        self.assertIn('位置', response.get_json()['message'])

    def test_update_missing_copy_404_and_cross_book(self):
        book = self.create()
        response = self.client.put(
            '/books/%s/copies/%s' % (book['id'], 'no-copy'),
            json={'location': location_for(1)})
        self.assertEqual(response.status_code, 404)
        other = self.create()
        copy = self.add_copy(other['id'])
        response = self.client.put(
            '/books/%s/copies/%s' % (book['id'], copy['id']),
            json={'location': location_for(copy['copyNo'])})
        self.assertEqual(response.status_code, 404)

    def test_delete_copy_and_flow(self):
        book = self.create()
        self.add_copy(book['id'])
        copy2 = self.add_copy(book['id'])
        response = self.client.delete(
            '/books/%s/copies/%s' % (book['id'], copy2['id']))
        self.assertEqual(response.status_code, 200, response.get_json())
        data = self.client.get('/books/%s/copies' % book['id']).get_json()
        self.assertEqual(data['stats']['total'], 1)
        self.assertEqual(data['nextCopyNo'], 3)
        flows = self.global_flows(title=book['title'],
                                  action='copyDelete').get_json()['flows']
        self.assertEqual(len(flows), 1)
        self.assertEqual(flows[0]['copyNoSnapshot'], 2)

    def test_delete_borrowed_copy_conflict(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']])
        response = self.client.delete(
            '/books/%s/copies/%s' % (book['id'], copy['id']))
        self.assertEqual(response.status_code, 409)
        self.assertIn('借出中的复本不可删除', response.get_json()['message'])

    def test_delete_highest_no_not_reused(self):
        book = self.create()
        copies = [self.add_copy(book['id']) for _ in range(3)]
        self.client.delete('/books/%s/copies/%s' % (book['id'], copies[2]['id']))
        self.assertEqual(self.next_copy_no(book['id']), 4)
        self.assertEqual(self.add_copy(book['id'])['copyNo'], 4)

    def test_delete_all_no_reuse(self):
        book = self.create()
        copies = [self.add_copy(book['id']) for _ in range(3)]
        self.client.delete('/books/%s/copies/%s' % (book['id'], copies[2]['id']))
        fourth = self.add_copy(book['id'])
        self.assertEqual(fourth['copyNo'], 4)
        for copy in copies[:2] + [fourth]:
            self.assertEqual(self.client.delete(
                '/books/%s/copies/%s' % (book['id'], copy['id'])).status_code, 200)
        self.assertEqual(self.next_copy_no(book['id']), 5)
        self.assertEqual(self.add_copy(book['id'])['copyNo'], 5)

    def test_deleted_copy_flows_404_but_global_kept(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.client.delete('/books/%s/copies/%s' % (book['id'], copy['id']))
        self.assertEqual(self.copy_flows(book['id'], copy['id']).status_code, 404)
        flows = self.global_flows(title=book['title'],
                                  action='copyDelete').get_json()['flows']
        self.assertEqual(len(flows), 1)


class BorrowReturnTest(ApiTestBase):
    def test_selection_and_operator_required(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.assertEqual(self.borrow(book['id'], []).status_code, 400)
        response = self.client.post('/books/%s/borrow' % book['id'],
                                    json={'copyIds': [copy['id']]})
        self.assertEqual(response.status_code, 400)

    def test_borrower_boundary(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        self.assertEqual(self.borrow(book['id'], [c1['id']], operator='').status_code, 400)
        self.assertEqual(self.borrow(book['id'], [c1['id']],
                                     operator='a' * 51).status_code, 400)
        self.assertEqual(self.borrow(book['id'], [c1['id']], operator='张').status_code, 200)
        self.assertEqual(self.borrow(book['id'], [c2['id']],
                                     operator='a' * 50).status_code, 200)

    def test_batch_borrow_shared_batch(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        response = self.borrow(book['id'], [c1['id'], c2['id']],
                               operator='张三', remark='批量借阅')
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(body['succeeded']), 2)
        self.assertEqual(body['failed'], [])
        records = []
        for copy in (c1, c2):
            flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
            records.append([f for f in flows if f['action'] == 'borrow'][0])
        self.assertEqual(records[0]['batchId'], records[1]['batchId'])
        self.assertEqual(records[0]['operatedAt'], records[1]['operatedAt'])
        self.assertEqual(records[0]['operator'], '张三')
        self.assertEqual(records[0]['remark'], '批量借阅')

    def test_borrow_flow_snapshot(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']], remark='快照')
        flow = [f for f in self.copy_flows(book['id'], copy['id']).get_json()['flows']
                if f['action'] == 'borrow'][0]
        self.assertEqual(flow['isbnSnapshot'], book['isbn'])
        self.assertEqual(flow['titleSnapshot'], book['title'])
        self.assertEqual(flow['copyNoSnapshot'], copy['copyNo'])
        self.assertEqual(flow['locationSnapshot'], copy['location'])

    def test_partial_failure(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        self.borrow(book['id'], [c1['id']], operator='先借')
        response = self.borrow(book['id'], [c1['id'], c2['id']], operator='后借')
        body = response.get_json()
        self.assertEqual(len(body['succeeded']), 1)
        self.assertEqual(len(body['failed']), 1)
        self.assertIn('借出', body['failed'][0]['message'])

    def test_disabled_book_borrow_rejected(self):
        book = self.create(status='disabled')
        copy = self.add_copy(book['id'])
        body = self.borrow(book['id'], [copy['id']]).get_json()
        self.assertEqual(body['succeeded'], [])
        self.assertIn('书籍已禁用', body['failed'][0]['message'])

    def test_disabled_copy_borrow_and_return_rejected(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.client.post('/books/%s/copies/%s/disable' % (book['id'], copy['id']),
                         json={'operator': '王五', 'reason': '破损'})
        body = self.borrow(book['id'], [copy['id']]).get_json()
        self.assertIn('复本已禁用', body['failed'][0]['message'])
        body = self.do_return(book['id'], [copy['id']]).get_json()
        self.assertIn('禁用', body['failed'][0]['message'])

    def test_borrow_book_404_and_cross_book(self):
        self.assertEqual(self.client.post(
            '/books/no-book/borrow',
            json={'copyIds': ['x'], 'operator': '张三'}).status_code, 404)
        book_a = self.create()
        book_b = self.create()
        copy = self.add_copy(book_a['id'])
        body = self.borrow(book_b['id'], [copy['id']]).get_json()
        self.assertIn('复本不存在', body['failed'][0]['message'])

    def test_copy_ids_validation(self):
        book = self.create()
        for copy_ids in ([], 'abc', [123], [None]):
            body = {'copyIds': copy_ids, 'operator': '张三'}
            self.assertEqual(self.client.post(
                '/books/%s/borrow' % book['id'], json=body).status_code, 400)

    def test_duplicates_deduped(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        body = self.borrow(book['id'],
                           [copy['id'], copy['id'], copy['id']]).get_json()
        self.assertEqual(len(body['succeeded']), 1)
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        self.assertEqual(len([f for f in flows if f['action'] == 'borrow']), 1)

    def test_remark_boundary(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        self.assertEqual(self.borrow(book['id'], [c1['id']],
                                     remark='a' * 200).status_code, 200)
        self.assertEqual(self.borrow(book['id'], [c2['id']],
                                     remark='a' * 201).status_code, 400)

    def test_all_failed_still_200(self):
        book = self.create(status='disabled')
        self.add_copy(book['id'])
        self.add_copy(book['id'])
        copies = self.client.get('/books/%s/copies' % book['id']).get_json()['copies']
        response = self.borrow(book['id'], [c['id'] for c in copies])
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body['succeeded'], [])
        self.assertEqual(len(body['failed']), 2)

    def test_return_requires_operator_and_batch(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        self.borrow(book['id'], [c1['id'], c2['id']], operator='借出人')
        response = self.client.post('/books/%s/return' % book['id'],
                                    json={'copyIds': [c1['id']]})
        self.assertEqual(response.status_code, 400)
        response = self.do_return(book['id'], [c1['id'], c2['id']],
                                  operator='李四', remark='批量还回')
        body = response.get_json()
        self.assertEqual(len(body['succeeded']), 2)
        copies = self.client.get('/books/%s/copies' % book['id']).get_json()['copies']
        self.assertTrue(all(c['borrower'] is None for c in copies))
        ret = [f for f in self.copy_flows(book['id'], c1['id']).get_json()['flows']
               if f['action'] == 'return'][0]
        self.assertEqual(ret['operator'], '李四')

    def test_disabled_book_can_return(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']])
        self.client.put('/books/' + book['id'],
                        json=self.put_body(book, status='disabled'))
        body = self.do_return(book['id'], [copy['id']]).get_json()
        self.assertEqual(len(body['succeeded']), 1)

    def test_return_not_borrowed(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        body = self.do_return(book['id'], [copy['id']]).get_json()
        self.assertIn('不在借出状态', body['failed'][0]['message'])

    def test_partial_return(self):
        book = self.create()
        c1 = self.add_copy(book['id'])
        c2 = self.add_copy(book['id'])
        self.borrow(book['id'], [c1['id'], c2['id']])
        self.do_return(book['id'], [c1['id']])
        body = self.do_return(book['id'], [c1['id'], c2['id']]).get_json()
        self.assertEqual(len(body['succeeded']), 1)
        self.assertEqual(len(body['failed']), 1)

    def test_legacy_quantity_request_rejected(self):
        book = self.create()
        self.add_copy(book['id'])
        response = self.client.post('/books/%s/borrow' % book['id'],
                                    json={'quantity': 1, 'operator': '张三'})
        self.assertEqual(response.status_code, 400)


class StatusTest(ApiTestBase):
    def test_disable_success_and_flow(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        response = self.client.post(
            '/books/%s/copies/%s/disable' % (book['id'], copy['id']),
            json={'operator': '王五', 'reason': '封面破损'})
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body['copy']['status'], 'disabled')
        self.assertEqual(body['copy']['remark'], '封面破损')
        flow = [f for f in self.copy_flows(book['id'], copy['id']).get_json()['flows']
                if f['action'] == 'disable'][0]
        self.assertEqual((flow['operator'], flow['remark']), ('王五', '封面破损'))

    def test_disable_validation(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        path = '/books/%s/copies/%s/disable' % (book['id'], copy['id'])
        cases = [
            {'reason': 'x'}, {'operator': '王五'},
            {'operator': '', 'reason': 'x'}, {'operator': 'a' * 51, 'reason': 'x'},
            {'operator': '王五', 'reason': ''},
            {'operator': '王五', 'reason': 'a' * 51},
        ]
        for payload in cases:
            self.assertEqual(self.client.post(path, json=payload).status_code,
                             400, payload)
        self.assertEqual(self.client.post(
            path, json={'operator': 'a' * 50, 'reason': 'b' * 50}).status_code, 200)

    def test_disable_borrowed_conflict(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']])
        response = self.client.post(
            '/books/%s/copies/%s/disable' % (book['id'], copy['id']),
            json={'operator': '王五', 'reason': '破损'})
        self.assertEqual(response.status_code, 409)
        self.assertIn('借出中的复本不可禁用', response.get_json()['message'])

    def test_disable_twice_conflict_and_overwrites_remark(self):
        book = self.create()
        copy = self.add_copy(book['id'], remark='轻微磨损')
        path = '/books/%s/copies/%s/disable' % (book['id'], copy['id'])
        body = self.client.post(
            path, json={'operator': '王五', 'reason': '丢失'}).get_json()
        self.assertEqual(body['copy']['remark'], '丢失')
        self.assertEqual(self.client.post(
            path, json={'operator': '王五', 'reason': '再次'}).status_code, 409)

    def test_enable_success_keeps_reason(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.client.post('/books/%s/copies/%s/disable' % (book['id'], copy['id']),
                         json={'operator': '王五', 'reason': '书页缺失'})
        response = self.client.post(
            '/books/%s/copies/%s/enable' % (book['id'], copy['id']),
            json={'operator': '赵六'})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['copy']['status'], 'normal')
        copies = self.client.get('/books/%s/copies' % book['id']).get_json()['copies']
        self.assertEqual(copies[0]['remark'], '书页缺失')
        flow = [f for f in self.copy_flows(book['id'], copy['id']).get_json()['flows']
                if f['action'] == 'enable'][0]
        self.assertEqual(flow['operator'], '赵六')
        self.assertIn(flow['remark'], (None, ''))

    def test_enable_non_disabled_conflict(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        response = self.client.post(
            '/books/%s/copies/%s/enable' % (book['id'], copy['id']),
            json={'operator': '赵六'})
        self.assertEqual(response.status_code, 409)

    def test_enable_operator_required(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.client.post('/books/%s/copies/%s/disable' % (book['id'], copy['id']),
                         json={'operator': '王五', 'reason': '破损'})
        path = '/books/%s/copies/%s/enable' % (book['id'], copy['id'])
        for payload in ({}, {'operator': ''}, {'operator': 'a' * 51}):
            self.assertEqual(self.client.post(path, json=payload).status_code,
                             400, payload)

    def test_disable_copy_of_disabled_book_allowed(self):
        book = self.create(status='disabled')
        copy = self.add_copy(book['id'])
        response = self.client.post(
            '/books/%s/copies/%s/disable' % (book['id'], copy['id']),
            json={'operator': '王五', 'reason': '破损'})
        self.assertEqual(response.status_code, 200)


class FlowQueryTest(ApiTestBase):
    def test_copy_flows_pagination(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        for grid in range(2, 22):
            self.client.put('/books/%s/copies/%s' % (book['id'], copy['id']),
                            json={'location': location_for(1, grid=grid)})
        page1 = self.copy_flows(book['id'], copy['id'], page=1).get_json()
        page2 = self.copy_flows(book['id'], copy['id'], page=2).get_json()
        self.assertEqual(len(page1['flows']), 20)
        self.assertEqual(len(page2['flows']), 1)
        self.assertEqual(page1['total'], 21)
        self.assertEqual(page1['totalPages'], 2)

    def test_copy_flows_invalid_page(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        for page in (0, -1, 'abc'):
            self.assertEqual(
                self.copy_flows(book['id'], copy['id'], page=page).status_code,
                400, page)

    def test_global_flows_filters(self):
        book = self.create(title='全局-流-书')
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']], operator='张三全局',
                    remark='特别备注XYZ')
        body = self.global_flows(isbn=book['isbn'][:8]).get_json()
        self.assertTrue(body['flows'])
        body = self.global_flows(title=book['title'].lower()).get_json()
        self.assertTrue(body['flows'])
        body = self.global_flows(location='Z18', title=book['title']).get_json()
        self.assertTrue(body['flows'])
        body = self.global_flows(operator='全局', title=book['title']).get_json()
        self.assertTrue(body['flows'])
        body = self.global_flows(remark='特别备注', title=book['title']).get_json()
        self.assertTrue(body['flows'])
        body = self.global_flows(isbn=book['isbn'], title=book['title'],
                                 action='borrow', operator='张三全局',
                                 location='Z18', remark='特别备注').get_json()
        self.assertEqual(len(body['flows']), 1)

    def test_global_flows_action_exact(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.client.put('/books/%s/copies/%s' % (book['id'], copy['id']),
                        json={'location': location_for(1, grid=6)})
        self.borrow(book['id'], [copy['id']])
        self.do_return(book['id'], [copy['id']])
        for action in ('copyCreate', 'copyUpdate', 'borrow', 'return'):
            body = self.global_flows(title=book['title'], action=action).get_json()
            self.assertTrue(body['flows'], action)
            self.assertTrue(all(f['action'] == action for f in body['flows']))
        for action in ('borr', 'BORROW'):
            self.assertEqual(self.global_flows(action=action).status_code, 400)

    def test_global_flows_range_limits(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']])
        today = date.today()
        ok = self.client.get('/flows', query_string={
            'from': (today - timedelta(days=91)).isoformat(),
            'to': today.isoformat()})
        self.assertEqual(ok.status_code, 200)
        too_wide = self.client.get('/flows', query_string={
            'from': (today - timedelta(days=92)).isoformat(),
            'to': today.isoformat()})
        self.assertEqual(too_wide.status_code, 400)
        self.assertIn('92', too_wide.get_json()['message'])
        inverted = self.client.get('/flows', query_string={
            'from': today.isoformat(),
            'to': (today - timedelta(days=1)).isoformat()})
        self.assertEqual(inverted.status_code, 400)
        self.assertIn('起始日期', inverted.get_json()['message'])
        missing = self.client.get('/flows')
        self.assertEqual(missing.status_code, 400)

    def test_global_flows_like_escaping(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']], remark='ABC100%_wild')
        body = self.global_flows(remark='100%', title=book['title']).get_json()
        self.assertEqual(len(body['flows']), 1)
        body = self.global_flows(remark='100_', title=book['title']).get_json()
        self.assertEqual(body['flows'], [])
        body = self.global_flows(remark='_wild', title=book['title']).get_json()
        self.assertEqual(len(body['flows']), 1)

    def test_global_flows_total_and_empty(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        for _ in range(3):
            self.borrow(book['id'], [copy['id']], remark='计数X')
            self.do_return(book['id'], [copy['id']], remark='计数X')
        body = self.global_flows(remark='计数X', title=book['title']).get_json()
        self.assertEqual(body['total'], 6)
        self.assertEqual(len(body['flows']), 6)
        body = self.global_flows(remark='none-such', title=book['title']).get_json()
        self.assertEqual(body['flows'], [])

    def test_global_flows_invalid_page(self):
        today = date.today()
        response = self.client.get('/flows', query_string={
            'from': (today - timedelta(days=1)).isoformat(),
            'to': today.isoformat(), 'page': 'abc'})
        self.assertEqual(response.status_code, 400)


class DeleteBookTest(ApiTestBase):
    def test_delete_and_404(self):
        book = self.create()
        response = self.client.delete('/books/' + book['id'])
        self.assertEqual(response.status_code, 200)
        self.assertIn('删除成功', response.get_json()['message'])
        self.assertIsNone(self.find_by_isbn(book['isbn']))
        self.assertEqual(self.client.delete('/books/' + book['id']).status_code, 404)

    def test_delete_with_borrowed_conflict(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']])
        response = self.client.delete('/books/' + book['id'])
        self.assertEqual(response.status_code, 409)
        self.assertIn('存在借出中的复本', response.get_json()['message'])
        self.assertEqual(self.client.get('/books/' + book['id']).status_code, 200)

    def test_delete_cascades_copies_keeps_flows(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']], remark='删除前')
        self.do_return(book['id'], [copy['id']])
        self.assertEqual(self.client.delete('/books/' + book['id']).status_code, 200)
        self.assertEqual(self.client.get('/books/' + book['id']).status_code, 404)
        self.assertEqual(self.client.get(
            '/books/%s/copies' % book['id']).status_code, 404)
        flows = self.global_flows(isbn=book['isbn'], title=book['title'],
                                  remark='删除前').get_json()['flows']
        self.assertEqual(len(flows), 1)
        self.assertEqual(flows[0]['copyNoSnapshot'], 1)

    def test_batch_delete_success_dedup(self):
        first = self.create()
        second = self.create()
        response = self.client.post('/books/batch-delete',
                                    json={'ids': [first['id'], second['id'],
                                                  first['id']]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.get_json()['deleted']),
                         {first['id'], second['id']})

    def test_batch_delete_partial(self):
        ok = self.create()
        blocked = self.create()
        copy = self.add_copy(blocked['id'])
        self.borrow(blocked['id'], [copy['id']])
        response = self.client.post('/books/batch-delete',
                                    json={'ids': [ok['id'], blocked['id'],
                                                  'missing-id']})
        body = response.get_json()
        self.assertEqual(body['deleted'], [ok['id']])
        messages = {item['id']: item['message'] for item in body['failed']}
        self.assertIn('存在借出中的复本', messages[blocked['id']])
        self.assertEqual(messages['missing-id'], '图书不存在')

    def test_batch_validation(self):
        for overrides in ({}, {'ids': []}, {'ids': 'abc'}, {'ids': [1, 2]},
                          {'ids': ['id-%d' % i for i in range(101)]}):
            response = self.client.post('/books/batch-delete', json=overrides)
            self.assertEqual(response.status_code, 400, overrides)


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix='books-migration-')
        self.db_path = os.path.join(self.tmpdir, 'legacy.db')

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _build_legacy(self):
        connection = sqlite3.connect(self.db_path)
        try:
            connection.executescript(LEGACY_SCHEMA)
            connection.execute(
                'INSERT INTO books (id,title,isbn,author,publisher,'
                'publish_date,status,total,available,created_at,updated_at) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                ('legacy-book', '旧书', ISBN13_VALID, '作者', '出版社',
                 '2020-01-01', 'normal', 3, 1,
                 '2026-12-13T10:00:00', '2026-12-13T10:00:00'))
            connection.commit()
        finally:
            connection.close()

    def test_migrates_copies_and_sequence(self):
        self._build_legacy()
        app = create_app({'BOOKS_DB_PATH': self.db_path,
                          'SEED_DEMO_DATA': False})
        client = app.test_client()
        books = client.get('/books').get_json()['books']
        self.assertEqual(len(books), 1)
        self.assertEqual((books[0]['total'], books[0]['available'],
                          books[0]['borrowed']), (3, 1, 2))
        data = client.get('/books/legacy-book/copies').get_json()
        self.assertEqual([c['copyNo'] for c in data['copies']], [1, 2, 3])
        self.assertEqual([c['borrower'] for c in data['copies']],
                         [None, '历史数据', '历史数据'])
        self.assertTrue(all(c['location'] is None for c in data['copies']))
        self.assertEqual(data['nextCopyNo'], 4)
        response = client.post('/books/legacy-book/copies',
                               json={'location': 'F1-Z18-S2-L5-5-4'})
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(response.get_json()['copy']['copyNo'], 4)

        columns = [row[1] for row in sqlite3.connect(self.db_path).execute(
            'PRAGMA table_info(books)')]
        self.assertNotIn('total', columns)
        self.assertNotIn('available', columns)
        self.assertIn('last_copy_no', columns)

        app2 = create_app({'BOOKS_DB_PATH': self.db_path,
                           'SEED_DEMO_DATA': False})
        client2 = app2.test_client()
        again = client2.get('/books/legacy-book/copies').get_json()
        self.assertEqual([c['copyNo'] for c in again['copies']], [1, 2, 3, 4])
        self.assertEqual(again['nextCopyNo'], 5)
        self.assertEqual(
            client2.get('/flows', query_string={
                'from': today_start(), 'to': today_end()}).get_json()['total'], 1)


class SeedTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix='books-seed-')
        self.db_path = os.path.join(self.tmpdir, 'seed.db')

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_seed_counts_and_idempotent(self):
        app = create_app({'BOOKS_DB_PATH': self.db_path,
                          'SEED_DEMO_DATA': True})
        client = app.test_client()
        books = client.get('/books').get_json()['books']
        self.assertEqual(len(books), 8)
        self.assertEqual(sum(b['total'] for b in books), 21)
        self.assertEqual(sum(b['available'] for b in books), 15)
        self.assertEqual(sum(b['borrowed'] for b in books), 6)
        for book in books:
            data = client.get('/books/%s/copies' % book['id']).get_json()
            self.assertEqual([c['copyNo'] for c in data['copies']],
                             list(range(1, book['total'] + 1)))
            self.assertEqual(data['nextCopyNo'], book['total'] + 1)
            self.assertTrue(all(c['location'] is None for c in data['copies']))
        self.assertEqual(client.get('/flows', query_string={
            'from': today_start(), 'to': today_end()}).get_json()['total'], 0)

        app2 = create_app({'BOOKS_DB_PATH': self.db_path,
                           'SEED_DEMO_DATA': True})
        again = app2.test_client().get('/books').get_json()['books']
        self.assertEqual(len(again), 8)
        self.assertEqual(sum(b['total'] for b in again), 21)


class PersistenceTest(ApiTestBase):
    def test_data_survives_app_recreate(self):
        book = self.create(title='重启后仍在')
        copy = self.add_copy(book['id'])
        self.borrow(book['id'], [copy['id']], operator='持久化借出人')
        second_app = create_app({'BOOKS_DB_PATH': self.db_path,
                                 'SEED_DEMO_DATA': False})
        client = second_app.test_client()
        books = client.get('/books').get_json()['books']
        self.assertEqual(len(books), 1)
        self.assertEqual(books[0]['id'], book['id'])
        self.assertEqual(books[0]['borrowed'], 1)
        data = client.get('/books/%s/copies' % book['id']).get_json()
        self.assertEqual(data['copies'][0]['borrower'], '持久化借出人')
        self.assertEqual(data['nextCopyNo'], 2)

    def test_seed_disabled_for_tests(self):
        response = self.client.get('/books')
        self.assertEqual(response.get_json()['total'], 0)


class ConcurrencyTest(ApiTestBase):
    def test_parallel_borrow_single_copy_only_one_success(self):
        book = self.create()
        copy = self.add_copy(book['id'])
        results = []
        lock = threading.Lock()
        barrier = threading.Barrier(20)

        def worker():
            client = self.app.test_client()
            barrier.wait()
            response = client.post('/books/%s/borrow' % book['id'],
                                   json={'copyIds': [copy['id']],
                                         'operator': '并发'})
            with lock:
                results.append((response.status_code, response.get_json()))

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertTrue(all(code == 200 for code, _ in results), results)
        successes = sum(len(body['succeeded']) for _, body in results)
        self.assertEqual(successes, 1, results)
        flows = self.copy_flows(book['id'], copy['id']).get_json()['flows']
        self.assertEqual(len([f for f in flows if f['action'] == 'borrow']), 1)

    def test_parallel_borrow_batch_each_copy_once(self):
        book = self.create()
        copies = [self.add_copy(book['id']) for _ in range(10)]
        ids = [c['id'] for c in copies]
        results = []
        lock = threading.Lock()
        barrier = threading.Barrier(10)

        def worker():
            client = self.app.test_client()
            barrier.wait()
            response = client.post('/books/%s/borrow' % book['id'],
                                   json={'copyIds': ids, 'operator': '批量'})
            with lock:
                results.append((response.status_code, response.get_json()))

        threads = [threading.Thread(target=worker) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        succeeded = []
        for code, body in results:
            self.assertEqual(code, 200, body)
            succeeded.extend(item['copyId'] for item in body['succeeded'])
        self.assertEqual(len(succeeded), 10)
        self.assertEqual(len(set(succeeded)), 10)


if __name__ == '__main__':
    unittest.main()
