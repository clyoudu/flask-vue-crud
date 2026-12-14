<template>
  <div class="copies-page pb-5">
    <div class="container-fluid px-4 pt-4">
      <RouterLink class="back-link" to="/">← 返回书籍列表</RouterLink>

      <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mt-2 mb-3">
        <div>
          <h1 class="h4 mb-1">{{ book ? `《${book.title}》复本管理` : '复本管理' }}</h1>
          <div class="text-muted small">维护复本位置与状态，办理借出、还回与禁用</div>
        </div>
        <button type="button" class="btn btn-primary" :disabled="!book" @click="openAddCopy">新增复本</button>
      </div>

      <div v-if="loadError" class="alert alert-danger d-flex justify-content-between align-items-center">
        <span>{{ loadError }}</span>
        <RouterLink class="btn btn-sm btn-outline-secondary" to="/">返回书籍列表</RouterLink>
      </div>

      <template v-if="book">
        <div class="card mb-3">
          <div class="card-body py-2 d-flex flex-wrap gap-3 small book-meta">
            <span>ISBN：<b>{{ book.isbn }}</b></span>
            <span>作者：<b>{{ book.author }}</b></span>
            <span>出版社：<b>{{ book.publisher }}</b></span>
            <span>出版时间：<b>{{ book.publishDate || '-' }}</b></span>
            <span>
              书籍状态：
              <span class="status-badge" :class="book.status === 'normal' ? 'status-normal' : 'status-disabled'">
                {{ book.status === 'normal' ? '正常' : '禁用' }}
              </span>
            </span>
          </div>
        </div>

        <div class="row g-2 mb-3">
          <div class="col-6 col-md-3">
            <div class="stat-card"><div class="num">{{ stats.total }}</div><div class="lbl">复本总数</div></div>
          </div>
          <div class="col-6 col-md-3">
            <div class="stat-card"><div class="num">{{ stats.available }}</div><div class="lbl">在库</div></div>
          </div>
          <div class="col-6 col-md-3">
            <div class="stat-card"><div class="num">{{ stats.borrowed }}</div><div class="lbl">借出中</div></div>
          </div>
          <div class="col-6 col-md-3">
            <div class="stat-card"><div class="num">{{ stats.disabled }}</div><div class="lbl">禁用</div></div>
          </div>
        </div>

        <div class="card">
          <div class="card-body">
            <div class="table-responsive">
              <table class="table table-hover align-middle copies-table mb-0">
                <thead>
                  <tr>
                    <th>复本编号</th>
                    <th>位置</th>
                    <th>状态</th>
                    <th>备注</th>
                    <th class="text-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-if="loading">
                    <td colspan="5" class="text-center text-muted py-4">加载中…</td>
                  </tr>
                  <tr v-else-if="copies.length === 0">
                    <td colspan="5" class="text-center text-muted py-4">暂无复本，请点击右上角新增复本</td>
                  </tr>
                  <tr v-for="copy in copies" :key="copy.id">
                    <td>{{ copy.copyNo }}</td>
                    <td>{{ copy.location || '-' }}</td>
                    <td>
                      <span class="status-badge" :class="copy.status === 'normal' ? 'status-normal' : 'status-disabled'">
                        {{ copy.status === 'normal' ? '正常' : '禁用' }}
                      </span>
                      <span v-if="copy.borrower" class="status-badge status-borrowed ms-1">借出中</span>
                      <span v-else class="status-badge status-instock ms-1">在库</span>
                      <span v-if="copy.borrower" class="text-muted small ms-1">{{ copy.borrower }}</span>
                    </td>
                    <td>{{ copy.remark || '-' }}</td>
                    <td class="text-nowrap">
                      <button
                        type="button"
                        class="btn btn-link btn-sm p-0 me-2"
                        :disabled="borrowDisabled(copy)"
                        @click="openBorrow(copy)">
                        借出
                      </button>
                      <button
                        type="button"
                        class="btn btn-link btn-sm p-0 me-2"
                        :disabled="returnDisabled(copy)"
                        @click="openReturn(copy)">
                        还回
                      </button>
                      <button
                        v-if="copy.status === 'disabled'"
                        type="button"
                        class="btn btn-link btn-sm p-0 me-2"
                        @click="openEnable(copy)">
                        启用
                      </button>
                      <button
                        v-else
                        type="button"
                        class="btn btn-link btn-sm p-0 me-2"
                        :disabled="disableDisabled(copy)"
                        @click="openDisable(copy)">
                        禁用
                      </button>
                      <button type="button" class="btn btn-link btn-sm p-0 me-2" @click="openEditCopy(copy)">修改</button>
                      <button
                        type="button"
                        class="btn btn-link btn-sm p-0 me-2 text-danger"
                        :disabled="deleteDisabled(copy)"
                        @click="requestDeleteCopy(copy)">
                        删除
                      </button>
                      <button type="button" class="btn btn-link btn-sm p-0" @click="openFlows(copy)">流水</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="text-muted small pt-2">共 {{ copies.length }} 条</div>
          </div>
        </div>
      </template>

      <CopyFormModal
        :visible="copyFormModal.visible"
        :mode="copyFormModal.mode"
        :copy="copyFormModal.copy"
        :next-copy-no="nextCopyNo"
        :saving="savingCopyForm"
        :server-errors="copyFormModal.serverErrors"
        :server-message="copyFormModal.serverMessage"
        @close="closeCopyForm"
        @submit="submitCopyForm" />

      <CopyStatusModal
        :visible="statusModal.visible"
        :mode="statusModal.mode"
        :copy="statusModal.copy"
        :saving="savingStatus"
        :error="statusModal.error"
        @close="closeStatus"
        @submit="submitStatus" />

      <BorrowReturnModal
        :visible="borrowModal.visible"
        :mode="borrowModal.mode"
        :book="book"
        :copies="borrowModal.copies"
        :single-copy-id="borrowModal.singleCopyId"
        :saving="savingBorrow"
        :error="borrowModal.error"
        :result="borrowModal.result"
        @close="closeBorrow"
        @submit="submitBorrow" />

      <CopyFlowModal
        :visible="flowModal.visible"
        :copy="flowModal.copy"
        :flows="flowModal.flows"
        :page="flowModal.page"
        :total="flowModal.total"
        :total-pages="flowModal.totalPages"
        :loading="flowModal.loading"
        :error="flowModal.error"
        @close="closeFlows"
        @page-change="loadCopyFlows" />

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
  </div>
</template>

<script>
import { RouterLink } from 'vue-router';
import Alert from './Alert.vue';
import ConfirmModal from './ConfirmModal.vue';
import CopyFormModal from './CopyFormModal.vue';
import CopyStatusModal from './CopyStatusModal.vue';
import CopyFlowModal from './CopyFlowModal.vue';
import BorrowReturnModal from './BorrowReturnModal.vue';
import {
  listCopies,
  createCopy,
  updateCopy,
  deleteCopy,
  borrowCopies,
  returnCopies,
  disableCopy,
  enableCopy,
  listCopyFlows,
  extractError,
} from '../api/books';

export default {
  name: 'BookCopies',
  components: {
    RouterLink,
    Alert,
    ConfirmModal,
    CopyFormModal,
    CopyStatusModal,
    CopyFlowModal,
    BorrowReturnModal,
  },
  props: {
    id: { type: String, default: '' },
  },
  data() {
    return {
      book: null,
      copies: [],
      stats: { total: 0, available: 0, borrowed: 0, disabled: 0 },
      nextCopyNo: 1,
      loading: false,
      loadError: '',
      savingCopyForm: false,
      savingStatus: false,
      savingBorrow: false,
      savingConfirm: false,
      alert: { visible: false, message: '', variant: 'success' },
      copyFormModal: { visible: false, mode: 'add', copy: null, serverErrors: {}, serverMessage: '' },
      statusModal: { visible: false, mode: 'disable', copy: null, error: '' },
      borrowModal: { visible: false, mode: 'borrow', copies: [], singleCopyId: null, result: null, error: '' },
      flowModal: { visible: false, copy: null, flows: [], page: 1, total: 0, totalPages: 1, loading: false, error: '' },
      confirmModal: { visible: false, title: '', lines: [], action: null },
      alertTimer: null,
    };
  },
  computed: {
    bookId() {
      return this.id || this.$route.params.id;
    },
    anyModalVisible() {
      return this.copyFormModal.visible
        || this.statusModal.visible
        || this.borrowModal.visible
        || this.flowModal.visible
        || this.confirmModal.visible;
    },
  },
  watch: {
    anyModalVisible(value) {
      if (value) document.body.classList.add('modal-open');
      else document.body.classList.remove('modal-open');
    },
    bookId() {
      this.load();
    },
  },
  mounted() {
    this.load();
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
    load() {
      this.loading = true;
      this.loadError = '';
      return listCopies(this.bookId)
        .then((response) => {
          const data = response.data || {};
          this.book = data.book || null;
          this.copies = data.copies || [];
          this.stats = data.stats || { total: 0, available: 0, borrowed: 0, disabled: 0 };
          this.nextCopyNo = data.nextCopyNo || 1;
        })
        .catch((error) => {
          this.book = null;
          this.copies = [];
          this.loadError = extractError(error);
        })
        .finally(() => {
          this.loading = false;
        });
    },
    reloadAfterMutation() {
      return this.load();
    },
    borrowDisabled(copy) {
      return copy.status === 'disabled' || Boolean(copy.borrower) || (this.book && this.book.status === 'disabled');
    },
    returnDisabled(copy) {
      return !copy.borrower;
    },
    disableDisabled(copy) {
      return copy.status === 'disabled' || Boolean(copy.borrower);
    },
    deleteDisabled(copy) {
      return Boolean(copy.borrower);
    },
    openAddCopy() {
      if (!this.book) return;
      this.copyFormModal = { visible: true, mode: 'add', copy: null, serverErrors: {}, serverMessage: '' };
    },
    openEditCopy(copy) {
      this.copyFormModal = { visible: true, mode: 'edit', copy, serverErrors: {}, serverMessage: '' };
    },
    closeCopyForm() {
      if (!this.savingCopyForm) this.copyFormModal.visible = false;
    },
    submitCopyForm(payload) {
      if (this.savingCopyForm) return;
      this.savingCopyForm = true;
      this.copyFormModal.serverErrors = {};
      this.copyFormModal.serverMessage = '';
      const isAdd = this.copyFormModal.mode === 'add';
      const request = isAdd
        ? createCopy(this.bookId, payload)
        : updateCopy(this.bookId, this.copyFormModal.copy.id, payload);
      request.then(() => {
        this.copyFormModal.visible = false;
        this.showAlert(isAdd ? '新增复本成功' : '修改复本成功');
        this.reloadAfterMutation();
      }).catch((error) => {
        const data = error && error.response && error.response.data;
        this.copyFormModal.serverErrors = (data && data.errors) || {};
        this.copyFormModal.serverMessage = extractError(error);
        if (error && error.response && error.response.status === 409) {
          // 编号已被并发请求推进：刷新 nextCopyNo，供用户按新编号重试
          this.reloadAfterMutation();
        }
      }).finally(() => {
        this.savingCopyForm = false;
      });
    },
    requestDeleteCopy(copy) {
      if (copy.borrower) {
        this.showAlert('借出中的复本不可删除', 'danger');
        return;
      }
      this.confirmModal = {
        visible: true,
        title: '删除复本确认',
        lines: [`确定要删除复本 ${copy.copyNo}（${copy.location || '-'}）吗？删除后不可恢复。`],
        action: () => this.performDeleteCopy(copy),
      };
    },
    performDeleteCopy(copy) {
      this.savingConfirm = true;
      deleteCopy(this.bookId, copy.id).then(() => {
        this.confirmModal.visible = false;
        this.showAlert('删除复本成功');
        this.reloadAfterMutation();
      }).catch((error) => {
        this.confirmModal.visible = false;
        this.showAlert(extractError(error), 'danger');
        this.reloadAfterMutation();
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
    openBorrow(copy) {
      this.borrowModal = {
        visible: true,
        mode: 'borrow',
        copies: [copy],
        singleCopyId: copy.id,
        result: null,
        error: '',
      };
    },
    openReturn(copy) {
      this.borrowModal = {
        visible: true,
        mode: 'return',
        copies: [copy],
        singleCopyId: copy.id,
        result: null,
        error: '',
      };
    },
    closeBorrow() {
      if (!this.savingBorrow) this.borrowModal.visible = false;
    },
    submitBorrow(payload) {
      if (this.savingBorrow) return;
      this.savingBorrow = true;
      this.borrowModal.error = '';
      const isBorrow = this.borrowModal.mode === 'borrow';
      const request = isBorrow
        ? borrowCopies(this.bookId, payload)
        : returnCopies(this.bookId, payload);
      request.then((response) => {
        const data = response.data || {};
        const failed = data.failed || [];
        if (failed.length === 0) {
          this.borrowModal.visible = false;
          this.showAlert(data.message || (isBorrow ? '借出完成' : '还回完成'));
        } else {
          this.borrowModal.result = data;
        }
        this.reloadAfterMutation();
      }).catch((error) => {
        this.borrowModal.error = extractError(error);
        this.reloadAfterMutation();
      }).finally(() => {
        this.savingBorrow = false;
      });
    },
    openDisable(copy) {
      this.statusModal = { visible: true, mode: 'disable', copy, error: '' };
    },
    openEnable(copy) {
      this.statusModal = { visible: true, mode: 'enable', copy, error: '' };
    },
    closeStatus() {
      if (!this.savingStatus) this.statusModal.visible = false;
    },
    submitStatus(payload) {
      if (this.savingStatus) return;
      this.savingStatus = true;
      this.statusModal.error = '';
      const isDisable = this.statusModal.mode === 'disable';
      const copy = this.statusModal.copy;
      const request = isDisable
        ? disableCopy(this.bookId, copy.id, payload)
        : enableCopy(this.bookId, copy.id, payload);
      request.then(() => {
        this.statusModal.visible = false;
        this.showAlert(isDisable ? '已禁用复本' : '已启用复本');
        this.reloadAfterMutation();
      }).catch((error) => {
        this.statusModal.error = extractError(error);
      }).finally(() => {
        this.savingStatus = false;
      });
    },
    openFlows(copy) {
      this.flowModal = {
        visible: true,
        copy,
        flows: [],
        page: 1,
        total: 0,
        totalPages: 1,
        loading: false,
        error: '',
      };
      this.loadCopyFlows(1);
    },
    loadCopyFlows(page) {
      const copy = this.flowModal.copy;
      if (!copy) return;
      this.flowModal.loading = true;
      this.flowModal.error = '';
      listCopyFlows(this.bookId, copy.id, page).then((response) => {
        const data = response.data || {};
        this.flowModal.flows = data.flows || [];
        this.flowModal.page = data.page || page;
        this.flowModal.total = data.total || 0;
        this.flowModal.totalPages = data.totalPages || 1;
      }).catch((error) => {
        this.flowModal.flows = [];
        this.flowModal.error = extractError(error);
      }).finally(() => {
        this.flowModal.loading = false;
      });
    },
    closeFlows() {
      this.flowModal.visible = false;
    },
  },
};
</script>

<style scoped>
.copies-page {
  background: #f4f6f5;
  min-height: calc(100vh - 56px);
}
.back-link {
  color: #0d6efd;
  text-decoration: none;
  font-size: 13px;
}
.copies-table {
  min-width: 760px;
}
.book-meta b {
  font-weight: 600;
}
.stat-card {
  background: #fff;
  border: 1px solid #dee2e6;
  border-radius: 6px;
  padding: 12px 16px;
}
.stat-card .num {
  font-size: 22px;
  font-weight: 600;
}
.stat-card .lbl {
  font-size: 12px;
  color: #6c757d;
  margin-top: 2px;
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
