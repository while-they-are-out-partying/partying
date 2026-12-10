<template>
  <v-chip :color="chipColor" variant="tonal" label>
    <v-icon v-if="icon" start size="14">{{ icon }}</v-icon>
    {{ label || status }}
  </v-chip>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  status: { type: String, required: true },
  label: { type: String, default: '' },
})

const STATUS_MAP = {
  valid: { color: 'success', icon: 'mdi-check-circle-outline' },
  approved: { color: 'success', icon: 'mdi-check-circle-outline' },
  authorized: { color: 'success', icon: 'mdi-shield-check-outline' },
  released: { color: 'success', icon: 'mdi-lock-open-check-outline' },
  retrieved: { color: 'success', icon: 'mdi-file-check-outline' },
  completed: { color: 'success', icon: 'mdi-check-outline' },
  active: { color: 'success', icon: 'mdi-check-circle-outline' },
  pending: { color: 'warning', icon: 'mdi-clock-outline' },
  pending_approval: { color: 'warning', icon: 'mdi-account-clock-outline' },
  generated: { color: 'primary', icon: 'mdi-file-document-outline' },
  assigned: { color: 'primary', icon: 'mdi-send-check-outline' },
  duplicate: { color: 'warning', icon: 'mdi-content-duplicate' },
  invalid: { color: 'error', icon: 'mdi-alert-circle-outline' },
  rejected: { color: 'error', icon: 'mdi-close-circle-outline' },
  inactive: { color: 'secondary', icon: 'mdi-minus-circle-outline' },
  exact_match: { color: 'error', icon: 'mdi-alert-decagram-outline' },
  modified_match: { color: 'warning', icon: 'mdi-file-compare' },
  possible_match: { color: 'primary', icon: 'mdi-help-circle-outline' },
  setter_memory_candidate: { color: 'warning', icon: 'mdi-account-alert-outline' },
  decoy_candidate: { color: 'secondary', icon: 'mdi-shield-alert-outline' },
  unmatched: { color: 'secondary', icon: 'mdi-minus-circle-outline' },
}

const chipColor = computed(() => STATUS_MAP[props.status]?.color || 'secondary')
const icon = computed(() => STATUS_MAP[props.status]?.icon || '')
</script>
