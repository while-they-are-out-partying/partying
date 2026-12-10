<template>
  <v-app>
    <router-view />
    <v-snackbar
      v-model="auth.snackbar.show"
      :color="auth.snackbar.color"
      timeout="4000"
      location="bottom right"
    >
      {{ auth.snackbar.text }}
      <template #actions>
        <v-btn variant="text" color="white" @click="auth.snackbar.show = false">
          Close
        </v-btn>
      </template>
    </v-snackbar>
  </v-app>
</template>

<script setup>
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
</script>
