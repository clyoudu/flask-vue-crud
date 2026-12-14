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
            <h5 class="modal-title">{{ isEdit ? '修改复本' : '新增复本' }}</h5>
            <button
              type="button"
              class="btn-close"
              aria-label="关闭"
              :disabled="saving"
              @click="requestClose">
            </button>
          </div>
          <div class="modal-body">
            <form novalidate @submit.prevent="handleSubmit">
              <div class="mb-3">
                <label class="form-label">复本编号</label>
                <input class="form-control" :value="copyNo" disabled />
                <div class="form-text">
                  书内自动编号（历史已用最大编号 +1，删除后不复用），不可编辑；位置末段须等于该编号。
                </div>
              </div>
              <div class="mb-3">
                <label class="form-label" for="copy-location">位置 <span class="text-danger">*</span></label>
                <input
                  id="copy-location"
                  v-model="form.location"
                  type="text"
                  class="form-control"
                  :class="{ 'is-invalid': errors.location }"
                  maxlength="32"
                  :placeholder="`F1-Z18-S2-L5-5-${copyNo}`"
                  autocomplete="off"
                  :disabled="saving"
                  @input="errors.location = ''" />
                <div v-if="errors.location" class="invalid-feedback d-block">{{ errors.location }}</div>
                <div v-else class="form-text">
                  形如 F1-Z18-S2-L5-5-{{ copyNo }}：1楼18区第2排第5层第5格，末段为复本编号。
                </div>
              </div>
              <div class="mb-3">
                <label class="form-label" for="copy-remark">备注</label>
                <textarea
                  id="copy-remark"
                  v-model="form.remark"
                  class="form-control"
                  :class="{ 'is-invalid': errors.remark }"
                  maxlength="200"
                  rows="2"
                  placeholder="如：封面破损、缺页（选填，≤200 字）"
                  :disabled="saving"
                  @input="errors.remark = ''"></textarea>
                <div v-if="errors.remark" class="invalid-feedback d-block">{{ errors.remark }}</div>
              </div>
              <div class="mb-3">
                <label class="form-label" for="copy-operator">操作人</label>
                <input
                  id="copy-operator"
                  v-model="form.operator"
                  type="text"
                  class="form-control"
                  :class="{ 'is-invalid': errors.operator }"
                  maxlength="50"
                  placeholder="选填，1-50 字"
                  autocomplete="off"
                  :disabled="saving"
                  @input="errors.operator = ''" />
                <div v-if="errors.operator" class="invalid-feedback d-block">{{ errors.operator }}</div>
              </div>
              <div v-if="serverMessage" class="alert alert-danger py-2 px-3 small mb-0">{{ serverMessage }}</div>
            </form>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" :disabled="saving" @click="requestClose">取消</button>
            <button type="button" class="btn btn-primary" :disabled="saving" @click="handleSubmit">
              {{ saving ? '提交中…' : '确定' }}
            </button>
          </div>
        </div>
      </div>
    </div>
    <div class="modal-backdrop fade show"></div>
  </div>
</template>

<script>
import { normalizeLocation, validateLocation, validateOperator, validateRemark } from '../utils/bookValidation.mjs';

export default {
  name: 'CopyFormModal',
  props: {
    visible: { type: Boolean, default: false },
    mode: { type: String, default: 'add' },
    copy: { type: Object, default: null },
    nextCopyNo: { type: Number, default: 1 },
    saving: { type: Boolean, default: false },
    serverErrors: { type: Object, default: () => ({}) },
    serverMessage: { type: String, default: '' },
  },
  emits: ['close', 'submit'],
  data() {
    return {
      form: { location: '', remark: '', operator: '' },
      errors: {},
    };
  },
  computed: {
    isEdit() {
      return this.mode === 'edit';
    },
    copyNo() {
      return this.isEdit && this.copy ? this.copy.copyNo : this.nextCopyNo;
    },
  },
  watch: {
    visible(value) {
      if (value) this.initForm();
    },
    serverErrors(value) {
      this.errors = { ...(value || {}) };
    },
  },
  methods: {
    initForm() {
      this.errors = {};
      if (this.isEdit && this.copy) {
        this.form = {
          location: this.copy.location || '',
          remark: this.copy.remark || '',
          operator: '',
        };
      } else {
        this.form = { location: '', remark: '', operator: '' };
      }
    },
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    validateAll() {
      const errors = {
        location: validateLocation(this.form.location, this.copyNo),
        remark: validateRemark(this.form.remark),
        operator: validateOperator(this.form.operator, '操作人', false),
      };
      this.errors = errors;
      return !errors.location && !errors.remark && !errors.operator;
    },
    handleSubmit() {
      if (this.saving) return;
      if (!this.validateAll()) return;
      this.$emit('submit', {
        location: normalizeLocation(this.form.location),
        remark: this.form.remark.trim(),
        operator: this.form.operator.trim(),
      });
    },
  },
};
</script>
