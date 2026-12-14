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
            <h5 class="modal-title">复本操作流水</h5>
            <button type="button" class="btn-close" aria-label="关闭" @click="requestClose"></button>
          </div>
          <div class="modal-body">
            <p class="text-muted small mb-2">
              复本 {{ copyNo }}（{{ location }}）的操作流水，按操作时间倒序。
            </p>
            <div v-if="error" class="alert alert-danger py-2 px-3 small">{{ error }}</div>
            <div class="table-responsive">
              <table class="table table-sm align-middle mb-0">
                <thead>
                  <tr>
                    <th class="text-nowrap">操作时间</th>
                    <th>操作类型</th>
                    <th>操作人</th>
                    <th>备注</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-if="loading">
                    <td colspan="4" class="text-center text-muted py-4">加载中…</td>
                  </tr>
                  <tr v-else-if="flows.length === 0">
                    <td colspan="4" class="text-center text-muted py-4">暂无流水</td>
                  </tr>
                  <tr v-for="flow in flows" :key="flow.id">
                    <td class="text-nowrap">{{ format(flow.operatedAt) }}</td>
                    <td>
                      <span class="status-badge" :class="actionClass(flow.action)">{{ actionLabel(flow.action) }}</span>
                    </td>
                    <td>{{ flow.operator || '-' }}</td>
                    <td>{{ flow.remark || '-' }}</td>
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
              @change="$emit('page-change', $event)" />
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" @click="requestClose">关闭</button>
          </div>
        </div>
      </div>
    </div>
    <div class="modal-backdrop fade show"></div>
  </div>
</template>

<script>
import PaginationBar from './PaginationBar.vue';
import { flowActionLabel, flowActionClass } from '../utils/flowActions.mjs';
import { formatDateTime } from '../utils/datetime.mjs';

export default {
  name: 'CopyFlowModal',
  components: { PaginationBar },
  props: {
    visible: { type: Boolean, default: false },
    copy: { type: Object, default: null },
    flows: { type: Array, default: () => [] },
    page: { type: Number, default: 1 },
    total: { type: Number, default: 0 },
    totalPages: { type: Number, default: 1 },
    loading: { type: Boolean, default: false },
    error: { type: String, default: '' },
  },
  emits: ['close', 'page-change'],
  computed: {
    copyNo() {
      return this.copy ? this.copy.copyNo : '';
    },
    location() {
      return this.copy && this.copy.location ? this.copy.location : '-';
    },
  },
  methods: {
    requestClose() {
      this.$emit('close');
    },
    actionLabel(action) {
      return flowActionLabel(action);
    },
    actionClass(action) {
      return flowActionClass(action);
    },
    format(value) {
      return formatDateTime(value);
    },
  },
};
</script>
