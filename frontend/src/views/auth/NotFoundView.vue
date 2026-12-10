<template>
  <v-container class="py-12 text-center">
    <div class="gp-section pa-8 mx-auto" style="max-width: 480px;">
      <v-icon color="secondary" size="48" class="mb-3">mdi-compass-off-outline</v-icon>
      <h1 class="text-h5 font-weight-semibold mb-2">Page Not Found</h1>
      <p class="text-body-2 gp-text-muted mb-5">
        The requested route does not exist in Ghost Paper.
      </p>
      <v-btn color="primary" :to="auth.isAuthenticated ? auth.homeRouteForRole() : '/login'">
        Go Home
      </v-btn>
    </div>
  </v-container>
</template>

<script setup>
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
</script>
