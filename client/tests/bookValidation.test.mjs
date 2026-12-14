import test from 'node:test';
import assert from 'node:assert/strict';

import {
  charLength,
  normalizeIsbn,
  isValidIsbn10,
  isValidIsbn13,
  isValidIsbn,
  isValidDate,
  validateBookField,
  validateLocation,
  validateOperator,
  validateRemark,
  validateCopyIds,
  validateFlowRange,
} from '../src/utils/bookValidation.mjs';

const BASE_FORM = {
  title: '书籍名称',
  isbn: '0201633612',
  author: '作者',
  publisher: '出版社',
  publishDate: '',
  status: 'normal',
};

function form(overrides = {}) {
  return { ...BASE_FORM, ...overrides };
}

test('normalizeIsbn 去掉连字符/空格并大写末位 x', () => {
  assert.equal(normalizeIsbn('0-201-63361-2'), '0201633612');
  assert.equal(normalizeIsbn(' 978 7 115 42802 8 '), '9787115428028');
  assert.equal(normalizeIsbn('155404295x'), '155404295X');
  assert.equal(normalizeIsbn(''), '');
});

test('ISBN-10 校验位', () => {
  assert.equal(isValidIsbn10('0201633612'), true);
  assert.equal(isValidIsbn10('0201633613'), false);
  assert.equal(isValidIsbn10('020163361'), false);
});

test('ISBN-13 校验位', () => {
  assert.equal(isValidIsbn13('9787115428028'), true);
  assert.equal(isValidIsbn13('9787115428029'), false);
  assert.equal(isValidIsbn13('978711542802'), false);
});

test('isValidIsbn 同时支持 ISBN-10（含 X）与 ISBN-13', () => {
  assert.equal(isValidIsbn('0201633612'), true);
  assert.equal(isValidIsbn('155404295X'), true);
  assert.equal(isValidIsbn('9787115428028'), true);
  assert.equal(isValidIsbn('1234567890'), false);
});

test('charLength 按 Unicode 码点计数', () => {
  assert.equal(charLength('abc'), 3);
  assert.equal(charLength('📚📚'), 2);
  assert.equal(charLength(''), 0);
});

test('isValidDate 校验格式与真实日期', () => {
  assert.equal(isValidDate('2025-06-25'), true);
  assert.equal(isValidDate('2025-02-30'), false);
  assert.equal(isValidDate('2025-6-5'), false);
  assert.equal(isValidDate(''), false);
});

test('书名必填与 1-50 长度边界', () => {
  assert.equal(validateBookField('title', form({ title: '   ' })), '请输入书名');
  assert.equal(validateBookField('title', form({ title: 'a'.repeat(50) })), '');
  assert.equal(validateBookField('title', form({ title: 'a'.repeat(51) })), '书名长度需为 1-50');
});

test('作者与出版社必填与长度', () => {
  assert.equal(validateBookField('author', form({ author: '' })), '请输入作者');
  assert.equal(validateBookField('author', form({ author: 'a'.repeat(51) })), '作者长度需为 1-50');
  assert.equal(validateBookField('publisher', form({ publisher: '' })), '请输入出版社');
  assert.equal(validateBookField('publisher', form({ publisher: 'a'.repeat(51) })), '出版社长度需为 1-50');
});

test('ISBN 必填、格式、唯一性（规范化比较）', () => {
  assert.equal(validateBookField('isbn', form({ isbn: '' })), '请输入 ISBN');
  assert.equal(validateBookField('isbn', form({ isbn: '1234567890' })), 'ISBN 格式不正确');
  assert.equal(
    validateBookField('isbn', form({ isbn: '0-201-63361-3' })),
    'ISBN 格式不正确',
  );
  assert.equal(
    validateBookField('isbn', form({ isbn: '0-201-63361-2' }), { existingIsbns: ['0201633612'] }),
    'ISBN 已存在',
  );
  assert.equal(
    validateBookField('isbn', form({ isbn: '0-201-63361-2' }), { existingIsbns: ['9787115428028'] }),
    '',
  );
});

test('修改模式不校验 ISBN', () => {
  assert.equal(validateBookField('isbn', form({ isbn: 'bad' }), { isEdit: true }), '');
});

test('出版时间可空，填写时须合法', () => {
  assert.equal(validateBookField('publishDate', form({ publishDate: '' })), '');
  assert.equal(validateBookField('publishDate', form({ publishDate: '2025-06-25' })), '');
  assert.equal(
    validateBookField('publishDate', form({ publishDate: '2025-02-30' })),
    '出版时间格式应为 YYYY-MM-DD',
  );
});

test('状态仅允许 normal/disabled', () => {
  assert.equal(validateBookField('status', form({ status: 'normal' })), '');
  assert.equal(validateBookField('status', form({ status: 'disabled' })), '');
  assert.equal(validateBookField('status', form({ status: 'other' })), '请选择状态');
});

test('复本位置格式、数值段与末段编号校验', () => {
  assert.equal(validateLocation('', 1), '请输入位置');
  assert.equal(validateLocation('   ', 1), '请输入位置');
  assert.equal(validateLocation('F1-Z18-S2-L5-5-1', 1), '');
  assert.equal(validateLocation('f1-z18-s2-l5-5-1', 1), '');
  assert.equal(validateLocation('X1-Z18-S2-L5-5-1', 1), '位置格式应为 F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}');
  assert.equal(validateLocation('F1-Z18-S2-L5-5', 1), '位置格式应为 F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}');
  assert.equal(validateLocation('F0-Z18-S2-L5-5-1', 1), '位置各数值段必须为正整数');
  assert.equal(validateLocation('F1-Z18-S2-L5-5-2', 1), '位置末段必须等于复本编号 1');
  assert.equal(validateLocation('F1-Z18-S2-L5-5-2', 2), '');
});

test('复本位置长度上限 32', () => {
  const longLocation = `F${'1'.repeat(40)}-Z1-S1-L1-1-1`;
  assert.equal(validateLocation(longLocation, 1), '位置长度不能超过 32');
});

test('操作人必填/选填与长度', () => {
  assert.equal(validateOperator('', '借出人', true), '请输入借出人');
  assert.equal(validateOperator('  ', '借出人', true), '请输入借出人');
  assert.equal(validateOperator('', '操作人', false), '');
  assert.equal(validateOperator('张三', '借出人', true), '');
  assert.equal(validateOperator('a'.repeat(51), '还回人', true), '还回人长度需为 1-50');
  assert.equal(validateOperator('a'.repeat(50), '禁用人', true), '');
});

test('备注长度上限 200', () => {
  assert.equal(validateRemark(''), '');
  assert.equal(validateRemark('a'.repeat(200)), '');
  assert.equal(validateRemark('a'.repeat(201)), '备注长度不能超过 200');
});

test('借还复本清单至少一个且不超过 100 个', () => {
  assert.equal(validateCopyIds([], '借出'), '请选择至少一个复本');
  assert.equal(validateCopyIds(['c1'], '借出'), '');
  assert.equal(validateCopyIds(new Array(100).fill('c'), '借出'), '');
  assert.equal(validateCopyIds(new Array(101).fill('c'), '借出'), '单次最多借出 100 个复本');
  assert.equal(validateCopyIds(new Array(101).fill('c'), '还回'), '单次最多还回 100 个复本');
});

test('流水时间范围：必填、格式、倒置、92 天边界', () => {
  assert.equal(validateFlowRange('', ''), '请选择完整的操作时间起止日期');
  assert.equal(validateFlowRange('2025-13-01', '2025-12-01'), '操作时间格式应为 YYYY-MM-DD');
  assert.equal(validateFlowRange('2025-12-31', '2025-12-01'), '起始日期不能晚于结束日期');
  assert.equal(validateFlowRange('2025-09-14', '2025-12-14'), '');
  assert.equal(validateFlowRange('2025-09-13', '2025-12-14'), '时间跨度不能超过 92 个自然日');
  assert.equal(validateFlowRange('2025-12-14', '2025-12-14'), '');
});
