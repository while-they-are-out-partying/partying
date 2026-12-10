<template>
  <div>
    <PageHeader
      title="Administrator Overview"
      subtitle="Live examination ecosystem status from MySQL."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-file-plus-outline" to="/admin/papers">
          Generate Papers
        </v-btn>
        <v-btn variant="outlined" color="secondary" prepend-icon="mdi-file-delimited-outline" to="/admin/csv-import">
          Import CSV
        </v-btn>
      </template>
    </PageHeader>

    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4" />

    <div class="gp-section mb-6" v-if="overview">
      <v-row no-gutters>
        <v-col
          v-for="(item, idx) in metricList"
          :key="item.label"
          cols="6"
          sm="4"
          md="2"
          class="pa-4"
          :style="idx < metricList.length - 1 ? 'border-right: 1px solid #E5E7EB;' : ''"
        >
          <div class="text-caption gp-text-muted text-uppercase font-weight-medium">
            {{ item.label }}
          </div>
          <div class="text-h5 font-weight-semibold mt-1 text-on-surface">
            {{ item.value }}
          </div>
        </v-col>
      </v-row>
    </div>

    <div class="d-flex align-center justify-space-between mb-3">
      <h2 class="text-subtitle-1 font-weight-semibold">Recent Audit Events</h2>
      <v-btn variant="text" color="primary" size="small" to="/admin/audit">
        View Full Audit Chain
      </v-btn>
    </div>

    <div class="gp-section">
      <v-data-table
        :headers="auditHeaders"
        :items="overview?.recent_audit_events || []"
        class="gp-table-compact"
        hide-default-footer
      >
        <template #item.timestamp="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.timestamp) }}</span>
        </template>
        <template #item.action="{ item }">
          <v-chip size="x-small" color="primary" variant="tonal" label>{{ item.action }}</v-chip>
        </template>
        <template #no-data>
          <div class="py-6 text-center gp-text-muted">No audit events recorded yet.</div>
        </template>
      </v-data-table>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '@/services/api'
import PageHeader from '@/components/PageHeader.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const loading = ref(false)
const overview = ref(null)
const tzLabel = getLocalTimezoneLabel()

const auditHeaders = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Action', key: 'action' },
  { title: 'Actor', key: 'actor_email' },
  { title: 'Entity', key: 'entity_type' },
  { title: 'Entity ID', key: 'entity_id' },
  { title: `Timestamp (${tzLabel})`, key: 'timestamp' },
]

const metricList = computed(() => {
  const m = overview.value?.metrics || {}
  return [
    { label: 'Active Questions', value: m.total_questions ?? 0 },
    { label: 'Question Setters', value: m.total_setters ?? 0 },
    { label: 'Exam Centers', value: m.total_centers ?? 0 },
    { label: 'Generated Papers', value: m.total_papers ?? 0 },
    { label: 'Pending Approvals', value: m.pending_approvals ?? 0 },
    { label: 'Released Papers', value: m.released_papers ?? 0 },
  ]
})

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await api.get('/dashboard/overview')
    overview.value = data
  } finally {
    loading.value = false
  }
})
</script>
