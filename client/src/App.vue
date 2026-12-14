<template>
  <div class="app-shell">
    <nav class="navbar navbar-expand navbar-dark app-navbar">
      <div class="container-fluid px-4">
        <RouterLink class="navbar-brand" to="/">图书系统</RouterLink>
        <ul class="navbar-nav">
          <li class="nav-item">
            <RouterLink class="nav-link" :class="{ active: isBooksPage }" to="/">书籍管理</RouterLink>
          </li>
          <li class="nav-item">
            <RouterLink class="nav-link" :class="{ active: isFlowsPage }" to="/flows">操作流水</RouterLink>
          </li>
        </ul>
      </div>
    </nav>
    <RouterView />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'

const route = useRoute()
const isBooksPage = computed(() => route.name === 'Books' || route.name === 'BookCopies')
const isFlowsPage = computed(() => route.name === 'Flows')
</script>

<style>
#app {
  min-height: 100vh;
  background: #f4f6f5;
}
.app-navbar {
  background: #1f3a34;
  min-height: 56px;
}
.app-navbar .navbar-brand {
  color: #fff;
  font-weight: 600;
  letter-spacing: 0.5px;
}
.app-navbar .nav-link {
  color: #cfe0da;
}
.app-navbar .nav-link:hover,
.app-navbar .nav-link.active {
  color: #fff;
}
.app-navbar .nav-link.active {
  font-weight: 600;
}
.status-badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 10px;
  font-size: 12px;
  line-height: 18px;
  white-space: nowrap;
}
.status-normal {
  background: #e3f4ec;
  color: #1d7554;
}
.status-disabled {
  background: #eceeed;
  color: #6d7a76;
}
.status-instock {
  background: #e7f1ff;
  color: #0b5ed7;
}
.status-borrowed {
  background: #fff3d6;
  color: #8a6100;
}
.action-borrow {
  background: #e7f1ff;
  color: #0b5ed7;
}
.action-return,
.action-enable {
  background: #e3f4ec;
  color: #1d7554;
}
.action-disable {
  background: #f8e3e3;
  color: #a93226;
}
.action-maint {
  background: #eceeed;
  color: #6d7a76;
}
</style>
