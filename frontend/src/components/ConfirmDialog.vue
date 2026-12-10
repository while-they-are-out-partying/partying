<template>
  <v-dialog v-model="open" max-width="440">
    <v-card class="pa-5">
      <div class="d-flex align-center ga-2 mb-2">
        <v-icon :color="confirmColor" size="22">{{ icon }}</v-icon>
        <span class="text-subtitle-1 font-weight-semibold">{{ title }}</span>
      </div>
      <p class="text-body-2 gp-text-muted mb-5">{{ message }}</p>
      <div class="d-flex justify-end ga-2">
        <v-btn variant="outlined" color="secondary" @click="open = false">Cancel</v-btn>
        <v-btn :color="confirmColor" :loading="loading" @click="$emit('confirm')">
          {{ confirmText }}
        </v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: 'Confirm Action' },
  message: { type: String, required: true },
  confirmText: { type: String, default: 'Confirm' },
  confirmColor: { type: String, default: 'primary' },
  icon: { type: String, default: 'mdi-alert-circle-outline' },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'confirm'])

const open = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})
</script>
