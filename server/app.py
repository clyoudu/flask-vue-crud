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
        return jsonify({'status': 'error', 'message': '图书不存在'}), 404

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

    @app.route('/books/<book_id>', methods=['PUT', 'DELETE'])
    def single_book(book_id):
        if request.method == 'PUT':
            book = storage.update_book(get_db(), book_id, json_body())
            return jsonify({
                'status': 'success',
                'message': '修改成功',
                'book': book,
            })
        if not storage.delete_book(get_db(), book_id):
            raise NotFound(book_id)
        return jsonify({'status': 'success', 'message': '删除成功'})

    @app.route('/books/<book_id>/borrow', methods=['POST'])
    def borrow_book(book_id):
        quantity = validation.validate_quantity(json_body(), 'borrow')
        book = storage.borrow_book(get_db(), book_id, quantity)
        return jsonify({
            'status': 'success',
            'message': '借出成功',
            'book': book,
        })

    @app.route('/books/<book_id>/return', methods=['POST'])
    def return_book(book_id):
        quantity = validation.validate_quantity(json_body(), 'return')
        book = storage.return_book(get_db(), book_id, quantity)
        return jsonify({
            'status': 'success',
            'message': '还回成功',
            'book': book,
        })

    return app


app = create_app()


if __name__ == '__main__':
    app.run()
