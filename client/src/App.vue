<template>
  <div class="app-shell">
    <nav class="navbar navbar-expand navbar-dark app-navbar">
      <div class="container-fluid px-4">
        <RouterLink class="navbar-brand" to="/">图书系统</RouterLink>
        <ul class="navbar-nav">
          <li class="nav-item">
            <RouterLink class="nav-link" :class="{ active: isBooksPage }" to="/">书籍管理</RouterLink>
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
const isBooksPage = computed(() => route.name === 'Books')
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
</style>
