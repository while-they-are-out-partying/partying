<template>
  <div>
    <PageHeader
      title="CSV Import History"
      subtitle="Audit trail of bulk question import batches and downloadable validation reports."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-upload" to="/admin/csv-import">
          New CSV Import
        </v-btn>
      </template>
    </PageHeader>

    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="batches" class="gp-table-compact">
        <template #item.status="{ item }">
          <StatusChip :status="item.status" />
        </template>
        <template #item.created_at="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.created_at) }}</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn size="x-small" variant="outlined" color="secondary" @click="openDetail(item.id)">
            Inspect
          </v-btn>
        </template>
      </v-data-table>
    </div>

    <v-dialog v-model="detailDialog" max-width="720">
      <v-card class="pa-5" v-if="selectedBatch">
        <h2 class="text-h6 font-weight-semibold mb-2">
          Batch #{{ selectedBatch.id }} — {{ selectedBatch.filename }}
        </h2>
        <div class="text-caption gp-text-muted mb-4">
          Imported {{ selectedBatch.imported_count }} / {{ selectedBatch.total_rows }} rows
          ({{ selectedBatch.duplicate_count }} duplicates, {{ selectedBatch.failed_count }} failed)
        </div>

        <div class="text-caption font-weight-semibold gp-text-muted mb-1">Column Mapping Used</div>
        <pre class="gp-mono pa-3 bg-background rounded border mb-4 overflow-x-auto">{{ JSON.stringify(selectedBatch.column_mapping, null, 2) }}</pre>

        <div v-if="selectedBatch.rejected_topics?.length" class="mb-4">
          <v-alert type="warning" variant="tonal" density="compact">
            <div class="font-weight-semibold mb-1">
              Topics Rejected (Minimum 10 Valid Questions Required)
            </div>
            <div v-for="rt in selectedBatch.rejected_topics" :key="rt.topic" class="text-caption">
              <strong>{{ rt.topic }}</strong>: {{ rt.valid_count }} / {{ rt.required_count }} valid question(s) — no questions from this topic were imported.
            </div>
          </v-alert>
        </div>

        <div v-if="selectedBatch.errors?.length">
          <div class="text-caption font-weight-semibold gp-text-muted mb-1">
            Row Validation Errors ({{ selectedBatch.errors.length }})
          </div>
          <v-table density="compact" class="border rounded mb-4">
            <thead>
              <tr>
                <th>Row #</th>
                <th>Status</th>
                <th>Topic</th>
                <th>Errors</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="err in selectedBatch.errors" :key="err.row_number">
                <td class="gp-mono">{{ err.row_number }}</td>
                <td><StatusChip :status="err.status" /></td>
                <td class="text-caption">{{ err.topic || '-' }}</td>
                <td class="text-caption">{{ (err.errors || []).join('; ') }}</td>
              </tr>
            </tbody>
          </v-table>
        </div>

        <div class="d-flex justify-end ga-2">
          <v-btn
            v-if="selectedBatch.errors?.length"
            variant="outlined"
            color="secondary"
            prepend-icon="mdi-download"
            @click="downloadCsv(selectedBatch.id)"
          >
            Download Errors CSV
          </v-btn>
          <v-btn color="primary" @click="detailDialog = false">Close</v-btn>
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
const batches = ref([])
const detailDialog = ref(false)
const selectedBatch = ref(null)
const tzLabel = getLocalTimezoneLabel()

const headers = [
  { title: 'Batch', key: 'id', width: 70 },
  { title: 'Filename', key: 'filename' },
  { title: 'Uploaded By', key: 'uploaded_by_email' },
  { title: 'Total', key: 'total_rows', width: 80 },
  { title: 'Imported', key: 'imported_count', width: 90 },
  { title: 'Duplicates', key: 'duplicate_count', width: 100 },
  { title: 'Failed', key: 'failed_count', width: 80 },
  { title: 'Status', key: 'status', width: 110 },
  { title: `Timestamp (${tzLabel})`, key: 'created_at' },
  { title: '', key: 'actions', sortable: false },
]

async function openDetail(id) {
  const { data } = await api.get(`/questions/import/history/${id}`)
  selectedBatch.value = data
  detailDialog.value = true
}

async function downloadCsv(id) {
  const res = await api.get(`/questions/import/history/${id}/errors-csv`, { responseType: 'blob' })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `import_errors_batch_${id}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await api.get('/questions/import/history')
    batches.value = data
  } finally {
    loading.value = false
  }
})
</script>
