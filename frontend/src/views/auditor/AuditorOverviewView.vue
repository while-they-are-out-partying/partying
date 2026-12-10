<template>
  <div>
    <PageHeader
      title="Auditor Overview"
      subtitle="Cryptographic audit log verification, assignment integrity checks, and leak attribution."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-shield-search" to="/auditor/audit">
          Verify Audit Chain
        </v-btn>
        <v-btn variant="outlined" color="secondary" prepend-icon="mdi-magnify-scan" to="/auditor/leaks">
          Investigate Leak
        </v-btn>
      </template>
    </PageHeader>

    <div class="gp-section mb-6" v-if="overview">
      <v-row no-gutters>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Audit Log Events</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.total_audit_logs }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Signed Checkpoints</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.signed_checkpoints }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Paper Assignments</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.total_assignments }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4">
          <div class="text-caption gp-text-muted text-uppercase">Leak Reports</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ overview.metrics.leak_reports }}</div>
        </v-col>
      </v-row>
    </div>

    <div class="gp-section pa-5">
      <h2 class="text-subtitle-1 font-weight-semibold mb-2">Independent Verification Scope</h2>
      <p class="text-body-2 gp-text-muted mb-0">
        Inspect SHA-256 hash links across all system mutations, validate Ed25519 signed checkpoints,
        verify assignment integrity signatures, and investigate suspected examination leaks with question-level statistical evidence.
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
