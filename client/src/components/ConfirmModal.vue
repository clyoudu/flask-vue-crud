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
            <h5 class="modal-title">{{ title }}</h5>
            <button
              type="button"
              class="btn-close"
              aria-label="关闭"
              :disabled="saving"
              @click="requestClose">
            </button>
          </div>
          <div class="modal-body">
            <div class="confirm-lines">
              <div v-for="(line, index) in lines" :key="index">{{ line }}</div>
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" :disabled="saving" @click="requestClose">取消</button>
            <button type="button" class="btn btn-danger" :disabled="saving" @click="handleConfirm">
              {{ saving ? '处理中…' : '确定' }}
            </button>
          </div>
        </div>
      </div>
    </div>
    <div class="modal-backdrop fade show"></div>
  </div>
</template>

<script>
export default {
  name: 'ConfirmModal',
  props: {
    visible: { type: Boolean, default: false },
    title: { type: String, default: '确认' },
    lines: { type: Array, default: () => [] },
    saving: { type: Boolean, default: false },
  },
  emits: ['close', 'confirm'],
  methods: {
    requestClose() {
      if (!this.saving) this.$emit('close');
    },
    handleConfirm() {
      if (!this.saving) this.$emit('confirm');
    },
  },
};
</script>

<style scoped>
.confirm-lines {
  white-space: pre-line;
  line-height: 1.8;
}
</style>
