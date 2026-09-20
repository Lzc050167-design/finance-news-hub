<template>
  <div class="default-layout fnh-shell">
    <a class="skip-link" href="#main-content">跳转到主要内容</a>
    <header class="fnh-header">
      <div class="fnh-header-inner">
        <router-link to="/" class="fnh-brand" aria-label="FNH 首页"><span class="brand-mark"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 17 10 11 14 15 21 6M14 6h7v7"/></svg></span><span>FNH<small>FINANCE NEWS HUB</small></span></router-link>
        <nav class="desktop-nav" aria-label="主要导航">
          <router-link to="/" :class="{ active: route.path === '/' }">资讯首页</router-link>
          <router-link to="/agent" :class="{ active: route.path === '/agent' }">智能助手 <span class="nav-ai">AI</span></router-link>
          <router-link v-if="authStore.isLoggedIn" to="/messages" :class="{ active: route.path === '/messages' }">私信</router-link>
        </nav>
        <div class="header-actions">
          <span class="header-tagline">Stay curious. Stay informed.</span>
          <el-dropdown v-if="authStore.isLoggedIn" trigger="click">
            <button class="account-button"><span class="account-avatar">{{ authStore.user?.username?.slice(0, 1).toUpperCase() }}</span><span>{{ authStore.user?.username }}</span><span>⌄</span></button>
            <template #dropdown><el-dropdown-menu>
              <el-dropdown-item @click="navigateTo('/profile/' + authStore.user?.id)">我的主页</el-dropdown-item>
              <el-dropdown-item @click="navigateTo('/messages')">私信</el-dropdown-item>
              <el-dropdown-item v-if="authStore.isAdmin" @click="navigateTo('/admin')" divided>管理后台</el-dropdown-item>
              <el-dropdown-item @click="handleLogout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu></template>
          </el-dropdown>
          <router-link v-else to="/login" class="header-login">登录 / 注册 <span>↗</span></router-link>
          <button class="mobile-menu-button" @click="drawerVisible = true" aria-label="打开菜单" :aria-expanded="drawerVisible"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 8h16M4 16h16"/></svg></button>
        </div>
      </div>
    </header>
    <el-drawer v-model="drawerVisible" title="FNH · 导航" direction="rtl" size="min(320px, 90vw)" class="fnh-mobile-drawer">
      <nav class="mobile-nav" aria-label="手机导航">
        <button :class="{ active: route.path === '/' }" @click="navigateTo('/')">资讯首页 <span>↗</span></button>
        <button @click="navigateTo('/agent')">智能助手 <span>AI ↗</span></button>
        <template v-if="authStore.isLoggedIn">
          <button @click="navigateTo('/messages')">私信 <span>↗</span></button>
          <button @click="navigateTo('/profile/' + authStore.user?.id)">我的主页 <span>↗</span></button>
          <button v-if="authStore.isAdmin" @click="navigateTo('/admin')">管理后台 <span>↗</span></button>
          <button @click="handleLogout">退出登录 <span>↗</span></button>
        </template>
        <template v-else><button @click="navigateTo('/login')">登录 <span>↗</span></button><button @click="navigateTo('/register')">创建账号 <span>↗</span></button></template>
      </nav>
    </el-drawer>
    <main id="main-content" class="fnh-main" tabindex="-1"><slot /></main>
    <footer class="fnh-footer">
      <div class="footer-main"><div><router-link to="/" class="footer-brand">FNH<span>更广的视野，更清晰的判断。</span></router-link><p>连接全球资讯 · 专注每一次阅读</p></div><div class="footer-links"><router-link to="/">资讯首页 ↗</router-link><router-link to="/agent">智能助手 ↗</router-link><a href="https://github.com/Lzc050167-design" target="_blank" rel="noopener noreferrer">GitHub ↗</a></div></div>
      <div class="footer-bottom"><span>© {{ new Date().getFullYear() }} Finance News Hub · 华南师范大学</span><span>DESIGNED FOR THE CURIOUS.</span></div>
    </footer>
  </div>
</template>
<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import '@/styles/editorial.css'
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const drawerVisible = ref(false)
function navigateTo(path: string) { drawerVisible.value = false; router.push(path) }
function handleLogout() { drawerVisible.value = false; authStore.logout(); router.push('/') }
</script>

