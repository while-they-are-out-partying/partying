<template>
  <div>
    <PageHeader
      title="Paper Assignments & Time-Bound Release"
      subtitle="Assign encrypted papers to examination centers, verify integrity signatures, and authorize scheduled releases."
    />

    <!-- Assign Paper Form -->
    <div class="gp-section pa-5 mb-6">
      <h2 class="text-subtitle-1 font-weight-semibold mb-3">Assign Paper to Examination Center</h2>
      <v-form @submit.prevent="assignPaper">
        <v-row dense align="center">
          <v-col cols="12" sm="4">
            <v-select
              v-model="assignForm.paper_id"
              :items="papers"
              item-title="paper_code"
              item-value="id"
              label="Select Paper"
              hide-details
            />
          </v-col>
          <v-col cols="12" sm="4">
            <v-select
              v-model="assignForm.center_id"
              :items="centers"
              item-title="name"
              item-value="id"
              label="Select Examination Center"
              hide-details
            />
          </v-col>
          <v-col cols="12" sm="2">
            <v-text-field
              v-model="assignForm.release_local"
              :label="`Release Time (${tzLabel})`"
              type="datetime-local"
              hide-details
            />
          </v-col>
          <v-col cols="12" sm="2">
            <v-btn type="submit" color="primary" block :loading="saving">Assign</v-btn>
          </v-col>
        </v-row>
      </v-form>
      <div class="text-caption gp-text-muted mt-2">
        Tip: Set release time to current or past local time ({{ tzLabel }}) to demonstrate immediate release after 3-of-5 trustee approvals, or future local time to verify premature-release rejection. (Converted to UTC on the server.)
      </div>
    </div>

    <!-- Assignments Table -->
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
            :label="item.integrity_valid ? 'Verified' : 'Tampered'"
          />
        </template>
        <template #item.scheduled_release_at="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.scheduled_release_at) }}</span>
        </template>
        <template #item.actions="{ item }">
          <div class="d-flex ga-1">
            <v-btn size="x-small" variant="outlined" color="secondary" @click="checkReleaseStatus(item)">
              Status
            </v-btn>
            <v-btn
              size="x-small"
              color="primary"
              :disabled="item.status === 'released' || item.status === 'retrieved'"
              @click="authorizeRelease(item)"
            >
              Authorize
            </v-btn>
          </div>
        </template>
      </v-data-table>
    </div>

    <!-- Release Status & Compact Token Dialog -->
    <v-dialog v-model="statusDialog" max-width="620">
      <v-card class="pa-5" v-if="releaseStatusData">
        <h2 class="text-h6 font-weight-semibold mb-3">
          Release Gate Status — Paper #{{ releaseStatusData.paper_id }}
        </h2>
        <div
          v-for="req in releaseStatusData.requests"
          :key="req.release_request_id"
          class="pa-3 border rounded mb-3 bg-background"
        >
          <div class="d-flex justify-space-between align-center mb-2">
            <strong>{{ req.center_code }} — {{ req.center_name }}</strong>
            <StatusChip :status="req.status" />
          </div>
          <div class="text-body-2 mb-1">
            Trustee Approvals: <strong>{{ req.valid_approvals }} / {{ req.required_approvals }}</strong>
            (Shamir 3-of-5: {{ req.shamir_ready ? 'Ready' : 'Pending' }})
          </div>
          <div class="text-body-2 mb-1">
            Time-Release Gate: <strong>{{ req.time_gate_open ? 'Open' : `${formatDurationHms(req.seconds_until_release)} remaining` }}</strong>
          </div>
          <div v-if="req.compact_token_b64u" class="mt-2">
            <div class="text-caption font-weight-semibold">
              Compact CBOR Release Token ({{ req.compact_token_bytes }} bytes ≤ 200B):
            </div>
            <div class="gp-mono pa-2 bg-surface border rounded text-break mt-1">
              {{ req.compact_token_b64u }}
            </div>
          </div>
        </div>
        <div class="text-caption gp-text-muted mb-3">
          Time-Release Mode: {{ releaseStatusData.time_release_trust_assumptions?.mode }}
        </div>
        <div class="d-flex justify-end">
          <v-btn color="primary" @click="statusDialog = false">Close</v-btn>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import {
  formatDurationHms,
  formatLocalDateTime,
  getLocalTimezoneLabel,
  localDatetimeInputToUtcIso,
  toLocalDatetimeInputValue,
} from '@/utils/time'

const auth = useAuthStore()
const loading = ref(false)
const saving = ref(false)
const papers = ref([])
const centers = ref([])
const assignments = ref([])
const statusDialog = ref(false)
const releaseStatusData = ref(null)
const tzLabel = getLocalTimezoneLabel()

const assignForm = reactive({
  paper_id: null,
  center_id: null,
  release_local: toLocalDatetimeInputValue(new Date()),
})

const headers = [
  { title: 'Assignment', key: 'assignment_code', width: 130 },
  { title: 'Paper', key: 'paper_code', width: 120 },
  { title: 'Center', key: 'center_name' },
  { title: `Scheduled (${tzLabel})`, key: 'scheduled_release_at', width: 175 },
  { title: 'Status', key: 'status', width: 140 },
  { title: 'Integrity', key: 'integrity_valid', width: 110 },
  { title: 'Actions', key: 'actions', sortable: false, width: 175 },
]

async function loadAll() {
  loading.value = true
  try {
    const [pRes, cRes, aRes] = await Promise.all([
      api.get('/papers'),
      api.get('/users/centers'),
      api.get('/papers/assignments/all'),
    ])
    papers.value = pRes.data
    centers.value = cRes.data
    assignments.value = aRes.data
    if (papers.value.length && !assignForm.paper_id) assignForm.paper_id = papers.value[0].id
    if (centers.value.length && !assignForm.center_id) assignForm.center_id = centers.value[0].id
  } finally {
    loading.value = false
  }
}

async function assignPaper() {
  if (!assignForm.paper_id || !assignForm.center_id) return
  const scheduledUtcIso = localDatetimeInputToUtcIso(assignForm.release_local)
  if (!scheduledUtcIso) {
    auth.notify('Please enter a valid release date and time.', 'error')
    return
  }
  saving.value = true
  try {
    await api.post(`/papers/${assignForm.paper_id}/assign`, {
      center_id: assignForm.center_id,
      scheduled_release_at: scheduledUtcIso,
    })
    auth.notify('Paper assigned with Ed25519 integrity metadata.', 'success')
    await loadAll()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Assignment failed', 'error')
  } finally {
    saving.value = false
  }
}

async function checkReleaseStatus(item) {
  const { data } = await api.get(`/release/${item.paper_id}/status`, {
    params: { center_id: item.center_id },
  })
  releaseStatusData.value = data
  statusDialog.value = true
}

async function authorizeRelease(item) {
  try {
    const { data } = await api.post(`/release/${item.paper_id}/authorize`, {
      center_id: item.center_id,
    })
    auth.notify(
      `Release authorized! Compact CBOR token issued (${data.compact_token_bytes} bytes).`,
      'success'
    )
    await loadAll()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Authorization rejected', 'error')
  }
}

onMounted(loadAll)
</script>
