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
          @click="openTamperDialog()"
        >
          Simulate Tampering
        </v-btn>
        <v-btn
          variant="outlined"
          color="success"
          prepend-icon="mdi-restore"
          :disabled="!hasActiveTampering"
          :loading="reverting"
          @click="revertTamper"
        >
          Revert Tampering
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
        <div v-if="verifyResult.first_failure_log_id">
          <strong>First Failure:</strong> AuditLog #{{ verifyResult.first_failure_log_id }}
        </div>
        <div v-else-if="verifyResult.checkpoint_failures?.length">
          <strong>First Failure:</strong> AuditCheckpoint #{{ verifyResult.checkpoint_failures[0].checkpoint_id }}
        </div>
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
          <span class="gp-mono">{{ formatLocalDateTime(item.timestamp) }}</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn
            size="x-small"
            variant="text"
            color="warning"
            prepend-icon="mdi-alert-outline"
            @click="openTamperDialog(item.id)"
          >
            Tamper
          </v-btn>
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

    <v-dialog v-model="tamperDialog" max-width="540">
      <v-card class="pa-5">
        <div class="d-flex align-center ga-2 mb-2">
          <v-icon color="warning" size="22">mdi-alert-outline</v-icon>
          <span class="text-subtitle-1 font-weight-semibold">Simulate Audit Tampering</span>
        </div>
        <p class="text-body-2 gp-text-muted mb-4">
          Choose where in the audit chain or signed checkpoints to inject an unauthorized modification without re-hashing or re-signing. Run 'Verify Hash Chain' afterward (or let it auto-verify) to observe detection.
        </p>

        <v-select
          v-model="tamperForm.spot"
          :items="tamperSpotOptions"
          label="Tampering Spot"
          class="mb-3"
          hide-details
        />

        <template v-if="tamperForm.spot === 'specific_log'">
          <v-select
            v-model="tamperForm.logId"
            :items="logOptions"
            label="Pick Audit Log (current page)"
            clearable
            class="mb-3"
            hide-details
          />
          <v-text-field
            v-model="tamperForm.logId"
            label="Or Enter Any Audit Log ID"
            type="number"
            min="1"
            class="mb-3"
            hide-details
          />
        </template>

        <template v-if="tamperForm.spot === 'checkpoint'">
          <v-select
            v-model="tamperForm.checkpointId"
            :items="checkpointOptions"
            label="Target Signed Checkpoint"
            class="mb-3"
            hide-details
          />
        </template>

        <v-select
          v-else
          v-model="tamperForm.tamperField"
          :items="tamperFieldOptions"
          label="Tampering Method"
          class="mb-4"
          hide-details
        />

        <div class="d-flex justify-end ga-2 mt-2">
          <v-btn variant="outlined" color="secondary" @click="tamperDialog = false">Cancel</v-btn>
          <v-btn color="warning" :loading="tampering" @click="simulateTamper">
            Simulate Tamper
          </v-btn>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const auth = useAuthStore()
const loading = ref(false)
const verifying = ref(false)
const tampering = ref(false)
const reverting = ref(false)
const hasActiveTampering = ref(false)
const tamperDialog = ref(false)
const logs = ref([])
const checkpoints = ref([])
const total = ref(0)
const page = ref(1)
const verifyResult = ref(null)
const tzLabel = getLocalTimezoneLabel()

const tamperForm = reactive({
  spot: 'random_log',
  logId: null,
  checkpointId: null,
  tamperField: 'metadata',
})

const tamperSpotOptions = [
  { title: 'Random Audit Log (excluding seeding)', value: 'random_log' },
  { title: 'Latest Audit Log', value: 'latest_log' },
  { title: 'Middle Audit Log', value: 'middle_log' },
  { title: 'Specific Audit Log ID', value: 'specific_log' },
  { title: 'Earliest Audit Log (Seeding)', value: 'earliest_log' },
  { title: 'Signed Checkpoint (Ed25519)', value: 'checkpoint' },
]

const tamperFieldOptions = [
  { title: 'Alter Event Metadata (JSON)', value: 'metadata' },
  { title: 'Alter Action Name', value: 'action' },
  { title: 'Corrupt Previous Hash Link', value: 'prev_hash' },
  { title: 'Corrupt Current Event Hash', value: 'current_hash' },
]

const logOptions = computed(() =>
  logs.value.map((l) => ({
    title: `#${l.id} — ${l.action} (${l.entity_type}${l.entity_id ? `:${l.entity_id}` : ''})`,
    value: l.id,
  }))
)

const checkpointOptions = computed(() => [
  { title: 'Random Signed Checkpoint', value: null },
  ...checkpoints.value.map((cp) => ({
    title: `Checkpoint #${cp.id} (up to Log #${cp.last_log_id}, ${cp.event_count} events)`,
    value: cp.id,
  })),
])

const headers = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Action', key: 'action', width: 170 },
  { title: 'Actor', key: 'actor_email' },
  { title: 'Entity', key: 'entity_type', width: 140 },
  { title: 'Entity ID', key: 'entity_id', width: 100 },
  { title: 'Prev Hash', key: 'prev_hash', width: 130 },
  { title: 'Current Hash', key: 'current_hash', width: 150 },
  { title: `Local Time (${tzLabel})`, key: 'timestamp', width: 175 },
  { title: 'Actions', key: 'actions', sortable: false, width: 100 },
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

async function loadTamperStatus() {
  try {
    const { data } = await api.get('/audit/tamper-status')
    hasActiveTampering.value = Boolean(data.has_active_tampering)
  } catch {
    hasActiveTampering.value = false
  }
}

async function runVerification() {
  verifying.value = true
  try {
    const { data } = await api.post('/audit/verify')
    verifyResult.value = data
    const failTarget = data.first_failure_log_id
      ? `Log #${data.first_failure_log_id}`
      : data.checkpoint_failures?.length
        ? `Checkpoint #${data.checkpoint_failures[0].checkpoint_id}`
        : 'audit verification'
    auth.notify(
      data.valid ? 'Audit chain verified intact.' : `Integrity failure at ${failTarget}`,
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

async function openTamperDialog(presetLogId = null) {
  if (presetLogId !== null) {
    tamperForm.spot = 'specific_log'
    tamperForm.logId = presetLogId
  } else {
    tamperForm.spot = 'random_log'
    tamperForm.logId = logs.value[0]?.id ?? null
  }
  tamperForm.checkpointId = null
  tamperDialog.value = true
  try {
    const { data } = await api.get('/audit/checkpoints')
    checkpoints.value = data
  } catch {
    checkpoints.value = []
  }
}

async function simulateTamper() {
  let payload = {}
  if (tamperForm.spot === 'checkpoint') {
    payload = {
      target_type: 'checkpoint',
      checkpoint_id: tamperForm.checkpointId || null,
      strategy: 'random',
    }
  } else if (tamperForm.spot === 'specific_log') {
    const parsedId = Number(tamperForm.logId)
    if (!Number.isInteger(parsedId) || parsedId <= 0) {
      auth.notify('Please select or enter a valid positive Audit Log ID.', 'error')
      return
    }
    payload = {
      target_type: 'log',
      log_id: parsedId,
      tamper_field: tamperForm.tamperField,
    }
  } else {
    const strategyMap = {
      random_log: 'random',
      latest_log: 'latest',
      middle_log: 'middle',
      earliest_log: 'earliest',
    }
    payload = {
      target_type: 'log',
      strategy: strategyMap[tamperForm.spot] || 'random',
      tamper_field: tamperForm.tamperField,
    }
  }

  tampering.value = true
  try {
    const { data } = await api.post('/audit/simulate-tampering', payload)
    tamperDialog.value = false
    auth.notify(data.message, 'warning')
    await loadTamperStatus()
    await runVerification()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Tamper simulation failed', 'error')
  } finally {
    tampering.value = false
  }
}

async function revertTamper() {
  reverting.value = true
  try {
    const { data } = await api.post('/audit/revert-tampering')
    auth.notify(data.message, 'success')
    await loadTamperStatus()
    await runVerification()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to revert tampering', 'error')
  } finally {
    reverting.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadLogs(1), loadTamperStatus()])
  await runVerification()
})
</script>
