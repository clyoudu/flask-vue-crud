<template>
  <div v-if="visible">
    <div
      class="modal fade show d-block"
      tabindex="-1"
      role="dialog"
      aria-modal="true"
      @click.self="requestClose">
      <div class="modal-dialog modal-lg" role="document">
        <div class="modal-content">
          <div class="modal-header">
            <h5 class="modal-title">{{ isBorrow ? '借出复本' : '还回复本' }}</h5>
            <button
              type="button"
              class="btn-close"
              aria-label="关闭"
              :disabled="saving"
              @click="requestClose">
            </button>
          </div>
          <div class="modal-body">
            <div v-if="result" class="alert alert-warning py-2 px-3 small">
              <div class="fw-semibold">{{ result.message }}</div>
              <ul v-if="failedItems.length" class="mb-0 mt-2 ps-3">
                <li v-for="item in failedItems" :key="item.copyId">
                  复本 {{ item.copyNo }}：{{ item.message }}
                </li>
              </ul>
            </div>

            <template v-else>
              <div class="text-muted small mb-2">
                《{{ book ? book.title : '' }}》{{ isBorrow ? '可借复本' : '借出中的复本' }}：
              </div>
              <div class="table-responsive borrow-table-wrap">
                <table class="table table-sm align-middle mb-0">
                  <thead>
                    <tr>
                      <th class="check-col">
                        <input
                          type="checkbox"
                          class="form-check-input"
                          aria-label="全选复本"
                          :checked="allSelected"
                          :indeterminate.prop="someSelected"
                          :disabled="single || saving || copies.length === 0"
                          @change="toggleAll" />
                      </th>
                      <th>复本编号</th>
                      <th>位置</th>
                      <th v-if="!isBorrow">当前借出人</th>
                      <th>备注</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="copy in copies" :key="copy.id">
                      <td>
                        <input
                          type="checkbox"
                          class="form-check-input"
                          :aria-label="`选择复本 ${copy.copyNo}`"
                          :value="copy.id"
                          :checked="isSelected(copy.id)"
                          :disabled="single || saving"
                          @change="toggleRow(copy.id, $event)" />
                      </td>
                      <td>{{ copy.copyNo }}</td>
                      <td>{{ copy.location || '-' }}</td>
                      <td v-if="!isBorrow">{{ copy.borrower || '-' }}</td>
                      <td>{{ copy.remark || '-' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="text-muted small mt-2">已选 {{ selected.length }} 个复本</div>

              <div class="mt-3">
                <label class="form-label" for="operator-input">{{ operatorLabel }} <span class="text-danger">*</span></label>
                <input
                  id="operator-input"
                  v-model="operator"
                  type="text"
                  class="form-control"
                  maxlength="50"
                  placeholder="1-50 字"
                  autocomplete="off"
                  :disabled="saving"
                  @input="formError = ''" />
              </div>
              <div class="mt-2">
                <label class="form-label" for="remark-input">备注</label>
                <input
                  id="remark-input"
                  v-model="remark"
                  type="text"
                  class="form-control"
                  maxlength="200"
                  placeholder="选填，≤200 字"
                  autocomplete="off"
                  :disabled="saving"
                  @input="formError = ''" />
              </div>
              <div v-if="displayError" class="text-danger small mt-2">{{ displayError }}</div>
            </template>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" :disabled="saving" @click="requestClose">
              {{ result ? '关闭' : '取消' }}
            </button>
            <button
              v-if="!result"
              type="button"
              class="btn btn-primary"
              :disabled="saving || copies.length === 0"
              @click="handleSubmit">
              {{ saving ? '提交中…' : `确定${actionVerb}` }}
            </button>
          </div>
        </div>
      </div>
    </div>
    <div class="modal-backdrop fade show"></div>
  </div>
</template>

<script>
import { validateCopyIds, validateOperator, validateRemark } from '../utils/bookValidation.mjs';

export default {
  name: 'BorrowReturnModal',
  props: {
    visible: { type: Boolean, default: false },
    mode: { type: String, default: 'borrow' },
    book: { type: Object, default: null },
    copies: { type: Array, default: () => [] },
    singleCopyId: { type: String, default: null },
    saving: { type: Boolean, default: false },
    error: { type: String, default: '' },
    result: { type: Object, default: null },
  },
  emits: ['close', 'submit'],
  data() {
    return {
      selected: [],
      operator: '',
      remark: '',
      formError: '',
    };
  },
  computed: {
    isBorrow() {
      return this.mode === 'borrow';
    },
    operatorLabel() {
      return this.isBorrow ? '借出人' : '还回人';
    },
    actionVerb() {
      return this.isBorrow ? '借出' : '还回';
    },
    single() {
      return Boolean(this.singleCopyId);
    },
    failedItems() {
      return (this.result && this.result.failed) || [];
    },
    allSelected() {
      return this.copies.length > 0 && this.selected.length === this.copies.length;
    },
    someSelected() {
      return this.selected.length > 0 && this.selected.length < this.copies.length;
    },
    displayError() {
      return this.formError || this.error;
    },
  },
  watch: {
    visible(value) {
      if (value) this.initForm();
    },
  },
  methods: {
    initForm() {
      this.selected = this.singleCopyId ? [this.singleCopyId] : [];
      this.operator = '';
      this.remark = '';
      this.formError = '';
    },
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    isSelected(id) {
      return this.selected.includes(id);
    },
    toggleRow(id, event) {
      if (this.single) return;
      if (event.target.checked) {
        if (!this.selected.includes(id)) this.selected.push(id);
      } else {
        this.selected = this.selected.filter((item) => item !== id);
      }
      this.formError = '';
    },
    toggleAll(event) {
      if (this.single) return;
      this.selected = event.target.checked ? this.copies.map((copy) => copy.id) : [];
      this.formError = '';
    },
    handleSubmit() {
      if (this.saving) return;
      this.formError = '';
      const idsError = validateCopyIds(this.selected, this.actionVerb);
      if (idsError) {
        this.formError = idsError;
        return;
      }
      const operatorError = validateOperator(this.operator, this.operatorLabel, true);
      if (operatorError) {
        this.formError = operatorError;
        return;
      }
      const remarkError = validateRemark(this.remark);
      if (remarkError) {
        this.formError = remarkError;
        return;
      }
      this.$emit('submit', {
        copyIds: [...this.selected],
        operator: this.operator.trim(),
        remark: this.remark.trim(),
      });
    },
  },
};
</script>

<style scoped>
.borrow-table-wrap {
  max-height: 260px;
  overflow-y: auto;
}
.check-col {
  width: 40px;
}
</style>
