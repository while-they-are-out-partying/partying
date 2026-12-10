<template>
  <div>
    <PageHeader
      title="Difficulty-Balanced Paper Generation"
      subtitle="Generate 90-question papers (9 per topic, max 6 per setter) balanced across θ ∈ {-1, 0, +1} with spread ≤ 0.5."
    />

    <!-- Generation Form -->
    <div class="gp-section pa-5 mb-6">
      <v-form @submit.prevent="generatePapers">
        <v-row dense align="center">
          <v-col cols="12" sm="5">
            <v-text-field
              v-model="genForm.title_prefix"
              label="Paper Title Prefix"
              required
              hide-details
            />
          </v-col>
          <v-col cols="6" sm="2">
            <v-text-field
              v-model.number="genForm.count"
              label="Batch Size (1-10)"
              type="number"
              min="1"
              max="10"
              required
              hide-details
            />
          </v-col>
          <v-col cols="6" sm="3">
            <v-select
              v-model="genForm.balance_against_paper_ids"
              :items="papers"
              item-title="paper_code"
              item-value="id"
              label="Match Existing Paper (Optional)"
              multiple
              clearable
              hide-details
            />
          </v-col>
          <v-col cols="12" sm="2">
            <v-btn type="submit" color="primary" block :loading="generating">
              Generate Papers
            </v-btn>
          </v-col>
        </v-row>
      </v-form>

      <v-alert v-if="lastSpreads" type="success" variant="tonal" density="compact" class="mt-4">
        Batch validated cleanly: max expected-score spread —
        θ = -1: <strong>{{ lastSpreads['-1'] }}</strong>,
        θ = 0: <strong>{{ lastSpreads['0'] }}</strong>,
        θ = +1: <strong>{{ lastSpreads['1'] }}</strong> (all ≤ 0.50).
        Papers encrypted with AES-256-GCM and split 3-of-5 via Shamir Secret Sharing.
      </v-alert>
    </div>

    <!-- Expected Score Comparison Chart -->
    <!-- <div v-if="papers.length" class="gp-section pa-5 mb-6">
      <div class="d-flex justify-space-between align-center mb-3">
        <h2 class="text-subtitle-1 font-weight-semibold">
          Expected Score Comparison Across Ability Levels (θ ∈ {-1, 0, +1})
        </h2>
        <span class="text-caption gp-text-muted">Comparing up to 6 most recent papers</span>
      </div>
      <LineChart :chart-data="comparisonChartData" />
    </div> -->

    <!-- Papers Table -->
    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="papers" class="gp-table-compact">
        <template #item.paper_code="{ item }">
          <span class="gp-mono font-weight-semibold">{{ item.paper_code }}</span>
        </template>
        <template #item.status="{ item }">
          <StatusChip :status="item.status" />
        </template>
        <template #item.expected_scores="{ item }">
          <span class="gp-mono">
            {{ item.expected_scores.theta_minus_1.toFixed(2) }} /
            {{ item.expected_scores.theta_0.toFixed(2) }} /
            {{ item.expected_scores.theta_plus_1.toFixed(2) }}
          </span>
        </template>
        <template #item.max_setter="{ item }">
          <span>{{ item.generation_metadata?.max_questions_per_setter_actual ?? '-' }} / 6</span>
        </template>
        <template #item.actions="{ item }">
          <v-btn size="x-small" variant="outlined" color="primary" @click="inspectPaper(item.id)">
            Inspect
          </v-btn>
        </template>
      </v-data-table>
    </div>

    <!-- Paper Inspection Dialog -->
    <v-dialog v-model="inspectDialog" max-width="880">
      <v-card class="pa-5" v-if="selectedPaper">
        <div class="d-flex justify-space-between align-center mb-3">
          <div>
            <h2 class="text-h6 font-weight-semibold">
              {{ selectedPaper.paper_code }} — {{ selectedPaper.title }}
            </h2>
            <div class="text-caption gp-text-muted">
              {{ selectedPaper.question_count }} Questions |
              Expected Scores (-1 / 0 / +1):
              {{ selectedPaper.expected_scores.theta_minus_1.toFixed(2) }} /
              {{ selectedPaper.expected_scores.theta_0.toFixed(2) }} /
              {{ selectedPaper.expected_scores.theta_plus_1.toFixed(2) }}
            </div>
          </div>
          <StatusChip :status="selectedPaper.status" />
        </div>

        <v-row dense class="mb-4">
          <v-col cols="12" md="6">
            <div class="text-caption font-weight-semibold gp-text-muted mb-2">
              Topic Distribution (9 each)
            </div>
            <v-table density="compact" class="border rounded">
              <tbody>
                <tr v-for="(cnt, topic) in selectedPaper.generation_metadata.topic_distribution" :key="topic">
                  <td class="text-caption">{{ topic }}</td>
                  <td class="text-caption gp-mono text-right font-weight-semibold">{{ cnt }}</td>
                </tr>
              </tbody>
            </v-table>
          </v-col>
          <v-col cols="12" md="6">
            <div class="text-caption font-weight-semibold gp-text-muted mb-2">
              Difficulty & Question Type Stats
            </div>
            <div class="pa-3 border rounded bg-background text-body-2">
              <div>MCQ Count: <strong>{{ selectedPaper.generation_metadata.question_type_counts?.MCQ ?? 0 }}</strong></div>
              <div>MSQ Count: <strong>{{ selectedPaper.generation_metadata.question_type_counts?.MSQ ?? 0 }}</strong></div>
              <div>Max from One Setter: <strong>{{ selectedPaper.generation_metadata.max_questions_per_setter_actual }} / 6</strong></div>
              <div>Difficulty Min / Mean / Max:
                <span class="gp-mono">
                  {{ selectedPaper.generation_metadata.difficulty_stats?.min }} /
                  {{ selectedPaper.generation_metadata.difficulty_stats?.mean }} /
                  {{ selectedPaper.generation_metadata.difficulty_stats?.max }}
                </span>
              </div>
              <div>Validation: <strong class="text-success">{{ selectedPaper.generation_metadata.validation_status }}</strong></div>
            </div>
          </v-col>
        </v-row>

        <div class="text-caption font-weight-semibold gp-text-muted mb-2">
          Questions Preview (90 items)
        </div>
        <v-data-table
          :headers="qHeaders"
          :items="selectedPaper.questions || []"
          class="gp-table-compact border rounded"
          :items-per-page="10"
        >
          <template #item.question_text="{ item }">
            <div style="max-width: 380px;" class="text-truncate">{{ item.question_text }}</div>
          </template>
        </v-data-table>

        <div class="d-flex justify-end mt-4">
          <v-btn color="primary" @click="inspectDialog = false">Close</v-btn>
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
import LineChart from '@/components/LineChart.vue'

const auth = useAuthStore()
const loading = ref(false)
const generating = ref(false)
const papers = ref([])
const lastSpreads = ref(null)
const inspectDialog = ref(false)
const selectedPaper = ref(null)

const genForm = reactive({
  title_prefix: 'Midterm Security Exam',
  count: 2,
  balance_against_paper_ids: [],
})

const headers = [
  { title: 'Code', key: 'paper_code', width: 130 },
  { title: 'Title', key: 'title' },
  { title: 'Status', key: 'status', width: 120 },
  { title: 'Questions', key: 'question_count', width: 95 },
  { title: 'E[Score] (-1 / 0 / +1)', key: 'expected_scores', width: 200 },
  { title: 'Max/Setter', key: 'max_setter', width: 110 },
  { title: '', key: 'actions', sortable: false, width: 90 },
]

const qHeaders = [
  { title: '#', key: 'position', width: 55 },
  { title: 'Type', key: 'question_type', width: 70 },
  { title: 'Topic', key: 'topic', width: 150 },
  { title: 'Diff', key: 'difficulty', width: 70 },
  { title: 'Setter ID', key: 'setter_id', width: 85 },
  { title: 'Question', key: 'question_text' },
]

const PALETTE = ['#2563EB', '#16845B', '#B7791F', '#475569', '#0F766E', '#C0392B']

const comparisonChartData = computed(() => {
  const subset = papers.value.slice(0, 6)
  return {
    labels: ['θ = -1 (Low Ability)', 'θ = 0 (Median Ability)', 'θ = +1 (High Ability)'],
    datasets: subset.map((p, idx) => ({
      label: p.paper_code,
      borderColor: PALETTE[idx % PALETTE.length],
      backgroundColor: PALETTE[idx % PALETTE.length],
      tension: 0.2,
      data: [
        p.expected_scores.theta_minus_1,
        p.expected_scores.theta_0,
        p.expected_scores.theta_plus_1,
      ],
    })),
  }
})

async function loadPapers() {
  loading.value = true
  try {
    const { data } = await api.get('/papers')
    papers.value = data
  } finally {
    loading.value = false
  }
}

async function generatePapers() {
  generating.value = true
  try {
    const payload = {
      title_prefix: genForm.title_prefix,
      count: Number(genForm.count),
      balance_against_paper_ids: genForm.balance_against_paper_ids?.length
        ? genForm.balance_against_paper_ids
        : null,
    }
    const { data } = await api.post('/papers/generate', payload)
    lastSpreads.value = data.spreads
    auth.notify(`Generated ${data.papers.length} balanced paper(s).`, 'success')
    await loadPapers()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Paper generation failed', 'error')
  } finally {
    generating.value = false
  }
}

async function inspectPaper(id) {
  const { data } = await api.get(`/papers/${id}`)
  selectedPaper.value = data
  inspectDialog.value = true
}

onMounted(loadPapers)
</script>
