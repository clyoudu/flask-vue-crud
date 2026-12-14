import test from 'node:test';
import assert from 'node:assert/strict';

import {
  defaultFlowRange,
  flowSpanDays,
  formatDate,
  formatDateTime,
  FLOW_RANGE_MAX_DAYS,
} from '../src/utils/datetime.mjs';

test('defaultFlowRange 为最近 92 个自然日（含当天）', () => {
  const now = new Date(2026, 11, 14); // 2026-12-14 本地时间
  const range = defaultFlowRange(now);
  assert.equal(range.to, '2026-12-14');
  assert.equal(range.from, '2026-09-14');
  assert.equal(flowSpanDays(range.from, range.to), FLOW_RANGE_MAX_DAYS);
});

test('defaultFlowRange 跨月/跨年边界', () => {
  const range = defaultFlowRange(new Date(2026, 0, 1));
  assert.equal(range.to, '2026-01-01');
  assert.equal(range.from, '2025-10-02');
  assert.equal(flowSpanDays(range.from, range.to), 92);
});

test('flowSpanDays 含起止日', () => {
  assert.equal(flowSpanDays('2026-12-14', '2026-12-14'), 1);
  assert.equal(flowSpanDays('2026-12-13', '2026-12-14'), 2);
  assert.equal(flowSpanDays('2026-09-14', '2026-12-14'), 92);
  assert.equal(flowSpanDays('2026-09-13', '2026-12-14'), 93);
});

test('formatDate 补零', () => {
  assert.equal(formatDate(new Date(2026, 0, 5)), '2026-01-05');
});

test('formatDateTime 将 T 替换为空格并保持秒', () => {
  assert.equal(formatDateTime('2026-12-14T11:20:30'), '2026-12-14 11:20:30');
  assert.equal(formatDateTime(null), '');
});
