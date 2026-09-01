import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import '@/styles/tailwind.css'
import '@/styles/enhance.css'
import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)
app.use(ElementPlus)

// Restore auth state from persisted token — must await before mounting
// so that route guards (requiresAdmin/requiresAuth) see correct state.
const authStore = useAuthStore()

;(async () => {
  if (authStore.token) {
    await authStore.fetchMe()
  }
  app.mount('#app')
})()
