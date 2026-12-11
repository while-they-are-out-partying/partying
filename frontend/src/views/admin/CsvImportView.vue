<template>
  <div>
    <PageHeader
      title="Flexible CSV Question Import"
      subtitle="Import MCQ and MSQ questions from arbitrary CSV schemas with dynamic column mapping and transactional validation."
    >
      <template #actions>
        <v-btn variant="outlined" color="secondary" prepend-icon="mdi-download" @click="downloadTemplate">
          Sample CSV Template
        </v-btn>
        <v-btn variant="outlined" color="secondary" prepend-icon="mdi-history" to="/admin/import-history">
          Import History
        </v-btn>
      </template>
    </PageHeader>

    <!-- Step Indicator -->
    <div class="gp-section pa-4 mb-5">
      <div class="d-flex flex-wrap align-center ga-4">
        <div
          v-for="s in steps"
          :key="s.num"
          class="d-flex align-center ga-2"
          :class="step === s.num ? 'text-primary font-weight-semibold' : 'gp-text-muted'"
        >
          <v-avatar
            size="24"
            :color="step > s.num ? 'success' : step === s.num ? 'primary' : 'grey-lighten-2'"
          >
            <span class="text-caption text-white" v-if="step <= s.num">{{ s.num }}</span>
            <v-icon size="14" color="white" v-else>mdi-check</v-icon>
          </v-avatar>
          <span class="text-body-2">{{ s.label }}</span>
        </div>
      </div>
    </div>

    <!-- Step 1: Upload CSV -->
    <div v-if="step === 1" class="gp-section pa-6">
      <h2 class="text-subtitle-1 font-weight-semibold mb-2">Step 1: Upload CSV File</h2>
      <p class="text-body-2 gp-text-muted mb-4">
        Upload any UTF-8 or Latin-1 CSV file. Headers and column ordering are detected dynamically.
      </p>
      <v-file-input
        v-model="selectedFile"
        label="Select CSV file"
        accept=".csv,text/csv"
        prepend-icon="mdi-file-upload-outline"
        show-size
        class="mb-4"
      />
      <v-btn color="primary" :disabled="!selectedFile" :loading="loading" @click="parseUploadedCsv">
        Detect Headers & Preview Rows
      </v-btn>
    </div>

    <!-- Step 2 & 3: Column Mapping & Answer Rules -->
    <div v-if="step === 2" class="gp-section pa-6">
      <div class="d-flex justify-space-between align-center mb-4">
        <div>
          <h2 class="text-subtitle-1 font-weight-semibold">
            Step 2 & 3: Dynamic Column Mapping & Answer Rules
          </h2>
          <div class="text-caption gp-text-muted">
            Detected {{ parsed.headers.length }} columns and {{ parsed.total_rows }} rows ({{ parsed.encoding }}).
            Initial suggestions may be overridden freely.
          </div>
        </div>
        <v-btn variant="text" color="secondary" @click="step = 1">Change File</v-btn>
      </div>

      <!-- Raw Preview Table -->
      <div class="mb-5">
        <div class="text-caption font-weight-semibold gp-text-muted mb-2">
          Raw CSV Preview (First {{ parsed.preview_rows.length }} rows)
        </div>
        <v-table density="compact" class="border rounded">
          <thead>
            <tr>
              <th v-for="h in parsed.headers" :key="h" class="text-caption font-weight-semibold">
                {{ h }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in parsed.preview_rows" :key="idx">
              <td v-for="h in parsed.headers" :key="h" class="text-caption text-truncate" style="max-width: 180px;">
                {{ row[h] }}
              </td>
            </tr>
          </tbody>
        </v-table>
      </div>

      <v-alert v-if="mappingWarnings.length" type="warning" variant="tonal" class="mb-4">
        <div v-for="w in mappingWarnings" :key="w">{{ w }}</div>
      </v-alert>

      <!-- Mapping Grid -->
      <v-row dense class="mb-4">
        <v-col v-for="field in parsed.app_fields" :key="field.key" cols="12" sm="6" md="4">
          <v-select
            v-model="mapping[field.key]"
            :items="parsed.headers"
            :label="`${field.label}${field.required ? ' *' : ''}`"
            clearable
            hide-details="auto"
          />
        </v-col>
      </v-row>

      <v-divider class="my-4" />

      <div class="text-subtitle-2 font-weight-semibold mb-3">
        Import Defaults & Answer Interpretation
      </div>
      <v-row dense class="mb-5">
        <v-col cols="12" sm="3">
          <v-select
            v-model="config.default_question_type"
            :items="['MCQ', 'MSQ']"
            label="Default Type (if unmapped)"
            clearable
          />
        </v-col>
        <v-col cols="12" sm="3">
          <v-text-field
            v-model.number="config.default_difficulty"
            label="Default Difficulty (0 - 1)"
            type="number"
            step="0.05"
            min="0"
            max="1"
          />
        </v-col>
        <v-col cols="12" sm="3">
          <v-autocomplete
            v-model="config.default_setter_id"
            :items="setters"
            item-title="name"
            item-value="id"
            label="Default Setter (if unmapped)"
            clearable
          />
        </v-col>
        <v-col cols="12" sm="3">
          <v-select
            v-model="config.answer_format"
            :items="answerFormats"
            item-title="label"
            item-value="value"
            label="Answer Format Rule"
          />
        </v-col>
      </v-row>

      <div class="d-flex justify-end ga-2">
        <v-btn variant="outlined" color="secondary" @click="step = 1">Back</v-btn>
        <v-btn
          color="primary"
          :disabled="mappingWarnings.length > 0"
          :loading="loading"
          @click="runValidationPreview"
        >
          Validate & Preview Normalized Rows
        </v-btn>
      </div>
    </div>

    <!-- Step 4: Preview and Validation -->
    <div v-if="step === 3 && previewResult" class="gp-section pa-6">
      <div class="d-flex flex-wrap justify-space-between align-center mb-4 ga-3">
        <div>
          <h2 class="text-subtitle-1 font-weight-semibold">
            Step 4: Preview & Validation Results
          </h2>
          <div class="text-caption gp-text-muted">
            Inspect normalized MCQ/MSQ rows before committing anything to MySQL.
          </div>
        </div>
        <div class="d-flex ga-2">
          <StatusChip status="valid" :label="`Valid: ${previewResult.valid_count}`" />
          <StatusChip status="duplicate" :label="`Duplicates: ${previewResult.duplicate_count}`" />
          <StatusChip status="invalid" :label="`Invalid: ${previewResult.invalid_count}`" />
        </div>
      </div>

      <v-alert
        v-if="previewResult.rejected_topics?.length"
        type="warning"
        variant="tonal"
        class="mb-4"
      >
        <div class="font-weight-semibold mb-1">
          Topics Skipped (Minimum {{ previewResult.min_questions_per_topic || 10 }} Valid Questions Required)
        </div>
        <div v-for="rt in previewResult.rejected_topics" :key="rt.topic" class="text-body-2">
          <strong>{{ rt.topic }}</strong>: {{ rt.valid_count }} / {{ rt.required_count }} valid question(s) — no questions from this topic will be imported.
        </div>
      </v-alert>

      <v-data-table
        :headers="previewHeaders"
        :items="previewResult.rows"
        class="gp-table-compact mb-5"
        :items-per-page="15"
      >
        <template #item.status="{ item }">
          <StatusChip :status="item.status" />
        </template>
        <template #item.question_type="{ item }">
          <v-chip
            v-if="item.normalized.question_type"
            size="x-small"
            :color="item.normalized.question_type === 'MSQ' ? 'warning' : 'primary'"
            variant="tonal"
          >
            {{ item.normalized.question_type }}
          </v-chip>
        </template>
        <template #item.question_text="{ item }">
          <div style="max-width: 340px;" class="text-truncate">
            {{ item.normalized.question_text }}
          </div>
        </template>
        <template #item.correct_answers="{ item }">
          <span class="gp-mono">{{ (item.normalized.correct_answers || []).join(', ') }}</span>
        </template>
        <template #item.errors="{ item }">
          <span v-if="item.errors.length" class="text-caption text-error">
            {{ item.errors.join('; ') }}
          </span>
          <span v-else class="text-caption text-success">Ready</span>
        </template>
      </v-data-table>

      <div class="d-flex justify-space-between align-center">
        <v-btn variant="outlined" color="secondary" @click="step = 2">
          Adjust Mapping & Re-validate
        </v-btn>
        <v-btn
          :color="previewResult.valid_count > 0 ? 'primary' : 'warning'"
          :disabled="previewResult.total_rows === 0"
          :loading="loading"
          @click="commitImport"
        >
          {{
            previewResult.valid_count > 0
              ? `Confirm & Import ${previewResult.valid_count} Valid Questions`
              : 'Record Rejected Import in History (0 Valid)'
          }}
        </v-btn>
      </div>
    </div>

    <!-- Step 5: Import Summary -->
    <div v-if="step === 4 && commitResult" class="gp-section pa-6">
      <div class="d-flex align-center ga-2 mb-3">
        <v-icon :color="commitResult.imported_count > 0 ? 'success' : 'warning'" size="26">
          {{ commitResult.imported_count > 0 ? 'mdi-check-circle-outline' : 'mdi-alert-circle-outline' }}
        </v-icon>
        <h2 class="text-subtitle-1 font-weight-semibold mb-0">
          Step 5: {{ commitResult.imported_count > 0 ? 'Transactional Import Complete' : 'Import Rejected — Logged to History' }} (Batch #{{ commitResult.batch_id }})
        </h2>
      </div>

      <v-alert
        v-if="commitResult.rejected_topics?.length"
        type="warning"
        variant="tonal"
        class="mb-4"
      >
        <div class="font-weight-semibold mb-1">Topics Not Imported (&lt; 10 Valid Questions)</div>
        <div v-for="rt in commitResult.rejected_topics" :key="rt.topic" class="text-body-2">
          <strong>{{ rt.topic }}</strong>: {{ rt.valid_count }} / {{ rt.required_count }} valid question(s)
        </div>
      </v-alert>

      <v-row class="my-4">
        <v-col cols="6" sm="3">
          <div class="text-caption gp-text-muted">Total Rows</div>
          <div class="text-h6 font-weight-semibold">{{ commitResult.total_rows }}</div>
        </v-col>
        <v-col cols="6" sm="3">
          <div class="text-caption gp-text-muted">Imported</div>
          <div class="text-h6 font-weight-semibold text-success">{{ commitResult.imported_count }}</div>
        </v-col>
        <v-col cols="6" sm="3">
          <div class="text-caption gp-text-muted">Duplicates Skipped</div>
          <div class="text-h6 font-weight-semibold text-warning">{{ commitResult.duplicate_count }}</div>
        </v-col>
        <v-col cols="6" sm="3">
          <div class="text-caption gp-text-muted">Failed Rows</div>
          <div class="text-h6 font-weight-semibold text-error">{{ commitResult.failed_count }}</div>
        </v-col>
      </v-row>

      <div class="d-flex ga-2">
        <v-btn color="primary" to="/admin/questions">View Question Bank</v-btn>
        <v-btn
          v-if="commitResult.validation_errors?.length"
          variant="outlined"
          color="secondary"
          prepend-icon="mdi-download"
          @click="downloadErrorReport(commitResult.batch_id)"
        >
          Download Error Report CSV
        </v-btn>
        <v-btn variant="text" color="secondary" @click="resetWizard">Import Another File</v-btn>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'

const auth = useAuthStore()
const step = ref(1)
const loading = ref(false)
const selectedFile = ref(null)
const parsed = ref(null)
const setters = ref([])
const previewResult = ref(null)
const commitResult = ref(null)

const mapping = reactive({})
const config = reactive({
  default_question_type: null,
  default_difficulty: 0.5,
  default_setter_id: null,
  answer_format: 'auto_delimited',
})

const steps = [
  { num: 1, label: 'Upload CSV' },
  { num: 2, label: 'Map Columns & Rules' },
  { num: 3, label: 'Preview & Validate' },
  { num: 4, label: 'Commit Summary' },
]

const answerFormats = [
  { label: 'Auto Delimited (A, A,C, A;C, ["A","C"])', value: 'auto_delimited' },
  { label: 'Concatenated Letters (AC -> A, C)', value: 'concatenated_letters' },
  { label: 'Numeric (1-4 -> A-D)', value: 'numeric_1_to_4' },
]

const previewHeaders = [
  { title: 'Row #', key: 'row_number', width: 70 },
  { title: 'Status', key: 'status', width: 110 },
  { title: 'Type', key: 'question_type', width: 80 },
  { title: 'Question', key: 'question_text' },
  { title: 'Topic', key: 'normalized.topic', width: 150 },
  { title: 'Answers', key: 'correct_answers', width: 90 },
  { title: 'Validation Notes', key: 'errors' },
]

const mappingWarnings = computed(() => {
  if (!parsed.value) return []
  const warnings = []
  const req = ['question_text', 'option_a', 'option_b', 'option_c', 'option_d', 'correct_answers', 'topic']
  for (const r of req) {
    if (!mapping[r]) warnings.push(`Required application field '${r}' is not mapped.`)
  }
  if (!mapping.question_type && !config.default_question_type) {
    warnings.push("Map 'question_type' or select a Default Question Type.")
  }
  const seen = {}
  for (const [k, v] of Object.entries(mapping)) {
    if (v) {
      if (seen[v]) warnings.push(`CSV column '${v}' is mapped to both '${seen[v]}' and '${k}'.`)
      seen[v] = k
    }
  }
  return warnings
})

function getFileObj() {
  return Array.isArray(selectedFile.value) ? selectedFile.value[0] : selectedFile.value
}

async function parseUploadedCsv() {
  const f = getFileObj()
  if (!f) return
  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', f)
    const { data } = await api.post('/questions/import/parse', fd)
    parsed.value = data
    Object.keys(mapping).forEach((k) => delete mapping[k])
    Object.assign(mapping, data.suggested_mapping)
    if (setters.value.length && !config.default_setter_id) {
      config.default_setter_id = setters.value[0].id
    }
    step.value = 2
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to parse CSV', 'error')
  } finally {
    loading.value = false
  }
}

async function runValidationPreview() {
  const f = getFileObj()
  if (!f) return
  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', f)
    fd.append('mapping_json', JSON.stringify(mapping))
    fd.append('config_json', JSON.stringify(config))
    const { data } = await api.post('/questions/import/preview', fd)
    previewResult.value = data
    step.value = 3
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Validation failed', 'error')
  } finally {
    loading.value = false
  }
}

async function commitImport() {
  const f = getFileObj()
  if (!f) return
  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', f)
    fd.append('mapping_json', JSON.stringify(mapping))
    fd.append('config_json', JSON.stringify(config))
    const { data } = await api.post('/questions/import/commit', fd)
    commitResult.value = data
    step.value = 4
    auth.notify(
      data.imported_count > 0
        ? `Imported ${data.imported_count} questions into MySQL.`
        : 'No questions imported; validation errors recorded in Import History.',
      data.imported_count > 0 ? 'success' : 'warning'
    )
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Import commit failed', 'error')
  } finally {
    loading.value = false
  }
}

async function downloadTemplate() {
  const res = await api.get('/questions/import/template', { responseType: 'blob' })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = url
  a.download = 'ghostpaper_sample_questions.csv'
  a.click()
  URL.revokeObjectURL(url)
}

async function downloadErrorReport(batchId) {
  const res = await api.get(`/questions/import/history/${batchId}/errors-csv`, {
    responseType: 'blob',
  })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `import_errors_batch_${batchId}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

function resetWizard() {
  step.value = 1
  selectedFile.value = null
  parsed.value = null
  previewResult.value = null
  commitResult.value = null
}

onMounted(async () => {
  const { data } = await api.get('/users/setters')
  setters.value = data
})
</script>
