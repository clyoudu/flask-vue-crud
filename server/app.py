import os
import sqlite3

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

import storage
import validation
from storage import Conflict, NotFound


def _env_flag(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def create_app(config=None):
    app = Flask(__name__)
    default_db = os.environ.get('BOOKS_DB_PATH') or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'books.db')
    app.config['BOOKS_DB_PATH'] = default_db
    app.config['SEED_DEMO_DATA'] = _env_flag(
        os.environ.get('SEED_DEMO_DATA'), default=True)
    if config:
        app.config.update(config)
    if isinstance(app.config.get('SEED_DEMO_DATA'), str):
        app.config['SEED_DEMO_DATA'] = _env_flag(app.config['SEED_DEMO_DATA'])

    app.json.ensure_ascii = False

    storage.init_schema(app.config['BOOKS_DB_PATH'])
    if app.config['SEED_DEMO_DATA']:
        storage.seed_demo_books(app.config['BOOKS_DB_PATH'])

    CORS(app, resources={r'/*': {'origins': '*'}})

    def get_db():
        if 'db' not in g:
            g.db = storage.connect(app.config['BOOKS_DB_PATH'])
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        connection = g.pop('db', None)
        if connection is not None:
            connection.close()

    def json_body():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise validation.ValidationError({'body': '请求体必须为 JSON 对象'})
        return payload

    @app.errorhandler(validation.ValidationError)
    def handle_validation_error(error):
        payload = {'status': 'error', 'message': error.message}
        if error.errors:
            payload['errors'] = error.errors
        return jsonify(payload), error.status

    @app.errorhandler(NotFound)
    def handle_not_found(error):
        return jsonify({'status': 'error', 'message': error.message}), 404

    @app.errorhandler(Conflict)
    def handle_conflict(error):
        return jsonify({'status': 'error', 'message': str(error)}), 409

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        return jsonify({'status': 'error', 'message': error.description}), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        app.logger.exception('Unhandled error')
        return jsonify({'status': 'error', 'message': '服务器内部错误'}), 500

    # sanity check route
    @app.route('/ping', methods=['GET'])
    def ping_pong():
        return jsonify('pong!')

    @app.route('/books', methods=['GET', 'POST'])
    def books_collection():
        if request.method == 'POST':
            data = validation.validate_create_payload(json_body())
            try:
                book = storage.insert_book(get_db(), data)
            except sqlite3.IntegrityError:
                raise validation.ValidationError(
                    {}, message='ISBN 已存在', status=409)
            return jsonify({
                'status': 'success',
                'message': '新增成功',
                'book': book,
            }), 201

        filters = validation.normalize_filters(request.args)
        books = storage.list_books(get_db(), filters)
        return jsonify({
            'status': 'success',
            'books': books,
            'total': len(books),
        })

    @app.route('/books/batch-delete', methods=['POST'])
    def batch_delete_books():
        ids = validation.validate_batch_ids(json_body())
        deleted, failed = storage.delete_many(get_db(), ids)
        message = '批量删除完成：成功 %d 本，失败 %d 本' % (len(deleted), len(failed))
        return jsonify({
            'status': 'success',
            'message': message,
            'deleted': deleted,
            'failed': failed,
        })

    @app.route('/books/<book_id>', methods=['GET', 'PUT', 'DELETE'])
    def single_book(book_id):
        if request.method == 'GET':
            book = storage.get_book(get_db(), book_id)
            if book is None:
                raise NotFound()
            return jsonify({'status': 'success', 'book': book})
        if request.method == 'PUT':
            book = storage.update_book(get_db(), book_id, json_body())
            return jsonify({
                'status': 'success',
                'message': '修改成功',
                'book': book,
            })
        storage.delete_book(get_db(), book_id)
        return jsonify({'status': 'success', 'message': '删除成功'})

    @app.route('/books/<book_id>/copies', methods=['GET', 'POST'])
    def copies_collection(book_id):
        if request.method == 'GET':
            data = storage.get_copies(get_db(), book_id)
            return jsonify({'status': 'success', **data})
        data = validation.validate_copy_payload(json_body())
        copy = storage.create_copy(get_db(), book_id, data)
        return jsonify({
            'status': 'success',
            'message': '新增复本成功',
            'copy': copy,
        }), 201

    @app.route('/books/<book_id>/copies/<copy_id>', methods=['PUT', 'DELETE'])
    def single_copy(book_id, copy_id):
        if request.method == 'PUT':
            data = validation.validate_copy_payload(json_body())
            copy = storage.update_copy(get_db(), book_id, copy_id, data)
            return jsonify({
                'status': 'success',
                'message': '修改复本成功',
                'copy': copy,
            })
        storage.delete_copy(get_db(), book_id, copy_id)
        return jsonify({'status': 'success', 'message': '删除复本成功'})

    @app.route('/books/<book_id>/borrow', methods=['POST'])
    def borrow_book(book_id):
        copy_ids, operator, remark = validation.validate_batch_action(
            json_body(), 'borrow')
        result = storage.borrow_copies(
            get_db(), book_id, copy_ids, operator, remark)
        message = '借出完成：成功 %d 个，失败 %d 个' % (
            len(result['succeeded']), len(result['failed']))
        return jsonify({
            'status': 'success',
            'message': message,
            **result,
        })

    @app.route('/books/<book_id>/return', methods=['POST'])
    def return_book(book_id):
        copy_ids, operator, remark = validation.validate_batch_action(
            json_body(), 'return')
        result = storage.return_copies(
            get_db(), book_id, copy_ids, operator, remark)
        message = '还回完成：成功 %d 个，失败 %d 个' % (
            len(result['succeeded']), len(result['failed']))
        return jsonify({
            'status': 'success',
            'message': message,
            **result,
        })

    @app.route('/books/<book_id>/copies/<copy_id>/disable', methods=['POST'])
    def disable_copy(book_id, copy_id):
        data = validation.validate_disable_payload(json_body())
        copy = storage.set_copy_status(
            get_db(), book_id, copy_id, 'disable',
            data['operator'], data['reason'])
        return jsonify({
            'status': 'success',
            'message': '已禁用复本',
            'copy': copy,
        })

    @app.route('/books/<book_id>/copies/<copy_id>/enable', methods=['POST'])
    def enable_copy(book_id, copy_id):
        data = validation.validate_enable_payload(json_body())
        copy = storage.set_copy_status(
            get_db(), book_id, copy_id, 'enable', data['operator'])
        return jsonify({
            'status': 'success',
            'message': '已启用复本',
            'copy': copy,
        })

    @app.route('/books/<book_id>/copies/<copy_id>/flows', methods=['GET'])
    def copy_flows(book_id, copy_id):
        page = validation.validate_page(request.args)
        data = storage.list_copy_flows(get_db(), book_id, copy_id, page)
        return jsonify({'status': 'success', **data})

    @app.route('/flows', methods=['GET'])
    def global_flows():
        filters = validation.validate_flow_filters(request.args)
        data = storage.list_flows(get_db(), filters)
        return jsonify({'status': 'success', **data})

    return app


app = create_app()


if __name__ == '__main__':
    app.run()
