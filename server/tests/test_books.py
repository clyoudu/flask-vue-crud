"""书籍管理后端单元测试（标准库 unittest + Flask test client）。

覆盖 design 11.1：ISBN、列表/搜索、新增、修改、删除/批删、借出/还回、
并发借出、重启持久化。每个用例使用独立临时 SQLite，互不污染。
"""

import os
import random
import shutil
import sys
import tempfile
import threading
import unittest

_IMPORT_TMP = tempfile.mkdtemp(prefix='books-unit-import-')
os.environ['BOOKS_DB_PATH'] = os.path.join(_IMPORT_TMP, 'import.db')
os.environ['SEED_DEMO_DATA'] = '0'

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

RNG = random.SystemRandom()
ISBN10_VALID = '0306406152'
ISBN13_VALID = '9780306406157'
ISBN13_VALID_2 = '9787111213826'


def make_isbn13():
    digits = [9, 7, 8] + [RNG.randint(0, 9) for _ in range(9)]
    total = sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))
    digits.append((10 - total % 10) % 10)
    return ''.join(str(d) for d in digits)


def tearDownModule():
    shutil.rmtree(_IMPORT_TMP, ignore_errors=True)


class BookApiTest(unittest.TestCase):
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
            'total': 4,
            'available': 4,
        }
        data.update(overrides)
        return data

    def create(self, **overrides):
        response = self.client.post('/books', json=self.payload(**overrides))
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()['book']

    def put_body(self, book, **overrides):
        data = {key: book[key] for key in (
            'title', 'author', 'publisher', 'publishDate', 'status', 'total', 'available')}
        data.update(overrides)
        return data

    def find_by_isbn(self, isbn):
        response = self.client.get('/books', query_string={'isbn': isbn})
        self.assertEqual(response.status_code, 200, response.get_json())
        books = response.get_json()['books']
        return books[0] if books else None


class PingAndErrorShapeTest(BookApiTest):
    def test_ping_kept(self):
        response = self.client.get('/ping')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), 'pong!')

    def test_method_not_allowed_json(self):
        response = self.client.patch('/books')
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.get_json()['status'], 'error')

    def test_error_shape_no_leak(self):
        response = self.client.post('/books', json=self.payload(title=''))
        self.assertEqual(response.status_code, 400)
        body = response.get_json()
        self.assertEqual(body['status'], 'error')
        self.assertIsInstance(body['message'], str)
        self.assertNotIn('Traceback', str(body))


class IsbnTest(BookApiTest):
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


class SearchTest(BookApiTest):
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

    def test_combined_conditions_and(self):
        hit = self.create(title='组合-命中', publishDate='2025-06-01', status='normal')
        self.create(title='组合-旧', publishDate='2024-01-01', status='normal')
        self.create(title='组合-禁用', publishDate='2025-06-01', status='disabled')
        response = self.client.get('/books', query_string={
            'title': '组合-', 'status': 'normal',
            'publishDateFrom': '2025-01-01', 'publishDateTo': '2025-12-31'})
        self.assertEqual([item['id'] for item in response.get_json()['books']], [hit['id']])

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

    def test_no_result(self):
        response = self.client.get('/books', query_string={'title': 'no-such-book'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['books'], [])
        self.assertEqual(response.get_json()['total'], 0)


class CreateTest(BookApiTest):
    def test_create_success(self):
        book = self.create()
        self.assertEqual(set(book), {
            'id', 'title', 'isbn', 'author', 'publisher',
            'publishDate', 'status', 'total', 'available'})
        response = self.client.get('/books')
        self.assertEqual(response.get_json()['total'], 1)

    def test_required_fields_missing(self):
        for field in ('title', 'isbn', 'author', 'publisher',
                      'status', 'total', 'available'):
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

    def test_total_available_bounds(self):
        for overrides in ({'total': 0}, {'total': -1}, {'total': 1.5},
                          {'total': '3'}, {'total': True}, {'total': 1000000},
                          {'total': 2, 'available': 3}, {'available': -1}):
            response = self.client.post('/books', json=self.payload(**overrides))
            self.assertEqual(response.status_code, 400, overrides)
        self.create(total=1, available=0)

    def test_multiple_field_errors(self):
        response = self.client.post(
            '/books', json=self.payload(title='x' * 51, isbn='abc', total=1, available=2))
        self.assertEqual(response.status_code, 400)
        errors = response.get_json()['errors']
        for field in ('title', 'isbn', 'available'):
            self.assertIn(field, errors)

    def test_non_object_payload_rejected(self):
        response = self.client.post('/books', data='[]', content_type='application/json')
        self.assertEqual(response.status_code, 400)


class UpdateTest(BookApiTest):
    def test_update_keeps_id(self):
        book = self.create()
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, title='改名'))
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['book']['id'], book['id'])
        self.assertEqual(self.find_by_isbn(book['isbn'])['id'], book['id'])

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

    def test_total_less_than_lent_rejected(self):
        book = self.create(total=4, available=4)
        self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 2})
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, total=1, available=1))
        self.assertEqual(response.status_code, 400)
        self.assertIn('已借出', response.get_json()['message'])

    def test_available_greater_than_total_rejected(self):
        book = self.create()
        response = self.client.put('/books/' + book['id'],
                                   json=self.put_body(book, total=2, available=3))
        self.assertEqual(response.status_code, 400)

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


class DeleteTest(BookApiTest):
    def test_delete_and_404(self):
        book = self.create()
        response = self.client.delete('/books/' + book['id'])
        self.assertEqual(response.status_code, 200)
        self.assertIn('删除成功', response.get_json()['message'])
        self.assertIsNone(self.find_by_isbn(book['isbn']))
        self.assertEqual(self.client.delete('/books/' + book['id']).status_code, 404)

    def test_delete_with_lent_allowed(self):
        book = self.create(total=4, available=4)
        self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 3})
        self.assertEqual(self.client.delete('/books/' + book['id']).status_code, 200)

    def test_batch_delete_success(self):
        first = self.create()
        second = self.create()
        response = self.client.post('/books/batch-delete',
                                    json={'ids': [first['id'], second['id']]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.get_json()['deleted']),
                         {first['id'], second['id']})

    def test_batch_delete_mixed(self):
        gone = self.create()
        response = self.client.post('/books/batch-delete',
                                    json={'ids': [gone['id'], 'missing-id']})
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn(gone['id'], body['deleted'])
        self.assertEqual(body['failed'], [{'id': 'missing-id', 'message': '图书不存在'}])

    def test_batch_validation(self):
        for overrides in ({}, {'ids': []}, {'ids': 'abc'}, {'ids': [1, 2]},
                          {'ids': ['id-%d' % i for i in range(101)]}):
            response = self.client.post('/books/batch-delete', json=overrides)
            self.assertEqual(response.status_code, 400, overrides)

    def test_batch_dedup(self):
        book = self.create()
        response = self.client.post('/books/batch-delete',
                                    json={'ids': [book['id'], book['id']]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['deleted'], [book['id']])


class BorrowReturnTest(BookApiTest):
    def test_borrow_decrements(self):
        book = self.create(total=5, available=5)
        response = self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['book']['available'], 3)
        self.assertEqual(self.find_by_isbn(book['isbn'])['available'], 3)

    def test_borrow_zero_available_409(self):
        book = self.create(total=2, available=0)
        response = self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 1})
        self.assertEqual(response.status_code, 409)

    def test_borrow_disabled_409(self):
        book = self.create(status='disabled', total=3, available=1)
        response = self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 1})
        self.assertEqual(response.status_code, 409)
        self.assertIn('禁用', response.get_json()['message'])

    def test_borrow_over_available_409(self):
        book = self.create(total=2, available=1)
        response = self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 2})
        self.assertEqual(response.status_code, 409)
        self.assertIn('在库数不足', response.get_json()['message'])

    def test_borrow_invalid_quantity_400(self):
        book = self.create()
        for quantity in (0, -1, 1.5, '2', True):
            response = self.client.post('/books/%s/borrow' % book['id'],
                                        json={'quantity': quantity})
            self.assertEqual(response.status_code, 400, quantity)
        response = self.client.post('/books/%s/borrow' % book['id'], json={})
        self.assertEqual(response.status_code, 400)

    def test_return_increments(self):
        book = self.create(total=4, available=4)
        self.client.post('/books/%s/borrow' % book['id'], json={'quantity': 3})
        response = self.client.post('/books/%s/return' % book['id'], json={'quantity': 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['book']['available'], 3)

    def test_return_when_full_409(self):
        book = self.create(total=2, available=2)
        response = self.client.post('/books/%s/return' % book['id'], json={'quantity': 1})
        self.assertEqual(response.status_code, 409)
        self.assertIn('已借出', response.get_json()['message'])

    def test_return_over_lent_409(self):
        book = self.create(total=4, available=3)
        response = self.client.post('/books/%s/return' % book['id'], json={'quantity': 2})
        self.assertEqual(response.status_code, 409)

    def test_return_invalid_quantity_400(self):
        book = self.create(total=4, available=3)
        for quantity in (0, -1, 1.5, '2'):
            response = self.client.post('/books/%s/return' % book['id'],
                                        json={'quantity': quantity})
            self.assertEqual(response.status_code, 400, quantity)

    def test_disabled_book_can_return(self):
        book = self.create(status='disabled', total=3, available=1)
        response = self.client.post('/books/%s/return' % book['id'], json={'quantity': 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['book']['available'], 3)

    def test_borrow_return_missing_book_404(self):
        self.assertEqual(self.client.post(
            '/books/missing/borrow', json={'quantity': 1}).status_code, 404)
        self.assertEqual(self.client.post(
            '/books/missing/return', json={'quantity': 1}).status_code, 404)


class PersistenceTest(BookApiTest):
    def test_data_survives_app_recreate(self):
        book = self.create(title='重启后仍在')
        second_app = create_app({'BOOKS_DB_PATH': self.db_path,
                                 'SEED_DEMO_DATA': False})
        response = second_app.test_client().get('/books')
        books = response.get_json()['books']
        self.assertEqual(len(books), 1)
        self.assertEqual(books[0]['id'], book['id'])
        self.assertEqual(books[0]['title'], '重启后仍在')

    def test_seed_disabled_for_tests(self):
        response = self.client.get('/books')
        self.assertEqual(response.get_json()['total'], 0)


class ConcurrencyTest(BookApiTest):
    def test_parallel_borrow_no_oversell(self):
        book = self.create(total=10, available=10)
        results = []
        lock = threading.Lock()
        barrier = threading.Barrier(20)

        def worker():
            client = self.app.test_client()
            barrier.wait()
            response = client.post('/books/%s/borrow' % book['id'],
                                   json={'quantity': 1})
            with lock:
                results.append(response.status_code)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(results.count(200), 10, results)
        self.assertTrue(all(code == 409 for code in results if code != 200), results)
        latest = self.find_by_isbn(book['isbn'])
        self.assertEqual(latest['available'], 0)
        self.assertGreaterEqual(latest['available'], 0)


if __name__ == '__main__':
    unittest.main()
