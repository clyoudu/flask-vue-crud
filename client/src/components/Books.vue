<template>
  <div class="book-page pb-5">
    <div class="container-fluid px-4 pt-4">
      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 class="h4 mb-1">书籍管理</h1>
          <div class="text-muted small">维护书籍信息，管理借出与还回</div>
        </div>
        <button type="button" class="btn btn-primary" @click="openAdd">新增图书</button>
      </div>

      <div class="card mb-3">
        <div class="card-body">
          <div class="row g-3 align-items-end">
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="filter-title">书名</label>
              <input
                id="filter-title"
                v-model="filters.title"
                type="text"
                class="form-control form-control-sm"
                placeholder="请输入书名"
                autocomplete="off"
                @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="filter-isbn">ISBN</label>
              <input
                id="filter-isbn"
                v-model="filters.isbn"
                type="text"
                class="form-control form-control-sm"
                placeholder="请输入 ISBN"
                autocomplete="off"
                @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="filter-status">状态</label>
              <select id="filter-status" v-model="filters.status" class="form-select form-select-sm">
                <option value="">全部</option>
                <option value="normal">正常</option>
                <option value="disabled">禁用</option>
              </select>
            </div>
            <div class="col-12 col-md-6 col-xl-4">
              <label class="form-label small text-muted mb-1">出版时间</label>
              <div class="d-flex align-items-center gap-2">
                <input
                  v-model="filters.publishDateFrom"
                  type="date"
                  class="form-control form-control-sm"
                  aria-label="出版时间起始" />
                <span class="text-muted small">至</span>
                <input
                  v-model="filters.publishDateTo"
                  type="date"
                  class="form-control form-control-sm"
                  aria-label="出版时间结束" />
              </div>
            </div>
            <div class="col-12 col-xl-2 d-flex gap-2">
              <button type="button" class="btn btn-primary btn-sm flex-fill" :disabled="loading" @click="search">
                搜索
              </button>
              <button type="button" class="btn btn-outline-secondary btn-sm flex-fill" :disabled="loading" @click="reset">
                重置
              </button>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-body">
          <div class="d-flex align-items-center justify-content-between mb-2">
            <div class="d-flex align-items-center gap-2">
              <button
                type="button"
                class="btn btn-danger btn-sm"
                :disabled="selectedIds.length === 0"
                @click="requestBatchDelete">
                批量删除
              </button>
              <span class="text-muted small">已选 {{ selectedIds.length }} 项</span>
            </div>
          </div>
          <div class="table-responsive">
            <table class="table table-hover align-middle book-table mb-0">
              <thead>
                <tr>
                  <th class="check-col">
                    <input
                      type="checkbox"
                      class="form-check-input"
                      aria-label="全选"
                      :checked="allSelected"
                      :indeterminate.prop="someSelected"
                      :disabled="books.length === 0 || loading"
                      @change="toggleAll" />
                  </th>
                  <th>书名</th>
                  <th>ISBN</th>
                  <th>作者</th>
                  <th>出版社</th>
                  <th>出版时间</th>
                  <th>状态</th>
                  <th>总数</th>
                  <th>在库数</th>
                  <th class="text-nowrap">操作</th>
                </tr>
              </thead>
              <tbody>
                <template v-if="loading">
                  <tr>
                    <td colspan="10" class="text-center text-muted py-4">加载中…</td>
                  </tr>
                </template>
                <template v-else-if="books.length === 0">
                  <tr>
                    <td colspan="10" class="text-center text-muted py-4">暂无数据</td>
                  </tr>
                </template>
                <template v-else>
                  <tr v-for="book in books" :key="book.id">
                  <td>
                    <input
                      type="checkbox"
                      class="form-check-input"
                      :aria-label="`选择 ${book.title}`"
                      :checked="isSelected(book.id)"
                      @change="toggleRow(book.id, $event)" />
                  </td>
                  <td>{{ book.title }}</td>
                  <td>{{ book.isbn }}</td>
                  <td>{{ book.author }}</td>
                  <td>{{ book.publisher }}</td>
                  <td>{{ book.publishDate || '-' }}</td>
                  <td>
                    <span
                      class="badge-status"
                      :class="book.status === 'normal' ? 'badge-status-normal' : 'badge-status-disabled'">
                      {{ book.status === 'normal' ? '正常' : '禁用' }}
                    </span>
                  </td>
                  <td>{{ book.total }}</td>
                  <td>{{ book.available }}</td>
                  <td class="text-nowrap">
                    <button type="button" class="btn btn-link btn-sm p-0 me-2" @click="openEdit(book)">修改</button>
                    <button type="button" class="btn btn-link btn-sm p-0 me-2 text-danger" @click="requestDelete(book)">删除</button>
                    <button
                      type="button"
                      class="btn btn-link btn-sm p-0 me-2"
                      :disabled="borrowDisabled(book)"
                      @click="openQuantity('borrow', book)">
                      借出
                    </button>
                    <button
                      type="button"
                      class="btn btn-link btn-sm p-0"
                      :disabled="returnDisabled(book)"
                      @click="openQuantity('return', book)">
                      还回
                    </button>
                  </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <div class="text-muted small pt-2">共 {{ books.length }} 条</div>
        </div>
      </div>
    </div>

    <BookFormModal
      :visible="formModal.visible"
      :mode="formModal.mode"
      :book="formModal.book"
      :saving="savingForm"
      :server-errors="formModal.serverErrors"
      :server-message="formModal.serverMessage"
      :existing-isbns="existingIsbns"
      @close="closeForm"
      @submit="handleFormSubmit" />

    <QuantityModal
      :visible="quantityModal.visible"
      :mode="quantityModal.mode"
      :book="quantityModal.book"
      :saving="savingQuantity"
      :error="quantityModal.error"
      @close="closeQuantity"
      @submit="handleQuantitySubmit" />

    <ConfirmModal
      :visible="confirmModal.visible"
      :title="confirmModal.title"
      :lines="confirmModal.lines"
      :saving="savingConfirm"
      @close="closeConfirm"
      @confirm="runConfirm" />

    <div v-if="alert.visible" class="toast-wrap">
      <Alert :message="alert.message" :variant="alert.variant" />
    </div>
  </div>
</template>

<script>
import Alert from './Alert.vue';
import BookFormModal from './BookFormModal.vue';
import QuantityModal from './QuantityModal.vue';
import ConfirmModal from './ConfirmModal.vue';
import {
  listBooks,
  createBook,
  updateBook,
  deleteBook,
  batchDeleteBooks,
  borrowBook,
  returnBook,
  extractError,
} from '../api/books';

export default {
  name: 'Books',
  components: {
    Alert,
    BookFormModal,
    QuantityModal,
    ConfirmModal,
  },
  data() {
    return {
      books: [],
      filters: {
        title: '',
        isbn: '',
        status: '',
        publishDateFrom: '',
        publishDateTo: '',
      },
      selectedIds: [],
      loading: false,
      savingForm: false,
      savingQuantity: false,
      savingConfirm: false,
      alert: { visible: false, message: '', variant: 'success' },
      formModal: { visible: false, mode: 'add', book: null, serverErrors: {}, serverMessage: '' },
      quantityModal: { visible: false, mode: 'borrow', book: null, error: '' },
      confirmModal: { visible: false, title: '', lines: [], action: null },
      alertTimer: null,
    };
  },
  computed: {
    existingIsbns() {
      return this.books.map((book) => book.isbn);
    },
    allSelected() {
      return this.books.length > 0 && this.books.every((book) => this.selectedIds.includes(book.id));
    },
    someSelected() {
      const count = this.books.filter((book) => this.selectedIds.includes(book.id)).length;
      return count > 0 && count < this.books.length;
    },
    anyModalVisible() {
      return this.formModal.visible || this.quantityModal.visible || this.confirmModal.visible;
    },
  },
  watch: {
    anyModalVisible(value) {
      const body = document.body;
      if (value) body.classList.add('modal-open');
      else body.classList.remove('modal-open');
    },
  },
  mounted() {
    this.fetchBooks();
  },
  beforeUnmount() {
    clearTimeout(this.alertTimer);
    document.body.classList.remove('modal-open');
  },
  methods: {
    showAlert(message, variant = 'success') {
      this.alert = { visible: true, message, variant };
      clearTimeout(this.alertTimer);
      this.alertTimer = setTimeout(() => {
        this.alert.visible = false;
      }, 3000);
    },
    fetchBooks() {
      this.loading = true;
      return listBooks(this.filters)
        .then((response) => {
          this.books = response.data.books || [];
        })
        .catch((error) => {
          this.books = [];
          this.showAlert(extractError(error), 'danger');
        })
        .finally(() => {
          this.loading = false;
        });
    },
    search() {
      this.selectedIds = [];
      this.fetchBooks();
    },
    reset() {
      this.filters = {
        title: '',
        isbn: '',
        status: '',
        publishDateFrom: '',
        publishDateTo: '',
      };
      this.selectedIds = [];
      this.fetchBooks();
    },
    afterMutation() {
      this.selectedIds = [];
      this.fetchBooks();
    },
    isSelected(id) {
      return this.selectedIds.includes(id);
    },
    toggleRow(id, event) {
      if (event.target.checked) {
        if (!this.selectedIds.includes(id)) this.selectedIds.push(id);
      } else {
        this.selectedIds = this.selectedIds.filter((item) => item !== id);
      }
    },
    toggleAll(event) {
      this.selectedIds = event.target.checked ? this.books.map((book) => book.id) : [];
    },
    borrowDisabled(book) {
      return book.available <= 0 || book.status === 'disabled';
    },
    returnDisabled(book) {
      return book.available >= book.total;
    },
    openAdd() {
      this.formModal = { visible: true, mode: 'add', book: null, serverErrors: {}, serverMessage: '' };
    },
    openEdit(book) {
      this.formModal = { visible: true, mode: 'edit', book, serverErrors: {}, serverMessage: '' };
    },
    closeForm() {
      if (!this.savingForm) this.formModal.visible = false;
    },
    handleFormSubmit(payload) {
      this.savingForm = true;
      this.formModal.serverErrors = {};
      this.formModal.serverMessage = '';
      const isAdd = this.formModal.mode === 'add';
      const request = isAdd
        ? createBook(payload)
        : updateBook(this.formModal.book.id, payload);
      request.then(() => {
        this.formModal.visible = false;
        this.showAlert(isAdd ? '新增成功' : '修改成功');
        this.afterMutation();
      }).catch((error) => {
        const data = error && error.response && error.response.data;
        this.formModal.serverErrors = (data && data.errors) || {};
        this.formModal.serverMessage = extractError(error);
      }).finally(() => {
        this.savingForm = false;
      });
    },
    requestDelete(book) {
      this.confirmModal = {
        visible: true,
        title: '删除确认',
        lines: [`确定要删除${book.title}(${book.isbn})吗？`],
        action: () => this.performDelete(book.id),
      };
    },
    performDelete(id) {
      this.savingConfirm = true;
      deleteBook(id).then(() => {
        this.confirmModal.visible = false;
        this.showAlert('删除成功');
        this.afterMutation();
      }).catch((error) => {
        this.confirmModal.visible = false;
        this.showAlert(extractError(error), 'danger');
        this.afterMutation();
      }).finally(() => {
        this.savingConfirm = false;
      });
    },
    requestBatchDelete() {
      const ids = [...this.selectedIds];
      if (ids.length === 0) return;
      const lines = ['确定要批量删除这些图书吗？'];
      this.books
        .filter((book) => ids.includes(book.id))
        .forEach((book) => lines.push(`${book.title}(${book.isbn})`));
      this.confirmModal = {
        visible: true,
        title: '批量删除确认',
        lines,
        action: () => this.performBatchDelete(ids),
      };
    },
    performBatchDelete(ids) {
      this.savingConfirm = true;
      batchDeleteBooks(ids).then((response) => {
        const deleted = response.data.deleted || [];
        const failed = response.data.failed || [];
        this.confirmModal.visible = false;
        if (failed.length === 0) {
          this.showAlert(`批量删除成功（${deleted.length} 本）`);
        } else {
          this.showAlert(
            response.data.message || `批量删除完成：成功 ${deleted.length} 本，失败 ${failed.length} 本`,
            'danger',
          );
        }
        this.afterMutation();
      }).catch((error) => {
        this.confirmModal.visible = false;
        this.showAlert(extractError(error), 'danger');
        this.afterMutation();
      }).finally(() => {
        this.savingConfirm = false;
      });
    },
    closeConfirm() {
      if (!this.savingConfirm) this.confirmModal.visible = false;
    },
    runConfirm() {
      if (this.confirmModal.action) this.confirmModal.action();
    },
    openQuantity(mode, book) {
      this.quantityModal = { visible: true, mode, book, error: '' };
    },
    closeQuantity() {
      if (!this.savingQuantity) this.quantityModal.visible = false;
    },
    handleQuantitySubmit(quantity) {
      this.savingQuantity = true;
      this.quantityModal.error = '';
      const current = this.quantityModal.book;
      const isBorrow = this.quantityModal.mode === 'borrow';
      const request = isBorrow ? borrowBook(current.id, quantity) : returnBook(current.id, quantity);
      request.then(() => {
        this.quantityModal.visible = false;
        this.showAlert(isBorrow ? '借出成功' : '还回成功');
        this.afterMutation();
      }).catch((error) => {
        this.quantityModal.error = extractError(error);
        this.fetchBooks().then(() => {
          const refreshed = this.books.find((book) => book.id === current.id);
          if (refreshed) this.quantityModal.book = refreshed;
          else this.quantityModal.visible = false;
        });
      }).finally(() => {
        this.savingQuantity = false;
      });
    },
  },
};
</script>

<style scoped>
.book-page {
  background: #f4f6f5;
  min-height: calc(100vh - 56px);
}
.book-table {
  min-width: 980px;
}
.check-col {
  width: 40px;
}
.badge-status {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 10px;
  font-size: 12px;
  line-height: 18px;
}
.badge-status-normal {
  background: #e3f4ec;
  color: #1d7554;
}
.badge-status-disabled {
  background: #eceeed;
  color: #6d7a76;
}
.toast-wrap {
  position: fixed;
  top: 18px;
  right: 18px;
  z-index: 1080;
  max-width: 360px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.15);
}
</style>
