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
  validateQuantity,
} from '../src/utils/bookValidation.mjs';

const BASE_FORM = {
  title: '书籍名称',
  isbn: '0201633612',
  author: '作者',
  publisher: '出版社',
  publishDate: '',
  status: 'normal',
  total: '1',
  available: '1',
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

test('总数必须为不小于 1 的整数（含上限与小数/负数）', () => {
  assert.equal(validateBookField('total', form({ total: '0' })), '总数必须为不小于 1 的整数');
  assert.equal(validateBookField('total', form({ total: '1.5' })), '总数必须为不小于 1 的整数');
  assert.equal(validateBookField('total', form({ total: '-1' })), '总数必须为不小于 1 的整数');
  assert.equal(validateBookField('total', form({ total: 'abc' })), '总数必须为不小于 1 的整数');
  assert.equal(validateBookField('total', form({ total: '1000000' })), '总数必须为不小于 1 的整数');
  assert.equal(validateBookField('total', form({ total: '3' })), '');
});

test('修改时总数不得小于已借出数', () => {
  assert.equal(
    validateBookField('total', form({ total: '1' }), { isEdit: true, lent: 2 }),
    '总数不能小于已借出数（2）',
  );
  assert.equal(validateBookField('total', form({ total: '2' }), { isEdit: true, lent: 2 }), '');
});

test('在库数范围 0..总数', () => {
  assert.equal(validateBookField('available', form({ total: '3', available: '4' })), '在库数必须为 0 到总数之间的整数');
  assert.equal(validateBookField('available', form({ total: '3', available: '-1' })), '在库数必须为 0 到总数之间的整数');
  assert.equal(validateBookField('available', form({ total: '3', available: '1.5' })), '在库数必须为 0 到总数之间的整数');
  assert.equal(validateBookField('available', form({ total: '3', available: '0' })), '');
  assert.equal(validateBookField('available', form({ total: '3', available: '3' })), '');
});

test('借出数量边界（0、小数、超在库数）', () => {
  const book = { total: 3, available: 1 };
  assert.equal(validateQuantity('borrow', '1', book), '');
  assert.equal(validateQuantity('borrow', '0', book), '借出数量必须为不小于 1 的整数');
  assert.equal(validateQuantity('borrow', '1.5', book), '借出数量必须为不小于 1 的整数');
  assert.equal(validateQuantity('borrow', '', book), '借出数量必须为不小于 1 的整数');
  assert.equal(validateQuantity('borrow', '2', book), '借出数量不能超过在库数（1）');
});

test('还回数量边界（0、小数、超已借出数）', () => {
  const book = { total: 3, available: 1 };
  assert.equal(validateQuantity('return', '2', book), '');
  assert.equal(validateQuantity('return', '0', book), '还回数量必须为不小于 1 的整数');
  assert.equal(validateQuantity('return', '2.5', book), '还回数量必须为不小于 1 的整数');
  assert.equal(validateQuantity('return', '3', book), '还回数量不能超过已借出数（2）');
});

test('在库数为 0 / 等于总数时的借还限制', () => {
  const empty = { total: 3, available: 0 };
  const full = { total: 3, available: 3 };
  assert.equal(validateQuantity('borrow', '1', empty), '借出数量不能超过在库数（0）');
  assert.equal(validateQuantity('return', '1', full), '还回数量不能超过已借出数（0）');
  assert.equal(validateQuantity('borrow', '3', full), '');
});
