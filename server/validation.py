"""书籍字段规范化、校验与查询参数处理。

服务端为最终判定：所有写操作与查询参数都先经过本模块，
校验失败统一抛出 ValidationError（HTTP 400/409）。
"""

import re
from datetime import datetime


class ValidationError(Exception):
    def __init__(self, errors=None, message=None, status=400):
        errors = errors or {}
        self.errors = errors
        self.status = status
        if message is None:
            message = next(iter(errors.values()), '请求参数不合法')
        self.message = message
        super().__init__(message)


ISBN10_RE = re.compile(r'^\d{9}[\dX]$')
ISBN13_RE = re.compile(r'^\d{13}$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

STATUSES = ('normal', 'disabled')
TEXT_MAX = 50
TOTAL_MAX = 999999
QUANTITY_MAX = 999999
BATCH_MAX = 100


def normalize_isbn(raw):
    return re.sub(r'[\s-]', '', raw).upper()


def is_valid_isbn10(value):
    if not ISBN10_RE.match(value):
        return False
    total = 0
    for index, char in enumerate(value):
        digit = 10 if char == 'X' else int(char)
        total += digit * (10 - index)
    return total % 11 == 0


def is_valid_isbn13(value):
    if not ISBN13_RE.match(value):
        return False
    total = sum(
        int(char) * (1 if index % 2 == 0 else 3)
        for index, char in enumerate(value)
    )
    return total % 10 == 0


def is_valid_isbn(value):
    return is_valid_isbn10(value) or is_valid_isbn13(value)


def is_valid_date(value):
    if not DATE_RE.match(value):
        return False
    try:
        datetime.strptime(value, '%Y-%m-%d')
    except ValueError:
        return False
    return True


def _validate_text(payload, field, label, errors):
    value = payload.get(field)
    if value is None:
        errors[field] = '请输入%s' % label
        return None
    if not isinstance(value, str):
        errors[field] = '%s长度需为 1-50' % label
        return None
    value = value.strip()
    if not value:
        errors[field] = '请输入%s' % label
        return None
    if len(value) > TEXT_MAX:
        errors[field] = '%s长度需为 1-50' % label
        return None
    return value


def _validate_isbn(payload, errors):
    value = payload.get('isbn')
    if value is None or (isinstance(value, str) and not value.strip()):
        errors['isbn'] = '请输入 ISBN'
        return None
    if not isinstance(value, str):
        errors['isbn'] = 'ISBN 格式不正确'
        return None
    normalized = normalize_isbn(value)
    if not is_valid_isbn(normalized):
        errors['isbn'] = 'ISBN 格式不正确'
        return None
    return normalized


def _validate_publish_date(value, field, errors):
    if value is None:
        return None
    if not isinstance(value, str):
        errors[field] = '出版时间格式应为 YYYY-MM-DD'
        return None
    value = value.strip()
    if not value:
        return None
    if not is_valid_date(value):
        errors[field] = '出版时间格式应为 YYYY-MM-DD'
        return None
    return value


def _validate_status(payload, errors):
    value = payload.get('status')
    if value not in STATUSES:
        errors['status'] = '状态取值不合法'
        return None
    return value


def _validate_total(payload, errors):
    value = payload.get('total')
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= TOTAL_MAX):
        errors['total'] = '总数必须为不小于 1 的整数'
        return None
    return value


def _validate_available(payload, total, errors):
    message = '在库数必须为 0 到总数之间的整数'
    value = payload.get('available')
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        errors['available'] = message
        return None
    if total is not None and value > total:
        errors['available'] = message
        return None
    return value


def validate_create_payload(payload):
    errors = {}
    data = {
        'title': _validate_text(payload, 'title', '书名', errors),
        'isbn': _validate_isbn(payload, errors),
        'author': _validate_text(payload, 'author', '作者', errors),
        'publisher': _validate_text(payload, 'publisher', '出版社', errors),
        'status': _validate_status(payload, errors),
    }
    if 'publishDate' in payload:
        data['publish_date'] = _validate_publish_date(
            payload.get('publishDate'), 'publishDate', errors)
    else:
        data['publish_date'] = None
    total = _validate_total(payload, errors)
    data['total'] = total
    data['available'] = _validate_available(payload, total, errors)
    if errors:
        raise ValidationError(errors)
    return data


def validate_update_payload(payload, current):
    errors = {}
    data = {
        'title': _validate_text(payload, 'title', '书名', errors),
        'author': _validate_text(payload, 'author', '作者', errors),
        'publisher': _validate_text(payload, 'publisher', '出版社', errors),
        'status': _validate_status(payload, errors),
    }
    if 'publishDate' in payload:
        data['publish_date'] = _validate_publish_date(
            payload.get('publishDate'), 'publishDate', errors)
    else:
        data['publish_date'] = current['publishDate']

    isbn_error = None
    if payload.get('isbn') is not None:
        raw = payload.get('isbn')
        if not isinstance(raw, str) or normalize_isbn(raw) != current['isbn']:
            isbn_error = 'ISBN 不可修改'
            errors['isbn'] = isbn_error

    total = _validate_total(payload, errors)
    data['total'] = total
    data['available'] = _validate_available(payload, total, errors)
    lent = current['total'] - current['available']
    if total is not None and total < lent:
        errors['total'] = '总数不能小于已借出数（%d）' % lent
        data['total'] = None
    if errors:
        raise ValidationError(errors, message=isbn_error)
    return data


def validate_quantity(payload, action):
    label = '借出数量' if action == 'borrow' else '还回数量'
    value = payload.get('quantity')
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= QUANTITY_MAX):
        raise ValidationError({}, message='%s必须为不小于 1 的整数' % label)
    return value


def validate_batch_ids(payload):
    ids = payload.get('ids')
    if not isinstance(ids, list) or not ids:
        raise ValidationError({'ids': 'ids 必须为非空字符串数组'})
    unique_ids = []
    seen = set()
    for item in ids:
        if not isinstance(item, str) or not item:
            raise ValidationError({'ids': 'ids 必须为非空字符串数组'})
        if item not in seen:
            seen.add(item)
            unique_ids.append(item)
    if len(unique_ids) > BATCH_MAX:
        raise ValidationError({'ids': '单次批量删除不能超过 %d 本' % BATCH_MAX})
    return unique_ids


def normalize_filters(args):
    filters = {}
    title = (args.get('title') or '').strip()
    filters['title'] = title or None
    isbn_raw = (args.get('isbn') or '').strip()
    filters['isbn'] = normalize_isbn(isbn_raw) if isbn_raw else None
    status = (args.get('status') or '').strip()
    if status:
        if status not in STATUSES:
            raise ValidationError({'status': '状态取值不合法'})
        filters['status'] = status
    else:
        filters['status'] = None
    errors = {}
    for key in ('publishDateFrom', 'publishDateTo'):
        raw = (args.get(key) or '').strip()
        field = 'publish_date_from' if key == 'publishDateFrom' else 'publish_date_to'
        if not raw:
            filters[field] = None
        elif is_valid_date(raw):
            filters[field] = raw
        else:
            errors[key] = '出版时间格式应为 YYYY-MM-DD'
    if errors:
        raise ValidationError(errors)
    return filters
