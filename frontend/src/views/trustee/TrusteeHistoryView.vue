<template>
  <div>
    <PageHeader
      title="Trustee Approval History & Signature Verification"
      subtitle="Verify Ed25519 signatures and bound release payloads for historical decisions."
    />

    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="history" class="gp-table-compact">
        <template #item.decision="{ item }">
          <StatusChip :status="item.decision === 'approve' ? 'approved' : 'rejected'" :label="item.decision" />
        </template>
        <template #item.signature_valid="{ item }">
          <StatusChip
            :status="item.signature_valid ? 'valid' : 'invalid'"
            :label="item.signature_valid ? 'Ed25519 Valid' : 'Invalid'"
          />
        </template>
        <template #item.approved_at="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.approved_at) }}</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn size="x-small" variant="outlined" color="primary" @click="verifySig(item.id)">
            Verify Signature
          </v-btn>
        </template>
      </v-data-table>
    </div>

    <v-dialog v-model="verifyDialog" max-width="640">
      <v-card class="pa-5" v-if="verifyResult">
        <div class="d-flex align-center ga-2 mb-3">
          <v-icon :color="verifyResult.signature_valid ? 'success' : 'error'">
            {{ verifyResult.signature_valid ? 'mdi-shield-check-outline' : 'mdi-shield-alert-outline' }}
          </v-icon>
          <h2 class="text-h6 font-weight-semibold mb-0">
            Signature Verification {{ verifyResult.signature_valid ? 'Passed' : 'Failed' }}
          </h2>
        </div>
        <div class="text-caption gp-text-muted mb-1">Bound Approval Payload</div>
        <div class="gp-mono pa-2 bg-background border rounded mb-3 text-break">
          {{ verifyResult.payload_message }}
        </div>
        <div class="text-caption gp-text-muted mb-1">Trustee Ed25519 Public Key</div>
        <div class="gp-mono pa-2 bg-background border rounded mb-4 text-break">
          {{ verifyResult.public_key_b64 }}
        </div>
        <div class="d-flex justify-end">
          <v-btn color="primary" @click="verifyDialog = false">Close</v-btn>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const loading = ref(false)
const history = ref([])
const verifyDialog = ref(false)
const verifyResult = ref(null)
const tzLabel = getLocalTimezoneLabel()

const headers = [
  { title: 'Request', key: 'request_code', width: 130 },
  { title: 'Paper', key: 'paper_code', width: 120 },
  { title: 'Center', key: 'center_code', width: 130 },
  { title: 'Decision', key: 'decision', width: 110 },
  { title: 'Signature', key: 'signature_valid', width: 130 },
  { title: `Timestamp (${tzLabel})`, key: 'approved_at' },
  { title: '', key: 'actions', sortable: false, width: 140 },
]

async function verifySig(id) {
  const { data } = await api.post(`/trustees/verify-signature/${id}`)
  verifyResult.value = data
  verifyDialog.value = true
}

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await api.get('/trustees/approval-history')
    history.value = data
  } finally {
    loading.value = false
  }
})
</script>
