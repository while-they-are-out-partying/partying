import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import api from '@/services/api'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('gp_token') || '')
  const user = ref(
    (() => {
      try {
        return JSON.parse(localStorage.getItem('gp_user') || 'null')
      } catch {
        return null
      }
    })()
  )
  const snackbar = ref({ show: false, text: '', color: 'primary' })

  const isAuthenticated = computed(() => Boolean(token.value && user.value))
  const role = computed(() => user.value?.role || null)

  function notify(text, color = 'primary') {
    snackbar.value = { show: true, text, color }
  }

  async function login(email, password) {
    const { data } = await api.post('/auth/login', { email, password })
    token.value = data.access_token
    user.value = data.user
    localStorage.setItem('gp_token', data.access_token)
    localStorage.setItem('gp_user', JSON.stringify(data.user))
    return data.user
  }

  async function fetchMe() {
    if (!token.value) return null
    const { data } = await api.get('/auth/me')
    user.value = data
    localStorage.setItem('gp_user', JSON.stringify(data))
    return data
  }

  async function logout() {
    try {
      if (token.value) {
        await api.post('/auth/logout')
      }
    } catch {
      // Clear local session regardless of offline/network failure
    } finally {
      token.value = ''
      user.value = null
      localStorage.removeItem('gp_token')
      localStorage.removeItem('gp_user')
    }
  }

  function homeRouteForRole(r = role.value) {
    const map = {
      administrator: '/admin/overview',
      question_setter: '/setter/overview',
      trustee: '/trustee/overview',
      examination_center: '/center/overview',
      auditor: '/auditor/overview',
    }
    return map[r] || '/login'
  }

  return {
    token,
    user,
    snackbar,
    isAuthenticated,
    role,
    notify,
    login,
    fetchMe,
    logout,
    homeRouteForRole,
  }
})
