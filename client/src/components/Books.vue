<template>
  <div class="book-page pb-5">
    <div class="container-fluid px-4 pt-4">
      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 class="h4 mb-1">书籍管理</h1>
          <div class="text-muted small">维护书籍信息，点击书名管理复本，按复本办理借出与还回</div>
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
                    <td>
                      <RouterLink class="link-title" :to="`/books/${book.id}`">{{ book.title }}</RouterLink>
                    </td>
                    <td>{{ book.isbn }}</td>
                    <td>{{ book.author }}</td>
                    <td>{{ book.publisher }}</td>
                    <td>{{ book.publishDate || '-' }}</td>
                    <td>
                      <span
                        class="status-badge"
                        :class="book.status === 'normal' ? 'status-normal' : 'status-disabled'">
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
                        :disabled="borrowDisabled(book) || copyLoading"
                        @click="openBorrow(book)">
                        借出
                      </button>
                      <button
                        type="button"
                        class="btn btn-link btn-sm p-0"
                        :disabled="returnDisabled(book) || copyLoading"
                        @click="openReturn(book)">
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

    <BorrowReturnModal
      :visible="borrowModal.visible"
      :mode="borrowModal.mode"
      :book="borrowModal.book"
      :copies="borrowModal.copies"
      :single-copy-id="borrowModal.singleCopyId"
      :saving="savingBorrow"
      :error="borrowModal.error"
      :result="borrowModal.result"
      @close="closeBorrow"
      @submit="handleBorrowSubmit" />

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
import { RouterLink } from 'vue-router';
import Alert from './Alert.vue';
import BookFormModal from './BookFormModal.vue';
import BorrowReturnModal from './BorrowReturnModal.vue';
import ConfirmModal from './ConfirmModal.vue';
import {
  listBooks,
  listCopies,
  createBook,
  updateBook,
  deleteBook,
  batchDeleteBooks,
  borrowCopies,
  returnCopies,
  extractError,
} from '../api/books';

export default {
  name: 'Books',
  components: {
    RouterLink,
    Alert,
    BookFormModal,
    BorrowReturnModal,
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
      copyLoading: false,
      savingForm: false,
      savingBorrow: false,
      savingConfirm: false,
      alert: { visible: false, message: '', variant: 'success' },
      formModal: { visible: false, mode: 'add', book: null, serverErrors: {}, serverMessage: '' },
      borrowModal: { visible: false, mode: 'borrow', book: null, copies: [], singleCopyId: null, result: null, error: '' },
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
      return this.formModal.visible || this.borrowModal.visible || this.confirmModal.visible;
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
      return book.status === 'disabled' || book.available <= 0;
    },
    returnDisabled(book) {
      return book.borrowed <= 0;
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
        this.showAlert(isAdd ? '新增成功，请在复本页添加复本' : '修改成功');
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
    openBorrow(book) {
      if (this.borrowDisabled(book)) return;
      this.openBorrowReturn('borrow', book);
    },
    openReturn(book) {
      if (this.returnDisabled(book)) return;
      this.openBorrowReturn('return', book);
    },
    openBorrowReturn(mode, book) {
      this.copyLoading = true;
      listCopies(book.id).then((response) => {
        const all = (response.data && response.data.copies) || [];
        const candidates = mode === 'borrow'
          ? all.filter((copy) => copy.status === 'normal' && !copy.borrower)
          : all.filter((copy) => Boolean(copy.borrower));
        if (candidates.length === 0) {
          this.showAlert(mode === 'borrow' ? '暂无可借复本' : '暂无借出中的复本', 'danger');
          return;
        }
        this.borrowModal = {
          visible: true,
          mode,
          book,
          copies: candidates,
          singleCopyId: null,
          result: null,
          error: '',
        };
      }).catch((error) => {
        this.showAlert(extractError(error), 'danger');
      }).finally(() => {
        this.copyLoading = false;
      });
    },
    closeBorrow() {
      if (!this.savingBorrow) this.borrowModal.visible = false;
    },
    handleBorrowSubmit(payload) {
      if (this.savingBorrow) return;
      this.savingBorrow = true;
      this.borrowModal.error = '';
      const isBorrow = this.borrowModal.mode === 'borrow';
      const book = this.borrowModal.book;
      const request = isBorrow
        ? borrowCopies(book.id, payload)
        : returnCopies(book.id, payload);
      request.then((response) => {
        const data = response.data || {};
        const failed = data.failed || [];
        if (failed.length === 0) {
          this.borrowModal.visible = false;
          this.showAlert(data.message || (isBorrow ? '借出完成' : '还回完成'));
        } else {
          this.borrowModal.result = data;
        }
        this.fetchBooks();
      }).catch((error) => {
        this.borrowModal.error = extractError(error);
        this.fetchBooks();
      }).finally(() => {
        this.savingBorrow = false;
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
.link-title {
  color: #0d6efd;
  text-decoration: none;
}
.link-title:hover {
  text-decoration: underline;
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
