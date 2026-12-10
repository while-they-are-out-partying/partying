<template>
  <div>
    <PageHeader
      title="Question Bank"
      subtitle="Manage MCQ and MSQ items stored in MySQL with topic, setter, and difficulty filters."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-plus" @click="openEditor(null)">
          New Question
        </v-btn>
        <v-btn variant="outlined" color="secondary" prepend-icon="mdi-file-delimited-outline" to="/admin/csv-import">
          Bulk CSV Import
        </v-btn>
      </template>
    </PageHeader>

    <!-- Filters Bar -->
    <div class="gp-section pa-4 mb-5">
      <v-row dense align="center">
        <v-col cols="12" md="3">
          <v-text-field
            v-model="filters.search"
            label="Search question text or ID"
            prepend-inner-icon="mdi-magnify"
            hide-details
            clearable
            @keyup.enter="loadQuestions(1)"
          />
        </v-col>
        <v-col cols="6" md="3">
          <v-select
            v-model="filters.topic"
            :items="topicOptions"
            label="Topic"
            hide-details
            clearable
          />
        </v-col>
        <v-col cols="6" md="2">
          <v-select
            v-model="filters.question_type"
            :items="['MCQ', 'MSQ']"
            label="Type"
            hide-details
            clearable
          />
        </v-col>
        <v-col cols="6" md="2">
          <v-autocomplete
            v-model="filters.setter_id"
            :items="setters"
            item-title="name"
            item-value="id"
            label="Setter"
            hide-details
            clearable
          />
        </v-col>
        <v-col cols="6" md="2" class="d-flex ga-2">
          <v-btn color="primary" block @click="loadQuestions(1)">Filter</v-btn>
        </v-col>
      </v-row>
      <v-row dense class="mt-3" align="center">
        <v-col cols="12" md="6" class="d-flex align-center ga-3">
          <span class="text-caption gp-text-muted text-no-wrap">
            Difficulty: {{ diffRange[0].toFixed(2) }} – {{ diffRange[1].toFixed(2) }}
          </span>
          <v-range-slider
            v-model="diffRange"
            :min="0"
            :max="1"
            :step="0.05"
            color="primary"
            hide-details
            density="compact"
          />
        </v-col>
        <v-col cols="12" md="6" class="text-right text-caption gp-text-muted">
          Showing {{ items.length }} of {{ total }} questions
        </v-col>
      </v-row>
    </div>

    <!-- Questions Table -->
    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table
        :headers="headers"
        :items="items"
        class="gp-table-compact"
        hide-default-footer
        :items-per-page="pageSize"
      >
        <template #item.question_type="{ item }">
          <v-chip
            :color="item.question_type === 'MSQ' ? 'warning' : 'primary'"
            variant="tonal"
            label
          >
            {{ item.question_type }}
          </v-chip>
        </template>
        <template #item.question_text="{ item }">
          <div class="py-1" style="max-width: 440px;">
            <div class="text-body-2 text-truncate">{{ item.question_text }}</div>
            <div class="text-caption gp-text-muted">{{ item.external_id || `Q-${item.id}` }}</div>
          </div>
        </template>
        <template #item.correct_answers="{ item }">
          <span class="gp-mono font-weight-semibold">{{ item.correct_answers.join(', ') }}</span>
        </template>
        <template #item.difficulty="{ item }">
          <span class="gp-mono">{{ item.difficulty.toFixed(2) }}</span>
        </template>
        <template #item.actions="{ item }">
          <div class="d-flex ga-1">
            <v-btn icon="mdi-eye-outline" size="x-small" variant="text" @click="viewItem = item; viewDialog = true" />
            <v-btn icon="mdi-pencil-outline" size="x-small" variant="text" @click="openEditor(item)" />
            <v-btn
              icon="mdi-delete-outline"
              size="x-small"
              variant="text"
              color="error"
              @click="confirmTarget = item; deleteDialog = true"
            />
          </div>
        </template>
      </v-data-table>

      <div class="d-flex justify-center py-3 gp-border-bottom" style="border-top: 1px solid #E5E7EB;">
        <v-pagination
          v-model="page"
          :length="Math.max(1, Math.ceil(total / pageSize))"
          total-visible="7"
          density="compact"
          @update:model-value="loadQuestions"
        />
      </div>
    </div>

    <!-- Detail View Dialog -->
    <v-dialog v-model="viewDialog" max-width="640">
      <v-card class="pa-5" v-if="viewItem">
        <div class="d-flex justify-space-between align-center mb-3">
          <div class="d-flex align-center ga-2">
            <v-chip :color="viewItem.question_type === 'MSQ' ? 'warning' : 'primary'" variant="tonal">
              {{ viewItem.question_type }}
            </v-chip>
            <span class="text-caption gp-text-muted">{{ viewItem.topic }} | Difficulty {{ viewItem.difficulty }}</span>
          </div>
          <span class="gp-mono gp-text-muted">#{{ viewItem.id }}</span>
        </div>
        <p class="text-body-1 font-weight-medium mb-4">{{ viewItem.question_text }}</p>
        <div
          v-for="opt in ['A', 'B', 'C', 'D']"
          :key="opt"
          class="pa-2 mb-2 rounded border d-flex align-center justify-space-between"
          :style="viewItem.correct_answers.includes(opt) ? 'border-color: #16845B !important; background: #F0FDF4;' : ''"
        >
          <div>
            <strong class="mr-2">{{ opt }}.</strong>
            <span>{{ viewItem[`option_${opt.toLowerCase()}`] }}</span>
          </div>
          <v-icon v-if="viewItem.correct_answers.includes(opt)" color="success" size="18">
            mdi-check-circle
          </v-icon>
        </div>
        <div v-if="viewItem.explanation" class="mt-3 pa-3 bg-background rounded border text-body-2">
          <strong>Explanation:</strong> {{ viewItem.explanation }}
        </div>
        <div class="d-flex justify-end mt-4">
          <v-btn variant="outlined" color="secondary" @click="viewDialog = false">Close</v-btn>
        </div>
      </v-card>
    </v-dialog>

    <!-- Create / Edit Dialog -->
    <v-dialog v-model="editDialog" max-width="680">
      <v-card class="pa-5">
        <h2 class="text-h6 font-weight-semibold mb-4">
          {{ form.id ? 'Edit Question' : 'Create Question' }}
        </h2>
        <v-form @submit.prevent="saveQuestion">
          <v-row dense>
            <v-col cols="12" sm="4">
              <v-select
                v-model="form.question_type"
                :items="['MCQ', 'MSQ']"
                label="Question Type"
                @update:model-value="onTypeChange"
              />
            </v-col>
            <v-col cols="12" sm="5">
              <v-combobox
                v-model="form.topic"
                :items="topicOptions"
                label="Subject / Topic"
                variant="outlined"
                density="compact"
              />
            </v-col>
            <v-col cols="12" sm="3">
              <v-text-field
                v-model.number="form.difficulty"
                label="Difficulty (0-1)"
                type="number"
                step="0.05"
                min="0"
                max="1"
              />
            </v-col>
          </v-row>

          <v-textarea v-model="form.question_text" label="Question Text" rows="2" class="mb-2" />

          <v-row dense>
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.option_a" label="Option A" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.option_b" label="Option B" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.option_c" label="Option C" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.option_d" label="Option D" />
            </v-col>
          </v-row>

          <!-- Distinct MCQ single-select vs MSQ multi-select controls -->
          <div class="pa-3 mb-3 rounded border bg-background">
            <div class="text-caption font-weight-semibold gp-text-muted mb-1">
              {{ form.question_type === 'MCQ' ? 'Correct Answer (Single Choice - Radio)' : 'Correct Answers (Multiple Select - Checkboxes)' }}
            </div>
            <v-radio-group
              v-if="form.question_type === 'MCQ'"
              v-model="mcqSingleAnswer"
              inline
              hide-details
            >
              <v-radio v-for="opt in ['A', 'B', 'C', 'D']" :key="opt" :label="`Option ${opt}`" :value="opt" />
            </v-radio-group>
            <div v-else class="d-flex flex-wrap ga-4">
              <v-checkbox
                v-for="opt in ['A', 'B', 'C', 'D']"
                :key="opt"
                v-model="form.correct_answers"
                :label="`Option ${opt}`"
                :value="opt"
                hide-details
                density="compact"
              />
            </div>
          </div>

          <v-textarea v-model="form.explanation" label="Explanation (optional)" rows="2" class="mb-3" />

          <div class="d-flex justify-end ga-2">
            <v-btn variant="outlined" color="secondary" @click="editDialog = false">Cancel</v-btn>
            <v-btn type="submit" color="primary" :loading="saving">Save Question</v-btn>
          </div>
        </v-form>
      </v-card>
    </v-dialog>

    <ConfirmDialog
      v-model="deleteDialog"
      title="Delete / Deactivate Question"
      message="If this question is linked to a generated paper, it will be deactivated; otherwise it will be permanently deleted."
      confirm-text="Proceed"
      confirm-color="error"
      :loading="saving"
      @confirm="confirmDelete"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'

const auth = useAuthStore()
const loading = ref(false)
const saving = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const topicOptions = ref([])
const setters = ref([])
const diffRange = ref([0, 1])

const filters = reactive({
  search: '',
  topic: null,
  question_type: null,
  setter_id: null,
})

const headers = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Type', key: 'question_type', width: 85 },
  { title: 'Question', key: 'question_text' },
  { title: 'Topic', key: 'topic', width: 170 },
  { title: 'Diff', key: 'difficulty', width: 80 },
  { title: 'Ans', key: 'correct_answers', width: 90 },
  { title: 'Setter', key: 'setter_name', width: 160 },
  { title: 'Actions', key: 'actions', sortable: false, width: 120 },
]

const viewDialog = ref(false)
const viewItem = ref(null)
const editDialog = ref(false)
const deleteDialog = ref(false)
const confirmTarget = ref(null)

const form = reactive({
  id: null,
  question_type: 'MCQ',
  topic: '',
  difficulty: 0.5,
  question_text: '',
  option_a: '',
  option_b: '',
  option_c: '',
  option_d: '',
  correct_answers: ['A'],
  explanation: '',
})

const mcqSingleAnswer = computed({
  get: () => form.correct_answers[0] || 'A',
  set: (v) => {
    form.correct_answers = [v]
  },
})

function onTypeChange(newType) {
  if (newType === 'MCQ') {
    form.correct_answers = [form.correct_answers[0] || 'A']
  } else if (!form.correct_answers.length) {
    form.correct_answers = ['A']
  }
}

async function loadQuestions(targetPage = page.value) {
  page.value = targetPage
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize,
      difficulty_min: diffRange.value[0],
      difficulty_max: diffRange.value[1],
    }
    if (filters.search) params.search = filters.search
    if (filters.topic) params.topic = filters.topic
    if (filters.question_type) params.question_type = filters.question_type
    if (filters.setter_id) params.setter_id = filters.setter_id

    const { data } = await api.get('/questions', { params })
    items.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

function openEditor(item) {
  if (item) {
    Object.assign(form, {
      id: item.id,
      question_type: item.question_type,
      topic: item.topic,
      difficulty: item.difficulty,
      question_text: item.question_text,
      option_a: item.option_a,
      option_b: item.option_b,
      option_c: item.option_c,
      option_d: item.option_d,
      correct_answers: [...item.correct_answers],
      explanation: item.explanation || '',
    })
  } else {
    Object.assign(form, {
      id: null,
      question_type: 'MCQ',
      topic: topicOptions.value[0] || '',
      difficulty: 0.5,
      question_text: '',
      option_a: '',
      option_b: '',
      option_c: '',
      option_d: '',
      correct_answers: ['A'],
      explanation: '',
    })
  }
  editDialog.value = true
}

async function saveQuestion() {
  saving.value = true
  try {
    const payload = {
      question_type: form.question_type,
      topic: form.topic,
      difficulty: Number(form.difficulty),
      question_text: form.question_text,
      option_a: form.option_a,
      option_b: form.option_b,
      option_c: form.option_c,
      option_d: form.option_d,
      correct_answers: form.correct_answers,
      explanation: form.explanation || null,
    }
    if (form.id) {
      await api.put(`/questions/${form.id}`, payload)
      auth.notify('Question updated.', 'success')
    } else {
      await api.post('/questions', payload)
      auth.notify('Question created.', 'success')
    }
    editDialog.value = false
    await loadQuestions(1)
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to save question', 'error')
  } finally {
    saving.value = false
  }
}

async function confirmDelete() {
  if (!confirmTarget.value) return
  saving.value = true
  try {
    const { data } = await api.delete(`/questions/${confirmTarget.value.id}`)
    auth.notify(data.message, 'success')
    deleteDialog.value = false
    await loadQuestions()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to delete question', 'error')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  const [topicsRes, settersRes] = await Promise.all([
    api.get('/questions/topics'),
    api.get('/users/setters'),
  ])
  topicOptions.value = topicsRes.data.map((t) => t.topic)
  setters.value = settersRes.data
  await loadQuestions(1)
})
</script>
