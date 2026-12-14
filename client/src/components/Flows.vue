<template>
  <div class="flows-page pb-5">
    <div class="container-fluid px-4 pt-4">
      <div class="mb-3">
        <h1 class="h4 mb-1">操作流水</h1>
        <div class="text-muted small">查询全部书籍复本的操作记录，单次时间范围不超过 92 天</div>
      </div>

      <div class="card mb-3">
        <div class="card-body">
          <div class="row g-2 align-items-end">
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-isbn">ISBN</label>
              <input id="flow-isbn" v-model="filters.isbn" type="text" class="form-control form-control-sm" placeholder="模糊搜索" autocomplete="off" @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-title">书名</label>
              <input id="flow-title" v-model="filters.title" type="text" class="form-control form-control-sm" placeholder="模糊搜索" autocomplete="off" @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-location">复本位置</label>
              <input id="flow-location" v-model="filters.location" type="text" class="form-control form-control-sm" placeholder="模糊搜索" autocomplete="off" @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-operator">用户</label>
              <input id="flow-operator" v-model="filters.operator" type="text" class="form-control form-control-sm" placeholder="模糊搜索" autocomplete="off" @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-remark">备注</label>
              <input id="flow-remark" v-model="filters.remark" type="text" class="form-control form-control-sm" placeholder="模糊搜索" autocomplete="off" @keyup.enter="search" />
            </div>
            <div class="col-12 col-md-6 col-xl-2">
              <label class="form-label small text-muted mb-1" for="flow-action">操作类型</label>
              <select id="flow-action" v-model="filters.action" class="form-select form-select-sm">
                <option value="">全部</option>
                <option v-for="option in actionOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
            </div>
            <div class="col-12 col-md-6 col-xl-3">
              <label class="form-label small text-muted mb-1">操作时间</label>
              <div class="d-flex align-items-center gap-2">
                <input v-model="filters.from" type="date" class="form-control form-control-sm" aria-label="操作时间起" />
                <span class="text-muted small">至</span>
                <input v-model="filters.to" type="date" class="form-control form-control-sm" aria-label="操作时间止" />
              </div>
            </div>
            <div class="col-12 col-xl-2 d-flex gap-2">
              <button type="button" class="btn btn-primary btn-sm flex-fill" :disabled="loading" @click="search">搜索</button>
              <button type="button" class="btn btn-outline-secondary btn-sm flex-fill" :disabled="loading" @click="reset">重置</button>
            </div>
          </div>
          <div v-if="formError" class="text-danger small mt-2">{{ formError }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-body">
          <div v-if="error" class="alert alert-danger py-2 px-3 small mb-3">{{ error }}</div>
          <div class="table-responsive">
            <table class="table table-hover align-middle flows-table mb-0">
              <thead>
                <tr>
                  <th>ISBN</th>
                  <th>书名</th>
                  <th>复本编号</th>
                  <th>复本位置</th>
                  <th>操作类型</th>
                  <th>用户</th>
                  <th>备注</th>
                  <th class="text-nowrap">操作时间</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="loading">
                  <td colspan="8" class="text-center text-muted py-4">加载中…</td>
                </tr>
                <tr v-else-if="flows.length === 0">
                  <td colspan="8" class="text-center text-muted py-4">暂无流水</td>
                </tr>
                <tr v-for="flow in flows" :key="flow.id">
                  <td>{{ flow.isbnSnapshot }}</td>
                  <td>{{ flow.titleSnapshot }}</td>
                  <td>{{ flow.copyNoSnapshot }}</td>
                  <td>{{ flow.locationSnapshot }}</td>
                  <td>
                    <span class="status-badge" :class="actionClass(flow.action)">{{ actionLabel(flow.action) }}</span>
                  </td>
                  <td>{{ flow.operator || '-' }}</td>
                  <td>{{ flow.remark || '-' }}</td>
                  <td class="text-nowrap">{{ format(flow.operatedAt) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationBar
            v-if="!error"
            :page="page"
            :total-pages="totalPages"
            :total="total"
            :loading="loading"
            @change="fetchPage" />
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import PaginationBar from './PaginationBar.vue';
import { listFlows, extractError } from '../api/books';
import { validateFlowRange } from '../utils/bookValidation.mjs';
import { defaultFlowRange, formatDateTime } from '../utils/datetime.mjs';
import { FLOW_ACTION_OPTIONS, flowActionLabel, flowActionClass } from '../utils/flowActions.mjs';

function initFilters() {
  const range = defaultFlowRange();
  return {
    isbn: '',
    title: '',
    location: '',
    operator: '',
    remark: '',
    action: '',
    from: range.from,
    to: range.to,
  };
}

export default {
  name: 'Flows',
  components: { PaginationBar },
  data() {
    return {
      filters: initFilters(),
      flows: [],
      page: 1,
      total: 0,
      totalPages: 1,
      loading: false,
      error: '',
      formError: '',
      actionOptions: FLOW_ACTION_OPTIONS,
    };
  },
  mounted() {
    this.fetchPage(1);
  },
  methods: {
    actionLabel(action) {
      return flowActionLabel(action);
    },
    actionClass(action) {
      return flowActionClass(action);
    },
    format(value) {
      return formatDateTime(value);
    },
    search() {
      this.formError = '';
      const message = validateFlowRange(this.filters.from, this.filters.to);
      if (message) {
        this.formError = message;
        return;
      }
      this.fetchPage(1);
    },
    reset() {
      this.filters = initFilters();
      this.formError = '';
      this.fetchPage(1);
    },
    fetchPage(page) {
      this.loading = true;
      this.error = '';
      listFlows({ ...this.filters, page })
        .then((response) => {
          const data = response.data || {};
          this.flows = data.flows || [];
          this.page = data.page || page;
          this.total = data.total || 0;
          this.totalPages = data.totalPages || 1;
        })
        .catch((error) => {
          this.flows = [];
          this.page = 1;
          this.total = 0;
          this.totalPages = 1;
          this.error = extractError(error);
        })
        .finally(() => {
          this.loading = false;
        });
    },
  },
};
</script>

<style scoped>
.flows-page {
  background: #f4f6f5;
  min-height: calc(100vh - 56px);
}
.flows-table {
  min-width: 980px;
}
</style>
