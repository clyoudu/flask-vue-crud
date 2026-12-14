<template>
  <div
    class="alert mb-0"
    :class="`alert-${variant}`"
    role="alert">
    {{ message }}
  </div>
</template>

<script>
export default {
  name: 'Alert',
  props: {
    message: {
      type: String,
      default: '',
    },
    variant: {
      type: String,
      default: 'success',
    },
  },
};
</script>
