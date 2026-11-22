import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { User } from '@/types'
import * as authApi from '@/api/auth'

const TOKEN_KEY = 'fnh_auth_token'

function loadToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(loadToken())
  const user = ref<User | null>(null)

  const isLoggedIn = computed(() => !!token.value)
  const isAdmin = computed(() => user.value?.role === 'admin')

  function setToken(newToken: string | null) {
    token.value = newToken
    try {
      if (newToken) {
        localStorage.setItem(TOKEN_KEY, newToken)
      } else {
        localStorage.removeItem(TOKEN_KEY)
      }
    } catch { /* ignore */ }
  }

  async function login(username: string, password: string) {
    const response = await authApi.login({ username, password })
    setToken(response.data.access_token)
    await fetchMe()
  }

  async function register(username: string, email: string, password: string) {
    await authApi.register({ username, email, password })
    await login(username, password)
  }

  function logout() {
    setToken(null)
    user.value = null
  }

  async function fetchMe() {
    if (!token.value) return
    try {
      const response = await authApi.getMe()
      user.value = response.data
    } catch (error: any) {
      // Only logout on actual auth failures (401/403), not network errors
      const status = error?.response?.status
      if (status === 401 || status === 403) {
        logout()
      } else {
        // For other errors (network, 5xx), keep the token but don't set user
        console.warn('fetchMe failed (non-auth):', error)
      }
    }
  }

  return {
    token,
    user,
    isLoggedIn,
    isAdmin,
    login,
    register,
    logout,
    fetchMe
  }
})
