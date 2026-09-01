<template>
  <div class="default-layout min-h-screen flex flex-col bg-surface-950 text-stone-100">
    <!-- Header -->
    <header class="sticky top-0 z-50 border-b border-stone-800/50 bg-surface-950/80 backdrop-blur-xl">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex items-center justify-between h-16">
          <!-- Left: Logo + Nav -->
          <div class="flex items-center gap-6">
            <!-- Hamburger: mobile only -->
            <button class="md:hidden p-2 text-stone-400 hover:text-white" @click="drawerVisible = true" aria-label="打开菜单">
              <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"/>
              </svg>
            </button>

            <!-- Logo -->
            <router-link to="/" class="flex items-center gap-2">
              <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center">
                <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
                </svg>
              </div>
              <span class="text-lg font-semibold text-white hidden sm:inline">FNH</span>
            </router-link>

            <!-- Desktop Nav -->
            <nav class="hidden md:flex items-center gap-8">
              <router-link to="/" class="text-sm font-medium transition-colors" :class="route.path === '/' ? 'text-white' : 'text-stone-400 hover:text-white'">首页</router-link>
              <router-link to="/agent" class="text-sm font-medium transition-colors" :class="route.path === '/agent' ? 'text-white' : 'text-stone-400 hover:text-white'">智能助手</router-link>
              <router-link v-if="authStore.isLoggedIn" to="/messages" class="text-sm font-medium transition-colors" :class="route.path === '/messages' ? 'text-white' : 'text-stone-400 hover:text-white'">私信</router-link>
            </nav>
          </div>

          <!-- Right: Actions -->
          <div class="flex items-center gap-4">
            <template v-if="authStore.isLoggedIn">
              <el-dropdown trigger="click">
                <span class="flex items-center gap-2 text-sm text-stone-300 hover:text-white cursor-pointer transition-colors">
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
                  </svg>
                  {{ authStore.user?.username }}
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
              <router-link to="/login" class="hidden sm:flex items-center gap-2 px-4 py-2 rounded-full bg-primary-600 hover:bg-primary-500 text-white text-sm font-medium transition-colors">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
                </svg>
                登录
              </router-link>
              <!-- Mobile: hamburger only, login in drawer -->
              <button class="md:hidden p-2 text-stone-400 hover:text-white" @click="drawerVisible = true">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"/>
                </svg>
              </button>
            </template>
          </div>
        </div>
      </div>
    </header>

    <!-- Mobile drawer (using el-drawer for now) -->
    <el-drawer
      v-model="drawerVisible"
      direction="ltr"
      size="280px"
      :show-close="false"
      class="mobile-drawer"
    >
      <template #header>
        <div class="flex items-center gap-2">
          <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center">
            <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
            </svg>
          </div>
          <span class="text-lg font-semibold text-white">FNH</span>
        </div>
      </template>
      <div class="flex flex-col">
        <div class="drawer-nav-item" :class="{ active: route.path === '/' }" @click="navigateTo('/')">首页</div>
        <div class="drawer-nav-item" :class="{ active: route.path === '/agent' }" @click="navigateTo('/agent')">智能助手</div>
        <div v-if="authStore.isLoggedIn" class="drawer-nav-item" :class="{ active: route.path === '/messages' }" @click="navigateTo('/messages')">私信</div>
      </div>
      <el-divider />
      <div class="px-2">
        <template v-if="authStore.isLoggedIn">
          <div class="flex items-center gap-2 px-4 py-3 text-stone-400">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
            </svg>
            <span>{{ authStore.user?.username }}</span>
          </div>
          <div v-if="authStore.isAdmin" class="drawer-nav-item" @click="navigateTo('/admin')">管理后台</div>
          <div class="drawer-nav-item" @click="handleLogoutFromDrawer">退出登录</div>
        </template>
        <template v-else>
          <div class="flex flex-col gap-3">
            <el-button type="primary" @click="navigateTo('/login')">登录</el-button>
            <el-button @click="navigateTo('/register')">注册</el-button>
          </div>
        </template>
      </div>
    </el-drawer>

    <!-- Main content -->
    <main class="flex-1">
      <slot />
    </main>

    <!-- Footer -->
    <footer class="border-t border-stone-800 py-12">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="grid grid-cols-2 md:grid-cols-4 gap-8 mb-8">
          <!-- Brand -->
          <div class="col-span-2 md:col-span-1">
            <router-link to="/" class="flex items-center gap-2 mb-4">
              <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center">
                <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
                </svg>
              </div>
              <span class="text-lg font-semibold text-white">FNH</span>
            </router-link>
            <p class="text-sm text-stone-400">智能财经新闻聚合平台</p>
          </div>

          <!-- Links -->
          <div>
            <h3 class="text-sm font-semibold text-white mb-4">产品</h3>
            <ul class="space-y-3">
              <li><router-link to="/" class="text-sm text-stone-400 hover:text-white transition-colors">资讯</router-link></li>
              <li><router-link to="/agent" class="text-sm text-stone-400 hover:text-white transition-colors">AI 助手</router-link></li>
            </ul>
          </div>

          <div>
            <h3 class="text-sm font-semibold text-white mb-4">支持</h3>
            <ul class="space-y-3">
              <li><a href="#" class="text-sm text-stone-400 hover:text-white transition-colors">帮助中心</a></li>
              <li><a href="#" class="text-sm text-stone-400 hover:text-white transition-colors">联系我们</a></li>
              <li><a href="#" class="text-sm text-stone-400 hover:text-white transition-colors">反馈建议</a></li>
            </ul>
          </div>

          <div>
            <h3 class="text-sm font-semibold text-white mb-4">法律</h3>
            <ul class="space-y-3">
              <li><a href="#" class="text-sm text-stone-400 hover:text-white transition-colors">隐私政策</a></li>
              <li><a href="#" class="text-sm text-stone-400 hover:text-white transition-colors">服务条款</a></li>
            </ul>
          </div>
        </div>

        <!-- Bottom -->
        <div class="pt-8 border-t border-stone-800 flex flex-col sm:flex-row items-center justify-between gap-4">
          <p class="text-sm text-stone-500">
            &copy; {{ new Date().getFullYear() }} Finance News Hub. 华南师范大学.
          </p>
          <div class="flex items-center gap-4">
            <a href="https://github.com/Lzc050167-design" target="_blank" class="text-stone-400 hover:text-white transition-colors">
              <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
              </svg>
            </a>
          </div>
        </div>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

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
/* Drawer nav items */
.drawer-nav-item {
  padding: 12px 16px;
  font-size: 15px;
  color: #faf8f5;
  cursor: pointer;
  border-radius: 8px;
  transition: background 0.25s;
}
.drawer-nav-item:hover {
  background: rgba(220, 200, 180, 0.08);
}
.drawer-nav-item.active {
  color: #e47e56;
  background: rgba(212, 97, 46, 0.1);
  font-weight: 600;
}

/* Safe area for phones */
@supports (padding: env(safe-area-inset-bottom)) {
  footer {
    padding-bottom: calc(3rem + env(safe-area-inset-bottom));
  }
  header {
    padding-top: calc(0px + env(safe-area-inset-top));
  }
}
</style>
