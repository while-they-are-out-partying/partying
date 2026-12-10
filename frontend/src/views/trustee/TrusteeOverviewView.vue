<template>
  <div>
    <PageHeader
      title="Trustee Overview"
      subtitle="3-of-5 Shamir Secret Sharing authority and Ed25519 release approval status."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-draw-pen" to="/trustee/approvals">
          Review Pending Approvals
        </v-btn>
      </template>
    </PageHeader>

    <div class="gp-section mb-6" v-if="overview">
      <v-row no-gutters>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Shamir Share Index</div>
          <div class="text-h5 font-weight-semibold mt-1">#{{ overview.metrics.share_index }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Quorum Policy</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.threshold }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Pending Requests</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.pending_requests }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4">
          <div class="text-caption gp-text-muted text-uppercase">My Decisions</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.my_submitted_decisions }}</div>
        </v-col>
      </v-row>
    </div>

    <div class="gp-section pa-5">
      <h2 class="text-subtitle-1 font-weight-semibold mb-2">Cryptographic Release Safeguards</h2>
      <p class="text-body-2 gp-text-muted mb-0">
        Every approval you submit creates an Ed25519 signature strictly bound to the target
        <span class="gp-mono">paper_id | center_id | release_request_id | trustee_id | decision | timestamp</span>.
        Once 3 distinct valid approvals are verified, the Shamir secret is reconstructed and combined via HKDF-SHA256 with the Time-Release secret when the scheduled UTC release time arrives.
      </p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import PageHeader from '@/components/PageHeader.vue'

const overview = ref(null)

onMounted(async () => {
  const { data } = await api.get('/dashboard/overview')
  overview.value = data
})
</script>
