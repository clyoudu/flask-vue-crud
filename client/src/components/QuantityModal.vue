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
            <h5 class="modal-title">{{ isBorrow ? '借出图书' : '还回图书' }}</h5>
            <button
              type="button"
              class="btn-close"
              aria-label="关闭"
              :disabled="saving"
              @click="requestClose">
            </button>
          </div>
          <div class="modal-body">
            <p class="text-muted small">{{ infoText }}</p>
            <label class="form-label" for="quantity-input">{{ isBorrow ? '借出数量' : '还回数量' }}</label>
            <input
              id="quantity-input"
              v-model="quantity"
              type="number"
              min="1"
              step="1"
              class="form-control"
              :class="{ 'is-invalid': displayError }"
              :max="limit"
              @input="localError = ''"
              @keyup.enter="handleSubmit" />
            <div v-if="displayError" class="invalid-feedback d-block">{{ displayError }}</div>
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
import { validateQuantity } from '../utils/bookValidation.mjs';

export default {
  name: 'QuantityModal',
  props: {
    visible: { type: Boolean, default: false },
    mode: { type: String, default: 'borrow' },
    book: { type: Object, default: null },
    saving: { type: Boolean, default: false },
    error: { type: String, default: '' },
  },
  emits: ['close', 'submit'],
  data() {
    return {
      quantity: '1',
      localError: '',
    };
  },
  computed: {
    isBorrow() {
      return this.mode === 'borrow';
    },
    limit() {
      if (!this.book) return 0;
      return this.isBorrow ? this.book.available : this.book.total - this.book.available;
    },
    displayError() {
      return this.localError || this.error;
    },
    infoText() {
      if (!this.book) return '';
      if (this.isBorrow) {
        return `《${this.book.title}》 ${this.book.isbn}，当前在库 ${this.book.available} 本，最多可借 ${this.book.available} 本。`;
      }
      const lent = this.book.total - this.book.available;
      return `《${this.book.title}》 ${this.book.isbn}，已借出 ${lent} 本，最多可还 ${lent} 本。`;
    },
  },
  watch: {
    visible(value) {
      if (value) {
        this.quantity = '1';
        this.localError = '';
      }
    },
  },
  methods: {
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    handleSubmit() {
      if (this.saving) return;
      const message = validateQuantity(this.mode, this.quantity, this.book);
      if (message) {
        this.localError = message;
        return;
      }
      this.localError = '';
      this.$emit('submit', Number(this.quantity));
    },
  },
};
</script>
