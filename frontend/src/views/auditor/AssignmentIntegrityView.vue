<template>
  <div>
    <PageHeader
      title="Assignment Integrity Verification"
      subtitle="Independently verify Ed25519 signatures and canonical hashes across all paper-to-center assignments."
    />

    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="assignments" class="gp-table-compact">
        <template #item.assignment_code="{ item }">
          <span class="gp-mono font-weight-semibold">{{ item.assignment_code }}</span>
        </template>
        <template #item.status="{ item }">
          <StatusChip :status="item.status" />
        </template>
        <template #item.integrity_valid="{ item }">
          <StatusChip
            :status="item.integrity_valid ? 'valid' : 'invalid'"
            :label="item.integrity_valid ? 'Signature Valid' : 'Tampered'"
          />
        </template>
        <template #item.integrity_hash="{ item }">
          <span class="gp-mono">{{ item.integrity_hash.slice(0, 18) }}...</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn size="x-small" variant="outlined" color="primary" @click="verifyOne(item.id)">
            Re-verify
          </v-btn>
        </template>
      </v-data-table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'

const auth = useAuthStore()
const loading = ref(false)
const assignments = ref([])

const headers = [
  { title: 'Assignment', key: 'assignment_code', width: 130 },
  { title: 'Paper', key: 'paper_code', width: 120 },
  { title: 'Center', key: 'center_name' },
  { title: 'Status', key: 'status', width: 140 },
  { title: 'Canonical Hash', key: 'integrity_hash', width: 160 },
  { title: 'Integrity', key: 'integrity_valid', width: 140 },
  { title: '', key: 'actions', sortable: false, width: 100 },
]

async function loadAll() {
  loading.value = true
  try {
    const { data } = await api.get('/papers/assignments/all')
    assignments.value = data
  } finally {
    loading.value = false
  }
}

async function verifyOne(id) {
  const { data } = await api.post(`/papers/assignments/${id}/verify`)
  auth.notify(
    data.valid ? `Assignment ${data.assignment_code} verified intact.` : `Integrity failure: ${data.reason}`,
    data.valid ? 'success' : 'error'
  )
}

onMounted(loadAll)
</script>
