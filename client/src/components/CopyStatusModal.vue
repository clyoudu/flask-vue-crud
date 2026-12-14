<template>
  <div v-if="visible">
    <div
      class="modal fade show d-block"
      tabindex="-1"
      role="dialog"
      aria-modal="true"
      @click.self="requestClose">
      <div class="modal-dialog" role="document">
        <div class="modal-content">
          <div class="modal-header">
            <h5 class="modal-title">{{ isDisable ? '禁用复本' : '启用复本' }}</h5>
            <button
              type="button"
              class="btn-close"
              aria-label="关闭"
              :disabled="saving"
              @click="requestClose">
            </button>
          </div>
          <div class="modal-body">
            <p class="text-muted small">
              复本 {{ copyNo }}（{{ location }}）{{ isDisable ? '将被禁用，禁用后不能借出与还回。' : '将恢复为正常状态，可再次借出。' }}
            </p>
            <div class="mb-3">
              <label class="form-label" for="status-operator">{{ operatorLabel }} <span class="text-danger">*</span></label>
              <input
                id="status-operator"
                v-model="operator"
                type="text"
                class="form-control"
                maxlength="50"
                placeholder="1-50 字"
                autocomplete="off"
                :disabled="saving"
                @input="formError = ''" />
            </div>
            <div v-if="isDisable" class="mb-3">
              <label class="form-label" for="status-reason">禁用原因 <span class="text-danger">*</span></label>
              <input
                id="status-reason"
                v-model="reason"
                type="text"
                class="form-control"
                maxlength="50"
                placeholder="如：封面破损、丢失（1-50 字）"
                autocomplete="off"
                :disabled="saving"
                @input="formError = ''" />
            </div>
            <div v-if="displayError" class="text-danger small">{{ displayError }}</div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" :disabled="saving" @click="requestClose">取消</button>
            <button
              type="button"
              class="btn"
              :class="isDisable ? 'btn-danger' : 'btn-primary'"
              :disabled="saving"
              @click="handleSubmit">
              {{ saving ? '提交中…' : `确定${isDisable ? '禁用' : '启用'}` }}
            </button>
          </div>
        </div>
      </div>
    </div>
    <div class="modal-backdrop fade show"></div>
  </div>
</template>

<script>
import { validateOperator } from '../utils/bookValidation.mjs';

export default {
  name: 'CopyStatusModal',
  props: {
    visible: { type: Boolean, default: false },
    mode: { type: String, default: 'disable' },
    copy: { type: Object, default: null },
    saving: { type: Boolean, default: false },
    error: { type: String, default: '' },
  },
  emits: ['close', 'submit'],
  data() {
    return {
      operator: '',
      reason: '',
      formError: '',
    };
  },
  computed: {
    isDisable() {
      return this.mode === 'disable';
    },
    operatorLabel() {
      return this.isDisable ? '禁用人' : '启用人';
    },
    copyNo() {
      return this.copy ? this.copy.copyNo : '';
    },
    location() {
      return this.copy && this.copy.location ? this.copy.location : '-';
    },
    displayError() {
      return this.formError || this.error;
    },
  },
  watch: {
    visible(value) {
      if (value) {
        this.operator = '';
        this.reason = '';
        this.formError = '';
      }
    },
  },
  methods: {
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    handleSubmit() {
      if (this.saving) return;
      this.formError = '';
      const operatorError = validateOperator(this.operator, this.operatorLabel, true);
      if (operatorError) {
        this.formError = operatorError;
        return;
      }
      if (this.isDisable) {
        const reason = this.reason.trim();
        if (!reason) {
          this.formError = '请输入禁用原因';
          return;
        }
        if (Array.from(reason).length > 50) {
          this.formError = '禁用原因长度需为 1-50';
          return;
        }
        this.$emit('submit', { operator: this.operator.trim(), reason });
        return;
      }
      this.$emit('submit', { operator: this.operator.trim() });
    },
  },
};
</script>
