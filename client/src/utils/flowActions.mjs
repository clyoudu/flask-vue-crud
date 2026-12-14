export const FLOW_ACTION_OPTIONS = [
  { value: 'borrow', label: '借出' },
  { value: 'return', label: '还回' },
  { value: 'disable', label: '禁用' },
  { value: 'enable', label: '启用' },
  { value: 'copyCreate', label: '新增复本' },
  { value: 'copyUpdate', label: '修改复本' },
  { value: 'copyDelete', label: '删除复本' },
]

const LABELS = FLOW_ACTION_OPTIONS.reduce((acc, item) => {
  acc[item.value] = item.label
  return acc
}, {})

const CLASSES = {
  borrow: 'action-borrow',
  return: 'action-return',
  disable: 'action-disable',
  enable: 'action-enable',
  copyCreate: 'action-maint',
  copyUpdate: 'action-maint',
  copyDelete: 'action-maint',
}

export function flowActionLabel(action) {
  return LABELS[action] || action || '-'
}

export function flowActionClass(action) {
  return CLASSES[action] || 'action-maint'
}
