<template>
  <div>
    <PageHeader
      title="My Questions"
      subtitle="View, edit, and manage questions you authored."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-plus" to="/setter/add">Add Question</v-btn>
      </template>
    </PageHeader>

    <div class="gp-section pa-4 mb-4">
      <v-row dense align="center">
        <v-col cols="12" sm="5">
          <v-text-field
            v-model="search"
            label="Search my questions"
            prepend-inner-icon="mdi-magnify"
            hide-details
            clearable
            @keyup.enter="loadQuestions(1)"
          />
        </v-col>
        <v-col cols="6" sm="4">
          <v-select
            v-model="qType"
            :items="['MCQ', 'MSQ']"
            label="Type"
            hide-details
            clearable
          />
        </v-col>
        <v-col cols="6" sm="3">
          <v-btn color="primary" block @click="loadQuestions(1)">Apply Filter</v-btn>
        </v-col>
      </v-row>
    </div>

    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="headers" :items="items" class="gp-table-compact" hide-default-footer>
        <template #item.question_type="{ item }">
          <v-chip :color="item.question_type === 'MSQ' ? 'warning' : 'primary'" variant="tonal">
            {{ item.question_type }}
          </v-chip>
        </template>
        <template #item.question_text="{ item }">
          <div style="max-width: 440px;" class="text-truncate">{{ item.question_text }}</div>
        </template>
        <template #item.correct_answers="{ item }">
          <span class="gp-mono font-weight-semibold">{{ item.correct_answers.join(', ') }}</span>
        </template>
        <template #item.actions="{ item }">
          <div class="d-flex ga-1">
            <v-btn icon="mdi-pencil-outline" size="x-small" variant="text" :to="`/setter/edit/${item.id}`" />
            <v-btn
              icon="mdi-delete-outline"
              size="x-small"
              variant="text"
              color="error"
              @click="target = item; confirmDel = true"
            />
          </div>
        </template>
      </v-data-table>

      <div class="d-flex justify-center py-3" style="border-top: 1px solid #E5E7EB;">
        <v-pagination
          v-model="page"
          :length="Math.max(1, Math.ceil(total / 20))"
          density="compact"
          @update:model-value="loadQuestions"
        />
      </div>
    </div>

    <ConfirmDialog
      v-model="confirmDel"
      title="Delete Question"
      message="Delete this question? If already included in a generated paper, it will be deactivated instead."
      confirm-color="error"
      confirm-text="Delete"
      @confirm="doDelete"
    />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'

const auth = useAuthStore()
const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const search = ref('')
const qType = ref(null)
const confirmDel = ref(false)
const target = ref(null)

const headers = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Type', key: 'question_type', width: 85 },
  { title: 'Question', key: 'question_text' },
  { title: 'Topic', key: 'topic', width: 170 },
  { title: 'Diff', key: 'difficulty', width: 80 },
  { title: 'Ans', key: 'correct_answers', width: 90 },
  { title: 'Actions', key: 'actions', sortable: false, width: 90 },
]

async function loadQuestions(p = page.value) {
  page.value = p
  loading.value = true
  try {
    const params = { page: page.value, page_size: 20 }
    if (search.value) params.search = search.value
    if (qType.value) params.question_type = qType.value
    const { data } = await api.get('/questions', { params })
    items.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function doDelete() {
  if (!target.value) return
  try {
    const { data } = await api.delete(`/questions/${target.value.id}`)
    auth.notify(data.message, 'success')
    confirmDel.value = false
    await loadQuestions()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Delete failed', 'error')
  }
}

onMounted(() => loadQuestions(1))
</script>
