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
            <h5 class="modal-title">{{ isEdit ? '修改图书' : '新增图书' }}</h5>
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
              <div class="row g-3">
                <div class="col-12">
                  <label class="form-label" for="book-title">书名 <span class="text-danger">*</span></label>
                  <input
                    id="book-title"
                    v-model="form.title"
                    type="text"
                    class="form-control"
                    :class="{ 'is-invalid': errors.title }"
                    maxlength="50"
                    placeholder="长度 1-50"
                    autocomplete="off"
                    @blur="validateField('title')"
                    @input="errors.title = ''" />
                  <div v-if="errors.title" class="invalid-feedback d-block">{{ errors.title }}</div>
                </div>
                <div class="col-12">
                  <label class="form-label" for="book-isbn">ISBN <span class="text-danger">*</span></label>
                  <input
                    id="book-isbn"
                    v-model="form.isbn"
                    type="text"
                    class="form-control"
                    :class="{ 'is-invalid': errors.isbn }"
                    maxlength="20"
                    placeholder="ISBN-10 或 ISBN-13，支持连字符"
                    autocomplete="off"
                    :disabled="isEdit"
                    @blur="validateField('isbn')"
                    @input="errors.isbn = ''" />
                  <div v-if="errors.isbn" class="invalid-feedback d-block">{{ errors.isbn }}</div>
                  <div v-else-if="isEdit" class="form-text">ISBN 创建后不可修改</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-author">作者 <span class="text-danger">*</span></label>
                  <input
                    id="book-author"
                    v-model="form.author"
                    type="text"
                    class="form-control"
                    :class="{ 'is-invalid': errors.author }"
                    maxlength="50"
                    placeholder="长度 1-50"
                    autocomplete="off"
                    @blur="validateField('author')"
                    @input="errors.author = ''" />
                  <div v-if="errors.author" class="invalid-feedback d-block">{{ errors.author }}</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-publisher">出版社 <span class="text-danger">*</span></label>
                  <input
                    id="book-publisher"
                    v-model="form.publisher"
                    type="text"
                    class="form-control"
                    :class="{ 'is-invalid': errors.publisher }"
                    maxlength="50"
                    placeholder="长度 1-50"
                    autocomplete="off"
                    @blur="validateField('publisher')"
                    @input="errors.publisher = ''" />
                  <div v-if="errors.publisher" class="invalid-feedback d-block">{{ errors.publisher }}</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-publish-date">出版时间</label>
                  <input
                    id="book-publish-date"
                    v-model="form.publishDate"
                    type="date"
                    class="form-control"
                    :class="{ 'is-invalid': errors.publishDate }"
                    @blur="validateField('publishDate')"
                    @input="errors.publishDate = ''" />
                  <div v-if="errors.publishDate" class="invalid-feedback d-block">{{ errors.publishDate }}</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-status">状态 <span class="text-danger">*</span></label>
                  <select
                    id="book-status"
                    v-model="form.status"
                    class="form-select"
                    :class="{ 'is-invalid': errors.status }"
                    @change="errors.status = ''">
                    <option value="normal">正常</option>
                    <option value="disabled">禁用</option>
                  </select>
                  <div v-if="errors.status" class="invalid-feedback d-block">{{ errors.status }}</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-total">总数 <span class="text-danger">*</span></label>
                  <input
                    id="book-total"
                    v-model="form.total"
                    type="number"
                    min="1"
                    step="1"
                    class="form-control"
                    :class="{ 'is-invalid': errors.total }"
                    @input="onTotalInput"
                    @blur="validateField('total')" />
                  <div v-if="errors.total" class="invalid-feedback d-block">{{ errors.total }}</div>
                </div>
                <div class="col-12 col-md-6">
                  <label class="form-label" for="book-available">在库数 <span class="text-danger">*</span></label>
                  <input
                    id="book-available"
                    v-model="form.available"
                    type="number"
                    min="0"
                    step="1"
                    class="form-control"
                    :class="{ 'is-invalid': errors.available }"
                    @input="errors.available = ''"
                    @blur="validateField('available')" />
                  <div v-if="errors.available" class="invalid-feedback d-block">{{ errors.available }}</div>
                </div>
              </div>
              <div v-if="isEdit" class="form-text mt-3">
                已借出 {{ lent }} 本，总数不能小于该数量；ISBN 不可修改。
              </div>
              <div v-if="generalError" class="alert alert-danger py-2 px-3 small mt-3 mb-0">{{ generalError }}</div>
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
import { normalizeIsbn, validateBookField } from '../utils/bookValidation.mjs';

const EMPTY_FORM = {
  title: '',
  isbn: '',
  author: '',
  publisher: '',
  publishDate: '',
  status: 'normal',
  total: '1',
  available: '1',
};

export default {
  name: 'BookFormModal',
  props: {
    visible: { type: Boolean, default: false },
    mode: { type: String, default: 'add' },
    book: { type: Object, default: null },
    saving: { type: Boolean, default: false },
    serverErrors: { type: Object, default: () => ({}) },
    serverMessage: { type: String, default: '' },
    existingIsbns: { type: Array, default: () => [] },
  },
  emits: ['close', 'submit'],
  data() {
    return {
      form: { ...EMPTY_FORM },
      errors: {},
      generalError: '',
    };
  },
  computed: {
    isEdit() {
      return this.mode === 'edit';
    },
    lent() {
      return this.book ? this.book.total - this.book.available : 0;
    },
  },
  watch: {
    visible(value) {
      if (value) this.initForm();
    },
    serverErrors(value) {
      this.errors = { ...(value || {}) };
    },
    serverMessage(value) {
      this.generalError = value || '';
    },
  },
  methods: {
    initForm() {
      this.errors = {};
      this.generalError = '';
      if (this.isEdit && this.book) {
        this.form = {
          title: this.book.title || '',
          isbn: this.book.isbn || '',
          author: this.book.author || '',
          publisher: this.book.publisher || '',
          publishDate: this.book.publishDate || '',
          status: this.book.status || 'normal',
          total: String(this.book.total),
          available: String(this.book.available),
        };
      } else {
        this.form = { ...EMPTY_FORM };
      }
    },
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    onTotalInput() {
      const total = Number(this.form.total);
      const available = Number(this.form.available);
      if (Number.isInteger(total) && total >= 0 && Number.isInteger(available) && available > total) {
        this.form.available = String(total);
      }
      this.errors.total = '';
    },
    validateField(name) {
      const message = validateBookField(name, this.form, {
        isEdit: this.isEdit,
        lent: this.lent,
        existingIsbns: this.existingIsbns,
      });
      this.errors = { ...this.errors, [name]: message };
      return message;
    },
    validateAll() {
      const fields = ['title', 'author', 'publisher', 'publishDate', 'status', 'total', 'available'];
      if (!this.isEdit) fields.unshift('isbn');
      let valid = true;
      fields.forEach((field) => {
        if (this.validateField(field)) valid = false;
      });
      return valid;
    },
    handleSubmit() {
      if (this.saving) return;
      this.generalError = '';
      if (!this.validateAll()) return;
      const payload = {
        title: this.form.title.trim(),
        author: this.form.author.trim(),
        publisher: this.form.publisher.trim(),
        publishDate: this.form.publishDate || null,
        status: this.form.status,
        total: Number(this.form.total),
        available: Number(this.form.available),
      };
      if (!this.isEdit) payload.isbn = normalizeIsbn(this.form.isbn);
      this.$emit('submit', payload);
    },
  },
};
</script>
