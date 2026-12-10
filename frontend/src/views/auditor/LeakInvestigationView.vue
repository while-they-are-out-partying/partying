<template>
  <div>
    <PageHeader
      title="Intelligent Leak Detection & Attribution"
      subtitle="Analyze suspected leaked exam content via text normalization, RapidFuzz, and TF-IDF cosine similarity."
    />

    <!-- Upload / Input Section -->
    <div class="gp-section pa-5 mb-6">
      <v-form @submit.prevent="analyzeLeak">
        <v-row dense>
          <v-col cols="12" md="6">
            <v-text-field v-model="title" label="Investigation Case Title" required class="mb-2" />
            <v-textarea
              v-model="rawText"
              label="Paste Suspected Leaked Questions (numbered or blank-line separated)"
              rows="6"
              placeholder="1. In an enterprise assessment platform scenario...&#10;2. Which statement describes..."
            />
          </v-col>
          <v-col cols="12" md="6">
            <v-file-input
              v-model="leakFile"
              label="Or Upload CSV / TXT Leak File"
              accept=".csv,.txt"
              prepend-icon="mdi-file-upload-outline"
              show-size
              class="mb-2"
            />
            <v-text-field
              v-model="questionColumn"
              label="CSV Question Column (optional auto-detect)"
              class="mb-2"
            />
            <div class="text-caption font-weight-semibold gp-text-muted mb-2">
              Configurable Similarity Thresholds
            </div>
            <v-row dense>
              <v-col cols="3">
                <v-text-field v-model.number="thresholds.exact" label="Exact" type="number" step="0.01" min="0.5" max="1" />
              </v-col>
              <v-col cols="3">
                <v-text-field v-model.number="thresholds.modified" label="Modified" type="number" step="0.02" min="0.3" max="0.99" />
              </v-col>
              <v-col cols="3">
                <v-text-field v-model.number="thresholds.possible" label="Possible" type="number" step="0.02" min="0.2" max="0.95" />
              </v-col>
              <v-col cols="3">
                <v-text-field v-model.number="thresholds.decoy" label="Decoy" type="number" step="0.02" min="0.1" max="0.9" />
              </v-col>
            </v-row>
          </v-col>
        </v-row>
        <div class="d-flex justify-end mt-2">
          <v-btn type="submit" color="primary" :loading="analyzing" prepend-icon="mdi-magnify-scan">
            Run Leak Attribution Analysis
          </v-btn>
        </div>
      </v-form>
    </div>

    <!-- Active Investigation Report -->
    <div v-if="activeReport" class="mb-6">
      <div class="d-flex justify-space-between align-center mb-3">
        <div>
          <h2 class="text-h6 font-weight-semibold">
            {{ activeReport.report_code }} — {{ activeReport.title }}
          </h2>
          <div class="text-caption gp-text-muted">
            Source: {{ activeReport.source_type.toUpperCase() }} | Analyzed {{ activeReport.total_leaked_questions }} question(s)
          </div>
        </div>
        <v-chip
          v-if="activeReport.summary?.is_mixed_source"
          color="warning"
          variant="tonal"
          label
        >
          Mixed-Source Leak Detected
        </v-chip>
      </div>

      <v-alert type="info" variant="tonal" density="compact" class="mb-4">
        {{ activeReport.summary?.uncertainty_notice }}
      </v-alert>

      <!-- Match Summary Strip -->
      <div class="gp-section mb-5">
        <v-row no-gutters>
          <v-col cols="6" sm="2" class="pa-4" style="border-right: 1px solid #E5E7EB;">
            <div class="text-caption gp-text-muted">Total Input</div>
            <div class="text-h6 font-weight-semibold">{{ activeReport.total_leaked_questions }}</div>
          </v-col>
          <v-col cols="6" sm="2" class="pa-4" style="border-right: 1px solid #E5E7EB;">
            <div class="text-caption gp-text-muted">Exact Matches</div>
            <div class="text-h6 font-weight-semibold text-error">{{ activeReport.exact_matches }}</div>
          </v-col>
          <v-col cols="6" sm="2" class="pa-4" style="border-right: 1px solid #E5E7EB;">
            <div class="text-caption gp-text-muted">Modified (~10%)</div>
            <div class="text-h6 font-weight-semibold text-warning">{{ activeReport.modified_matches }}</div>
          </v-col>
          <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
            <div class="text-caption gp-text-muted">Possible / Setter Memory</div>
            <div class="text-h6 font-weight-semibold text-primary">{{ activeReport.possible_matches }}</div>
          </v-col>
          <v-col cols="12" sm="3" class="pa-4">
            <div class="text-caption gp-text-muted">Unmatched / Decoys</div>
            <div class="text-h6 font-weight-semibold">{{ activeReport.unmatched_count }}</div>
          </v-col>
        </v-row>
      </div>

      <!-- Source Papers & Chart -->
      <v-row dense class="mb-5">
        <v-col cols="12" md="7">
          <div class="gp-section pa-4 h-100">
            <h3 class="text-subtitle-2 font-weight-semibold mb-3">Suspected Source Papers</h3>
            <v-table density="compact" v-if="activeReport.summary?.suspected_papers?.length">
              <thead>
                <tr>
                  <th>Paper</th>
                  <th>Exact</th>
                  <th>Modified</th>
                  <th>Possible</th>
                  <th>Contribution %</th>
                  <th>Assigned Centers</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="sp in activeReport.summary.suspected_papers" :key="sp.paper_id">
                  <td class="gp-mono font-weight-semibold">{{ sp.paper_code }}</td>
                  <td>{{ sp.exact_matches }}</td>
                  <td>{{ sp.modified_matches }}</td>
                  <td>{{ sp.possible_matches }}</td>
                  <td><strong>{{ sp.contribution_pct }}%</strong></td>
                  <td class="text-caption">
                    {{ sp.assigned_centers.map((c) => c.center_code).join(', ') || 'Unassigned' }}
                  </td>
                </tr>
              </tbody>
            </v-table>
            <div v-else class="text-body-2 gp-text-muted py-4">
              No generated papers strongly attributed. Check setter-memory candidates below.
            </div>
          </div>
        </v-col>

        <v-col cols="12" md="5">
          <div class="gp-section pa-4 h-100">
            <h3 class="text-subtitle-2 font-weight-semibold mb-3">Paper Attribution Breakdown</h3>
            <BarChart v-if="paperChartData.labels.length" :chart-data="paperChartData" />
            <div v-else class="text-body-2 gp-text-muted py-8 text-center">
              No paper attribution chart data available.
            </div>
          </div>
        </v-col>
      </v-row>

      <!-- Suspected Setters & Affected Centers -->
      <v-row dense class="mb-5">
        <v-col cols="12" md="6">
          <div class="gp-section pa-4 h-100">
            <h3 class="text-subtitle-2 font-weight-semibold mb-2">Suspected Setter Leads</h3>
            <v-table density="compact" v-if="activeReport.summary?.suspected_setters?.length">
              <thead>
                <tr>
                  <th>Setter</th>
                  <th>Paper Hits</th>
                  <th>Unpublished</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="st in activeReport.summary.suspected_setters" :key="st.setter_id">
                  <td class="text-caption">{{ st.name }}</td>
                  <td class="gp-mono">{{ st.attributed_matches }}</td>
                  <td class="gp-mono">{{ st.unpublished_setter_candidates }}</td>
                  <td class="text-caption gp-text-muted">{{ st.caution }}</td>
                </tr>
              </tbody>
            </v-table>
            <div v-else class="text-caption gp-text-muted">No setter leads identified.</div>
          </div>
        </v-col>
        <v-col cols="12" md="6">
          <div class="gp-section pa-4 h-100">
            <h3 class="text-subtitle-2 font-weight-semibold mb-2">Potentially Affected Centers</h3>
            <v-table density="compact" v-if="activeReport.summary?.affected_centers?.length">
              <thead>
                <tr>
                  <th>Center Code</th>
                  <th>Name</th>
                  <th>Linked Papers</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="ac in activeReport.summary.affected_centers" :key="ac.center_id">
                  <td class="gp-mono font-weight-semibold">{{ ac.center_code }}</td>
                  <td class="text-caption">{{ ac.center_name }}</td>
                  <td class="gp-mono text-caption">{{ ac.linked_papers.join(', ') }}</td>
                </tr>
              </tbody>
            </v-table>
            <div v-else class="text-caption gp-text-muted">
              No examination centers linked to matched papers.
            </div>
          </div>
        </v-col>
      </v-row>

      <!-- Question-Level Evidence Table -->
      <h3 class="text-subtitle-1 font-weight-semibold mb-2">Question-Level Forensic Evidence</h3>
      <div class="gp-section">
        <v-data-table :headers="matchHeaders" :items="activeReport.matches || []" class="gp-table-compact">
          <template #item.classification="{ item }">
            <StatusChip :status="item.classification" />
          </template>
          <template #item.leaked_text="{ item }">
            <div style="max-width: 320px;" class="py-1">
              <div class="text-body-2">{{ item.leaked_text }}</div>
              <div v-if="item.evidence?.matched_question_preview" class="text-caption gp-text-muted mt-1">
                Match: {{ item.evidence.matched_question_preview }}
              </div>
            </div>
          </template>
          <template #item.scores="{ item }">
            <div class="gp-mono text-caption">
              Conf: <strong>{{ (item.combined_confidence * 100).toFixed(1) }}%</strong><br />
              RF: {{ (item.rapidfuzz_score * 100).toFixed(0) }}% | TF: {{ (item.tfidf_score * 100).toFixed(0) }}%
            </div>
          </template>
          <template #item.papers="{ item }">
            <span class="gp-mono text-caption">
              {{ (item.evidence?.paper_codes || []).join(', ') || '-' }}
            </span>
          </template>
          <template #item.alternatives="{ item }">
            <span class="text-caption gp-text-muted">
              {{ (item.evidence?.alternative_explanations || []).join(' ') || 'Direct bank match' }}
            </span>
          </template>
        </v-data-table>
      </div>
    </div>

    <!-- Past Reports -->
    <h2 class="text-subtitle-1 font-weight-semibold mb-2">Previous Investigation Reports</h2>
    <div class="gp-section">
      <v-data-table :headers="reportHeaders" :items="reports" class="gp-table-compact">
        <template #item.report_code="{ item }">
          <span class="gp-mono font-weight-semibold">{{ item.report_code }}</span>
        </template>
        <template #item.created_at="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.created_at) }}</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn size="x-small" variant="outlined" color="primary" @click="loadReport(item.id)">
            Open Report
          </v-btn>
        </template>
      </v-data-table>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import BarChart from '@/components/BarChart.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const auth = useAuthStore()
const tzLabel = getLocalTimezoneLabel()
const title = ref('Post-Exam Leak Investigation')
const rawText = ref('')
const leakFile = ref(null)
const questionColumn = ref('')
const analyzing = ref(false)
const activeReport = ref(null)
const reports = ref([])

const thresholds = reactive({
  exact: 0.995,
  modified: 0.75,
  possible: 0.54,
  decoy: 0.4,
})

const matchHeaders = [
  { title: '#', key: 'leaked_index', width: 55 },
  { title: 'Classification', key: 'classification', width: 170 },
  { title: 'Leaked Text & Matched Bank Item', key: 'leaked_text' },
  { title: 'Similarity', key: 'scores', width: 140 },
  { title: 'Papers', key: 'papers', width: 130 },
  { title: 'Evidence & Alternatives', key: 'alternatives' },
]

const reportHeaders = [
  { title: 'Code', key: 'report_code', width: 130 },
  { title: 'Title', key: 'title' },
  { title: 'Leaked Qs', key: 'total_leaked_questions', width: 100 },
  { title: 'Exact', key: 'exact_matches', width: 80 },
  { title: 'Modified', key: 'modified_matches', width: 90 },
  { title: `Local Time (${tzLabel})`, key: 'created_at', width: 175 },
  { title: '', key: 'actions', sortable: false, width: 110 },
]

const paperChartData = computed(() => {
  const papers = activeReport.value?.summary?.suspected_papers || []
  return {
    labels: papers.map((p) => p.paper_code),
    datasets: [
      {
        label: 'Contribution (%)',
        backgroundColor: '#2563EB',
        data: papers.map((p) => p.contribution_pct),
      },
    ],
  }
})

async function analyzeLeak() {
  analyzing.value = true
  try {
    const fd = new FormData()
    fd.append('title', title.value)
    fd.append('thresholds_json', JSON.stringify(thresholds))
    const f = Array.isArray(leakFile.value) ? leakFile.value[0] : leakFile.value
    if (f) {
      fd.append('file', f)
      if (questionColumn.value) fd.append('question_column', questionColumn.value)
    } else {
      fd.append('raw_text', rawText.value)
    }
    const { data } = await api.post('/leaks/upload/analyze', fd)
    activeReport.value = data
    auth.notify(`Investigation ${data.report_code} completed.`, 'success')
    await loadReportsList()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Leak analysis failed', 'error')
  } finally {
    analyzing.value = false
  }
}

async function loadReportsList() {
  const { data } = await api.get('/leaks/reports')
  reports.value = data
}

async function loadReport(id) {
  const { data } = await api.get(`/leaks/reports/${id}`)
  activeReport.value = data
}

onMounted(loadReportsList)
</script>
