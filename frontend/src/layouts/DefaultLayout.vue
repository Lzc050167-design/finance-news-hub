<template>
  <div class="default-layout">
    <el-header class="layout-header">
      <div class="header-content">
        <div class="header-left">
          <!-- Hamburger button: mobile only -->
          <button class="hamburger-btn" @click="drawerVisible = true" aria-label="打开菜单">
            <span></span><span></span><span></span>
          </button>
          <router-link to="/" class="logo">
            <el-icon><TrendCharts /></el-icon>
            <span>Finance News Hub</span>
          </router-link>
          <el-menu
            :default-active="activeMenu"
            mode="horizontal"
            router
            class="header-nav"
          >
            <el-menu-item index="/">首页</el-menu-item>
            <el-menu-item index="/agent">智能助手</el-menu-item>
            <el-menu-item v-if="authStore.isLoggedIn" index="/messages">私信</el-menu-item>
          </el-menu>
        </div>
        <div class="header-right">
          <template v-if="authStore.isLoggedIn">
            <el-dropdown trigger="click">
              <span class="user-dropdown-link">
                <el-icon><User /></el-icon>
                {{ authStore.user?.username }}
                <el-icon><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click="$router.push(`/profile/${authStore.user?.id}`)">
                    我的主页
                  </el-dropdown-item>
                  <el-dropdown-item @click="$router.push('/messages')">
                    私信
                  </el-dropdown-item>
                  <el-dropdown-item v-if="authStore.isAdmin" @click="$router.push('/admin')" divided>
                    管理后台
                  </el-dropdown-item>
                  <el-dropdown-item @click="handleLogout" divided>
                    退出登录
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
          <template v-else>
            <el-button type="primary" plain @click="$router.push('/login')">登录</el-button>
            <el-button type="primary" @click="$router.push('/register')">注册</el-button>
          </template>
        </div>
      </div>
    </el-header>

    <!-- Mobile drawer -->
    <el-drawer
      v-model="drawerVisible"
      direction="ltr"
      size="280px"
      :show-close="false"
      class="mobile-drawer"
    >
      <template #header>
        <div class="drawer-header">
          <el-icon><TrendCharts /></el-icon>
          <span>Finance News Hub</span>
        </div>
      </template>
      <div class="drawer-nav">
        <div
          class="drawer-nav-item"
          :class="{ active: route.path === '/' }"
          @click="navigateTo('/')"
        >
          首页
        </div>
        <div
          class="drawer-nav-item"
          :class="{ active: route.path === '/agent' }"
          @click="navigateTo('/agent')"
        >
          智能助手
        </div>
        <div
          v-if="authStore.isLoggedIn"
          class="drawer-nav-item"
          :class="{ active: route.path === '/messages' }"
          @click="navigateTo('/messages')"
        >
          私信
        </div>
      </div>
      <el-divider />
      <div class="drawer-auth">
        <template v-if="authStore.isLoggedIn">
          <div class="drawer-user-info">
            <el-icon><User /></el-icon>
            <span>{{ authStore.user?.username }}</span>
          </div>
          <div v-if="authStore.isAdmin" class="drawer-nav-item" @click="navigateTo('/admin')">
            管理后台
          </div>
          <div class="drawer-nav-item" @click="handleLogoutFromDrawer">
            退出登录
          </div>
        </template>
        <template v-else>
          <div class="drawer-auth-buttons">
            <el-button type="primary" @click="navigateTo('/login')">登录</el-button>
            <el-button @click="navigateTo('/register')">注册</el-button>
          </div>
        </template>
      </div>
    </el-drawer>

    <el-main class="layout-main">
      <slot />
    </el-main>

    <el-footer class="layout-footer">
      <span>&copy; {{ new Date().getFullYear() }} Finance News Hub. All rights reserved.</span>
    </el-footer>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { TrendCharts, User, ArrowDown } from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const activeMenu = computed(() => route.path)
const drawerVisible = ref(false)

function handleLogout() {
  authStore.logout()
  router.push('/')
}

function navigateTo(path: string) {
  drawerVisible.value = false
  router.push(path)
}

function handleLogoutFromDrawer() {
  drawerVisible.value = false
  authStore.logout()
  router.push('/')
}
</script>

<style scoped>
.default-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: #020617;
  color: #f1f5f9;
}

.layout-header {
  background: rgba(15,23,42,0.45);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid rgba(148,163,184,0.08);
  padding: 0 20px;
  height: 60px;
  position: sticky;
  top: 0;
  z-index: 100;
}

.header-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 100%;
  max-width: 1200px;
  margin: 0 auto;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 20px;
}

/* Hamburger button — hidden on desktop */
.hamburger-btn {
  display: none;
  flex-direction: column;
  justify-content: center;
  gap: 5px;
  background: none;
  border: none;
  cursor: pointer;
  padding: 4px;
  margin-right: 4px;
}
.hamburger-btn span {
  display: block;
  width: 22px;
  height: 2px;
  background: #fff;
  border-radius: 2px;
  transition: all 0.25s;
}

.logo {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 700;
  color: #22c55e;
  text-decoration: none;
}

.header-nav {
  border-bottom: none;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.user-dropdown-link {
  display: flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  color: #94a3b8;
  font-size: 14px;
}

.layout-main {
  flex: 1;
  max-width: 1200px;
  margin: 0 auto;
  width: 100%;
  padding: 20px;
  box-sizing: border-box;
}

.layout-footer {
  text-align: center;
  color: #475569;
  font-size: 14px;
  background: #0e1223;
  border-top: 1px solid rgba(148,163,184,0.08);
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* Drawer styles */
.drawer-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 700;
  color: #22c55e;
}

.drawer-nav {
  display: flex;
  flex-direction: column;
}

.drawer-nav-item {
  padding: 14px 16px;
  font-size: 16px;
  color: #f1f5f9;
  cursor: pointer;
  border-radius: 8px;
  transition: background .25s cubic-bezier(.16,1,.3,1);
}
.drawer-nav-item:hover {
  background: #151b30;
}
.drawer-nav-item.active {
  color: #22c55e;
  background: rgba(34,197,94,0.1);
  font-weight: 600;
}

.drawer-user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  font-size: 15px;
  color: #94a3b8;
  margin-bottom: 4px;
}

.drawer-auth {
  padding: 0 4px;
}

.drawer-auth-buttons {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.drawer-auth-buttons .el-button {
  width: 100%;
}

/* ---- Mobile breakpoint ---- */
@media (max-width: 768px) {
  .hamburger-btn {
    display: flex;
  }
  .header-nav {
    display: none !important;
  }
  .header-right {
    display: none !important;
  }
  .layout-header {
    padding: 0 12px;
    height: 52px;
  }
  .logo span {
    font-size: 15px;
  }
  .layout-main {
    padding: 12px 10px;
  }
  .layout-footer {
    font-size: 12px;
    height: 40px;
    padding: 0 12px;
  }
  .drawer-nav-item {
    padding: 12px 14px;
    font-size: 15px;
  }
}

/* Small mobile */
@media (max-width: 480px) {
  .layout-header {
    padding: 0 8px;
    height: 48px;
  }
  .logo {
    font-size: 14px;
    gap: 6px;
  }
  .layout-main {
    padding: 8px 6px;
  }
  .layout-footer {
    font-size: 11px;
    height: 36px;
  }
}

/* Safe area for phones with notch / home indicator */
@supports (padding: env(safe-area-inset-bottom)) {
  .layout-footer {
    padding-bottom: calc(8px + env(safe-area-inset-bottom));
  }
  .layout-header {
    padding-top: calc(0px + env(safe-area-inset-top));
  }
}
</style>
