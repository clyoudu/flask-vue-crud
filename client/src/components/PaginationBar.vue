<template>
  <div class="pagination-bar">
    <span v-if="total !== null" class="text-muted small">共 {{ total }} 条 · 第 {{ page }}/{{ totalPages }} 页</span>
    <span v-else class="text-muted small">第 {{ page }}/{{ totalPages }} 页</span>
    <button
      type="button"
      class="btn btn-outline-secondary btn-sm"
      :disabled="loading || page <= 1"
      @click="go(page - 1)">
      上一页
    </button>
    <button
      type="button"
      class="btn btn-outline-secondary btn-sm"
      :disabled="loading || page >= totalPages"
      @click="go(page + 1)">
      下一页
    </button>
  </div>
</template>

<script>
export default {
  name: 'PaginationBar',
  props: {
    page: { type: Number, default: 1 },
    totalPages: { type: Number, default: 1 },
    total: { type: Number, default: null },
    loading: { type: Boolean, default: false },
  },
  emits: ['change'],
  methods: {
    go(target) {
      if (this.loading) return;
      if (target < 1 || target > this.totalPages || target === this.page) return;
      this.$emit('change', target);
    },
  },
};
</script>

<style scoped>
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 12px;
}
</style>
