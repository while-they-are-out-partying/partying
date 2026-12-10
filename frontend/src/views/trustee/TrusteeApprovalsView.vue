<template>
  <div>
    <PageHeader
      title="Trustee Release Approvals"
      subtitle="Approve or reject examination release requests with bound Ed25519 digital signatures."
    />

    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4" />

    <div v-if="!loading && !requests.length" class="gp-section pa-8 text-center gp-text-muted">
      No release requests found. Ask an Administrator to assign a paper to an examination center first.
    </div>

    <div
      v-for="req in requests"
      :key="req.id"
      class="gp-section pa-5 mb-4"
    >
      <div class="d-flex flex-wrap justify-space-between align-center ga-3 mb-3">
        <div>
          <div class="d-flex align-center ga-2">
            <span class="gp-mono font-weight-semibold">{{ req.request_code }}</span>
            <StatusChip :status="req.status" />
          </div>
          <div class="text-subtitle-1 font-weight-semibold mt-1">
            {{ req.paper_code }} — {{ req.paper_title }}
          </div>
          <div class="text-body-2 gp-text-muted">
            Center: {{ req.center_code }} ({{ req.center_name }}, {{ req.center_location }}) |
            Scheduled ({{ tzLabel }}): <span class="gp-mono">{{ formatLocalDateTime(req.scheduled_release_at) }}</span>
          </div>
        </div>

        <div class="text-right">
          <div class="text-caption gp-text-muted">Quorum Progress</div>
          <div class="text-h6 font-weight-semibold">
            {{ req.valid_approvals_count }} / {{ req.required_approvals }}
          </div>
        </div>
      </div>

      <v-progress-linear
        :model-value="Math.min(100, (req.valid_approvals_count / req.required_approvals) * 100)"
        :color="req.valid_approvals_count >= req.required_approvals ? 'success' : 'primary'"
        height="6"
        rounded
        class="mb-4"
      />

      <div class="d-flex flex-wrap justify-space-between align-center ga-3">
        <div class="d-flex flex-wrap ga-2">
          <v-chip
            v-for="app in req.approvals"
            :key="app.id"
            :color="app.decision === 'approve' ? 'success' : 'error'"
            variant="tonal"
          >
            Share #{{ app.share_index }} ({{ app.trustee_name }}): {{ app.decision }}
          </v-chip>
          <span v-if="!req.approvals.length" class="text-caption gp-text-muted">
            No trustee signatures recorded yet.
          </span>
        </div>

        <div v-if="req.my_decision" class="d-flex align-center ga-2">
          <StatusChip
            :status="req.my_decision.decision === 'approve' ? 'approved' : 'rejected'"
            :label="`You voted: ${req.my_decision.decision}`"
          />
        </div>
        <div v-else class="d-flex ga-2">
          <v-btn
            color="success"
            prepend-icon="mdi-check-decagram-outline"
            :loading="actingId === req.id"
            @click="submitDecision(req.id, 'approve')"
          >
            Sign & Approve
          </v-btn>
          <v-btn
            variant="outlined"
            color="error"
            prepend-icon="mdi-close-circle-outline"
            :loading="actingId === req.id"
            @click="submitDecision(req.id, 'reject')"
          >
            Reject
          </v-btn>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const auth = useAuthStore()
const tzLabel = getLocalTimezoneLabel()
const loading = ref(false)
const actingId = ref(null)
const requests = ref([])

async function loadRequests() {
  loading.value = true
  try {
    const { data } = await api.get('/trustees/approvals')
    requests.value = data
  } finally {
    loading.value = false
  }
}

async function submitDecision(reqId, decision) {
  actingId.value = reqId
  try {
    const { data } = await api.post(`/trustees/approvals/${reqId}/${decision}`, {})
    auth.notify(
      `Recorded Ed25519 ${decision} signature (${data.valid_approvals_count}/${data.required_approvals}).`,
      'success'
    )
    await loadRequests()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Decision failed', 'error')
  } finally {
    actingId.value = null
  }
}

onMounted(loadRequests)
</script>
