<template>
  <v-container class="py-12 text-center">
    <div class="gp-section pa-8 mx-auto" style="max-width: 480px;">
      <v-icon color="error" size="48" class="mb-3">mdi-shield-alert-outline</v-icon>
      <h1 class="text-h5 font-weight-semibold mb-2">Access Restricted</h1>
      <p class="text-body-2 gp-text-muted mb-5">
        Your current role is not authorized to view this page. Backend API routes enforce the same policy.
      </p>
      <v-btn color="primary" :to="auth.homeRouteForRole()">Return to Dashboard</v-btn>
    </div>
  </v-container>
</template>

<script setup>
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
</script>
