"""书籍/复本/流水字段规范化、校验与查询参数处理。

服务端为最终判定：所有写操作与查询参数都先经过本模块，
校验失败统一抛出 ValidationError（HTTP 400，个别场景 409）。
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
PAGE_RE = re.compile(r'^\d+$')
LOCATION_RE = re.compile(r'^F\d+-Z\d+-S\d+-L\d+-\d+-\d+$')

STATUSES = ('normal', 'disabled')
FLOW_ACTIONS = ('borrow', 'return', 'disable', 'enable',
                'copyCreate', 'copyUpdate', 'copyDelete')
TEXT_MAX = 50
OPERATOR_MAX = 50
REMARK_MAX = 200
LOCATION_MAX = 32
SEGMENT_MAX = 999999
BATCH_MAX = 100
RANGE_MAX_DAYS = 92
PAGE_SIZE = 20
LOCATION_HINT = '位置格式应为 F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}'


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


def _validate_required_text(payload, field, label, errors):
    value = payload.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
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


def _validate_operator(payload, errors, label, required):
    value = payload.get('operator')
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            errors['operator'] = '请输入%s' % label
        return None
    if not isinstance(value, str):
        errors['operator'] = '%s长度需为 1-%d' % (label, OPERATOR_MAX)
        return None
    value = value.strip()
    if not value:
        if required:
            errors['operator'] = '请输入%s' % label
        return None
    if len(value) > OPERATOR_MAX:
        errors['operator'] = '%s长度需为 1-%d' % (label, OPERATOR_MAX)
        return None
    return value


def _validate_remark(payload, errors):
    value = payload.get('remark')
    if value is None:
        return None
    if not isinstance(value, str):
        errors['remark'] = '备注长度不能超过 %d' % REMARK_MAX
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > REMARK_MAX:
        errors['remark'] = '备注长度不能超过 %d' % REMARK_MAX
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

    if errors:
        raise ValidationError(errors, message=isbn_error)
    return data


def validate_location_value(raw, copy_no=None):
    """校验并规范位置，返回大写后的位置字符串。

    copy_no 不为空时校验末段必须等于该编号（用于修改复本）。
    """
    errors = {}
    location = _parse_location(raw, errors, copy_no)
    if errors:
        raise ValidationError(errors)
    return location


def _parse_location(raw, errors, copy_no=None):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        errors['location'] = '请输入位置'
        return None
    if not isinstance(raw, str):
        errors['location'] = LOCATION_HINT
        return None
    value = raw.strip().upper()
    if len(value) > LOCATION_MAX:
        errors['location'] = '位置长度不能超过 %d' % LOCATION_MAX
        return None
    if not LOCATION_RE.match(value):
        errors['location'] = LOCATION_HINT
        return None
    parts = value.split('-')
    segments = [int(parts[0][1:]), int(parts[1][1:]), int(parts[2][1:]),
                int(parts[3][1:]), int(parts[4]), int(parts[5])]
    if any(number < 1 or number > SEGMENT_MAX for number in segments):
        errors['location'] = '位置各数值段必须为正整数'
        return None
    if copy_no is not None and segments[-1] != copy_no:
        errors['location'] = '位置末段必须等于复本编号 %d' % copy_no
        return None
    return value


def validate_location_matches(location, copy_no):
    """位置已通过格式校验后，核对末段是否等于指定复本编号。"""
    if location_segment(location) != copy_no:
        raise ValidationError(
            {'location': '位置末段必须等于复本编号 %d' % copy_no})


def location_segment(location):
    return int(location.rsplit('-', 1)[1])


def validate_copy_payload(payload):
    errors = {}
    location = _parse_location(payload.get('location'), errors)
    remark = _validate_remark(payload, errors)
    operator = _validate_operator(payload, errors, '操作人', required=False)
    if errors:
        raise ValidationError(errors)
    return {'location': location, 'remark': remark, 'operator': operator}


def validate_disable_payload(payload):
    errors = {}
    operator = _validate_operator(payload, errors, '禁用人', required=True)
    reason = _validate_required_text(payload, 'reason', '禁用原因', errors)
    if errors:
        raise ValidationError(errors)
    return {'operator': operator, 'reason': reason}


def validate_enable_payload(payload):
    errors = {}
    operator = _validate_operator(payload, errors, '启用人', required=True)
    if errors:
        raise ValidationError(errors)
    return {'operator': operator}


def validate_copy_ids(payload):
    copy_ids = payload.get('copyIds')
    if not isinstance(copy_ids, list) or not copy_ids:
        raise ValidationError({'copyIds': '请选择至少一个复本'})
    unique_ids = []
    seen = set()
    for item in copy_ids:
        if not isinstance(item, str) or not item:
            raise ValidationError({'copyIds': 'copyIds 必须为非空字符串数组'})
        if item not in seen:
            seen.add(item)
            unique_ids.append(item)
    if len(unique_ids) > BATCH_MAX:
        raise ValidationError({'copyIds': '单次最多操作 %d 个复本' % BATCH_MAX})
    return unique_ids


def validate_batch_action(payload, action):
    errors = {}
    copy_ids = None
    try:
        copy_ids = validate_copy_ids(payload)
    except ValidationError as error:
        errors.update(error.errors)
    label = '借出人' if action == 'borrow' else '还回人'
    operator = _validate_operator(payload, errors, label, required=True)
    remark = _validate_remark(payload, errors)
    if errors:
        raise ValidationError(errors)
    return copy_ids, operator, remark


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


def validate_page(args):
    raw = (args.get('page') or '').strip() or '1'
    if not PAGE_RE.match(raw) or int(raw) < 1:
        raise ValidationError({}, message='页码必须为正整数')
    return int(raw)


def validate_flow_filters(args):
    filters = {
        'isbn': None,
        'title': None,
        'location': None,
        'operator': None,
        'remark': None,
        'action': None,
    }
    isbn_raw = (args.get('isbn') or '').strip()
    if isbn_raw:
        filters['isbn'] = normalize_isbn(isbn_raw)
    for key in ('title', 'location', 'operator', 'remark'):
        value = (args.get(key) or '').strip()
        filters[key] = value or None
    action = (args.get('action') or '').strip()
    if action:
        if action not in FLOW_ACTIONS:
            raise ValidationError({'action': '操作类型取值不合法'})
        filters['action'] = action

    from_raw = (args.get('from') or '').strip()
    to_raw = (args.get('to') or '').strip()
    if not from_raw or not to_raw:
        raise ValidationError({}, message='请选择完整的操作时间起止日期')
    errors = {}
    if not is_valid_date(from_raw):
        errors['from'] = '操作时间格式应为 YYYY-MM-DD'
    if not is_valid_date(to_raw):
        errors['to'] = '操作时间格式应为 YYYY-MM-DD'
    if errors:
        raise ValidationError(errors)
    start = datetime.strptime(from_raw, '%Y-%m-%d').date()
    end = datetime.strptime(to_raw, '%Y-%m-%d').date()
    if start > end:
        raise ValidationError({}, message='起始日期不能晚于结束日期')
    if (end - start).days + 1 > RANGE_MAX_DAYS:
        raise ValidationError(
            {}, message='时间跨度不能超过 %d 个自然日' % RANGE_MAX_DAYS)
    filters['from'] = from_raw
    filters['to'] = to_raw
    filters['page'] = validate_page(args)
    return filters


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
