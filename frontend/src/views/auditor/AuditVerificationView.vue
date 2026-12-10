<template>
  <div>
    <PageHeader
      title="Audit Log & Tamper Verification"
      subtitle="Verify the SHA-256 hash chain and Ed25519 signed audit checkpoints."
    >
      <template #actions>
        <v-btn
          variant="outlined"
          color="warning"
          prepend-icon="mdi-alert-outline"
          :loading="tampering"
          @click="confirmTamper = true"
        >
          Simulate Tampering
        </v-btn>
        <v-btn
          variant="outlined"
          color="secondary"
          prepend-icon="mdi-bookmark-check-outline"
          @click="createCheckpoint"
        >
          Seal Checkpoint
        </v-btn>
        <v-btn
          color="primary"
          prepend-icon="mdi-shield-check-outline"
          :loading="verifying"
          @click="runVerification"
        >
          Verify Hash Chain
        </v-btn>
      </template>
    </PageHeader>

    <!-- Verification Result Banner -->
    <div v-if="verifyResult" class="gp-section pa-5 mb-6">
      <div class="d-flex flex-wrap justify-space-between align-center ga-3 mb-3">
        <div class="d-flex align-center ga-2">
          <v-icon :color="verifyResult.valid ? 'success' : 'error'" size="26">
            {{ verifyResult.valid ? 'mdi-shield-check' : 'mdi-shield-alert' }}
          </v-icon>
          <div>
            <h2 class="text-subtitle-1 font-weight-semibold mb-0">
              {{ verifyResult.valid ? 'Audit Hash Chain & Checkpoints Verified' : 'Integrity Failure Detected' }}
            </h2>
            <div class="text-caption gp-text-muted">
              Verified {{ verifyResult.total_logs }} audit logs and {{ verifyResult.total_checkpoints }} signed checkpoint(s).
            </div>
          </div>
        </div>
        <StatusChip :status="verifyResult.valid ? 'valid' : 'invalid'" :label="verifyResult.valid ? 'Intact' : 'Compromised'" />
      </div>

      <v-alert v-if="!verifyResult.valid" type="error" variant="tonal" class="mb-4">
        <div><strong>First Failure:</strong> AuditLog #{{ verifyResult.first_failure_log_id }}</div>
        <div><strong>Reason:</strong> {{ verifyResult.failure_reason }}</div>
        <div><strong>Affected Events Count:</strong> {{ verifyResult.affected_count }}</div>
      </v-alert>

      <div v-if="verifyResult.affected_events?.length" class="mb-4">
        <div class="text-caption font-weight-semibold gp-text-muted mb-2">
          Affected Events (First 50)
        </div>
        <v-table density="compact" class="border rounded">
          <thead>
            <tr>
              <th>Log ID</th>
              <th>Action</th>
              <th>Entity</th>
              <th>Failure Detail</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="ev in verifyResult.affected_events" :key="ev.id">
              <td class="gp-mono">#{{ ev.id }}</td>
              <td>{{ ev.action }}</td>
              <td>{{ ev.entity_type }}:{{ ev.entity_id }}</td>
              <td class="text-caption text-error">{{ ev.reason }}</td>
            </tr>
          </tbody>
        </v-table>
      </div>

      <div v-if="verifyResult.checkpoint_failures?.length" class="mb-3">
        <v-alert type="warning" variant="tonal" density="compact">
          Checkpoint Verification Failures: {{ verifyResult.checkpoint_failures.map((c) => `#${c.checkpoint_id}: ${c.reason}`).join(' | ') }}
        </v-alert>
      </div>

      <div class="text-caption gp-text-muted">
        <strong>Trust Assumption Note:</strong> {{ verifyResult.security_note }}
      </div>
    </div>

    <!-- Audit Logs Table -->
    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="logs" class="gp-table-compact" hide-default-footer>
        <template #item.action="{ item }">
          <v-chip size="x-small" color="primary" variant="tonal" label>{{ item.action }}</v-chip>
        </template>
        <template #item.current_hash="{ item }">
          <span class="gp-mono">{{ item.current_hash.slice(0, 16) }}...</span>
        </template>
        <template #item.prev_hash="{ item }">
          <span class="gp-mono gp-text-muted">{{ item.prev_hash.slice(0, 12) }}...</span>
        </template>
        <template #item.timestamp="{ item }">
          <span class="gp-mono">{{ item.timestamp?.replace('T', ' ').slice(0, 19) }}Z</span>
        </template>
      </v-data-table>

      <div class="d-flex justify-center py-3" style="border-top: 1px solid #E5E7EB;">
        <v-pagination
          v-model="page"
          :length="Math.max(1, Math.ceil(total / 25))"
          density="compact"
          @update:model-value="loadLogs"
        />
      </div>
    </div>

    <ConfirmDialog
      v-model="confirmTamper"
      title="Demonstrate Tampering Detection"
      message="This demo action modifies metadata on the earliest AuditLog row directly in MySQL without updating the SHA-256 chain. Run 'Verify Hash Chain' afterward to observe tamper detection."
      confirm-text="Simulate Tamper"
      confirm-color="warning"
      :loading="tampering"
      @confirm="simulateTamper"
    />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'

const auth = useAuthStore()
const loading = ref(false)
const verifying = ref(false)
const tampering = ref(false)
const confirmTamper = ref(false)
const logs = ref([])
const total = ref(0)
const page = ref(1)
const verifyResult = ref(null)

const headers = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Action', key: 'action', width: 170 },
  { title: 'Actor', key: 'actor_email' },
  { title: 'Entity', key: 'entity_type', width: 140 },
  { title: 'Entity ID', key: 'entity_id', width: 100 },
  { title: 'Prev Hash', key: 'prev_hash', width: 130 },
  { title: 'Current Hash', key: 'current_hash', width: 150 },
  { title: 'UTC Time', key: 'timestamp', width: 170 },
]

async function loadLogs(p = page.value) {
  page.value = p
  loading.value = true
  try {
    const { data } = await api.get('/audit/logs', { params: { page: page.value, page_size: 25 } })
    logs.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function runVerification() {
  verifying.value = true
  try {
    const { data } = await api.post('/audit/verify')
    verifyResult.value = data
    auth.notify(
      data.valid ? 'Audit chain verified intact.' : `Integrity failure at Log #${data.first_failure_log_id}`,
      data.valid ? 'success' : 'error'
    )
    await loadLogs()
  } finally {
    verifying.value = false
  }
}

async function createCheckpoint() {
  const { data } = await api.post('/audit/checkpoints')
  auth.notify(`Signed Ed25519 checkpoint #${data.id} created.`, 'success')
  await loadLogs()
}

async function simulateTamper() {
  tampering.value = true
  try {
    const { data } = await api.post('/audit/simulate-tampering', {})
    confirmTamper.value = false
    auth.notify(data.message, 'warning')
    await runVerification()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Tamper simulation failed', 'error')
  } finally {
    tampering.value = false
  }
}

onMounted(async () => {
  await loadLogs(1)
  await runVerification()
})
</script>
