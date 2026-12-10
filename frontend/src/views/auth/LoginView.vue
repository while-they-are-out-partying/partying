<template>
  <v-container fluid class="fill-height bg-background pa-4">
    <v-row justify="center" align="center">
      <v-col cols="12" sm="9" md="6" lg="4">
        <div class="gp-section pa-6 pa-sm-8">
          <div class="d-flex align-center mb-5">
            <v-icon color="primary" size="28" class="mr-3">mdi-shield-lock-outline</v-icon>
            <div>
              <h1 class="text-h6 font-weight-semibold text-on-surface mb-0">Ghost Paper</h1>
              <div class="text-caption gp-text-muted">
                Secure Examination & Leak Attribution Platform
              </div>
            </div>
          </div>

          <v-alert
            v-if="errorMsg"
            type="error"
            variant="tonal"
            density="compact"
            class="mb-4"
          >
            {{ errorMsg }}
          </v-alert>

          <v-form @submit.prevent="submitLogin">
            <v-text-field
              v-model="email"
              label="Email Address"
              type="email"
              prepend-inner-icon="mdi-email-outline"
              required
              class="mb-3"
            />
            <v-text-field
              v-model="password"
              label="Password"
              :type="showPassword ? 'text' : 'password'"
              prepend-inner-icon="mdi-lock-outline"
              :append-inner-icon="showPassword ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
              required
              class="mb-4"
              @click:append-inner="showPassword = !showPassword"
            />
            <v-btn
              type="submit"
              color="primary"
              block
              size="large"
              :loading="loading"
            >
              Sign In
            </v-btn>
          </v-form>

          <v-divider class="my-5" />

          <div>
            <div class="text-caption font-weight-medium gp-text-muted mb-2">
              Development Demo Accounts (Click to populate — replace before production)
            </div>
            <div class="d-flex flex-wrap ga-2">
              <v-btn
                v-for="demo in demoAccounts"
                :key="demo.email"
                size="small"
                variant="outlined"
                color="secondary"
                @click="fillDemo(demo.email)"
              >
                {{ demo.label }}
              </v-btn>
            </div>
          </div>
        </div>
      </v-col>
    </v-row>
  </v-container>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const email = ref('')
const password = ref('')
const showPassword = ref(false)
const loading = ref(false)
const errorMsg = ref('')

const demoAccounts = [
  { label: 'Administrator', email: 'admin@ghostpaper.local' },
  { label: 'Question Setter', email: 'setter01@ghostpaper.local' },
  { label: 'Trustee 1', email: 'trustee1@ghostpaper.local' },
  { label: 'Exam Center 1', email: 'center1@ghostpaper.local' },
  { label: 'Auditor', email: 'auditor@ghostpaper.local' },
]

function fillDemo(demoEmail) {
  email.value = demoEmail
  password.value = 'GhostPaper!Demo2026'
}

async function submitLogin() {
  errorMsg.value = ''
  loading.value = true
  try {
    const user = await auth.login(email.value, password.value)
    router.push(auth.homeRouteForRole(user.role))
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Authentication failed'
  } finally {
    loading.value = false
  }
}
</script>
