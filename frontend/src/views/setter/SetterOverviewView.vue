<template>
  <div>
    <PageHeader
      title="Question Setter Overview"
      subtitle="Summary of your authored MCQ and MSQ items in the MySQL question bank."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-plus" to="/setter/add">Add Question</v-btn>
      </template>
    </PageHeader>

    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4" />

    <div class="gp-section mb-6" v-if="overview">
      <v-row no-gutters>
        <v-col
          v-for="(m, idx) in metricCards"
          :key="m.label"
          cols="6"
          sm="3"
          class="pa-4"
          :style="idx < 3 ? 'border-right: 1px solid #E5E7EB;' : ''"
        >
          <div class="text-caption gp-text-muted text-uppercase">{{ m.label }}</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ m.value }}</div>
        </v-col>
      </v-row>
    </div>

    <div class="gp-section pa-5" v-if="overview?.topics_breakdown?.length">
      <h2 class="text-subtitle-1 font-weight-semibold mb-3">Questions by Topic</h2>
      <BarChart :chart-data="topicChartData" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '@/services/api'
import PageHeader from '@/components/PageHeader.vue'
import BarChart from '@/components/BarChart.vue'

const loading = ref(false)
const overview = ref(null)

const metricCards = computed(() => {
  const m = overview.value?.metrics || {}
  return [
    { label: 'Total Authored', value: m.my_questions ?? 0 },
    { label: 'Active Items', value: m.active_questions ?? 0 },
    { label: 'MCQ Items', value: m.mcq_count ?? 0 },
    { label: 'MSQ Items', value: m.msq_count ?? 0 },
  ]
})

const topicChartData = computed(() => {
  const rows = overview.value?.topics_breakdown || []
  return {
    labels: rows.map((r) => r.topic),
    datasets: [
      {
        label: 'Questions',
        backgroundColor: '#2563EB',
        data: rows.map((r) => r.count),
      },
    ],
  }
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
