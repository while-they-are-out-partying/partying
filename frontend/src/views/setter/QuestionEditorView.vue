<template>
  <div>
    <PageHeader
      :title="isEdit ? `Edit Question #${route.params.id}` : 'Add New Question'"
      subtitle="Clearly distinguish single-answer MCQ from multi-answer MSQ items."
    >
      <template #actions>
        <v-btn variant="outlined" color="secondary" to="/setter/questions">Back to My Questions</v-btn>
      </template>
    </PageHeader>

    <div class="gp-section pa-6" style="max-width: 820px;">
      <v-form @submit.prevent="submitQuestion">
        <v-row dense>
          <v-col cols="12" sm="4">
            <v-select
              v-model="form.question_type"
              :items="['MCQ', 'MSQ']"
              label="Question Type"
              @update:model-value="handleTypeChange"
            />
          </v-col>
          <v-col cols="12" sm="5">
            <v-combobox
              v-model="form.topic"
              :items="topics"
              label="Topic"
              variant="outlined"
              density="compact"
            />
          </v-col>
          <v-col cols="12" sm="3">
            <v-text-field
              v-model.number="form.difficulty"
              label="Difficulty (0.0 - 1.0)"
              type="number"
              min="0"
              max="1"
              step="0.05"
            />
          </v-col>
        </v-row>

        <v-textarea
          v-model="form.question_text"
          label="Question Prompt"
          rows="3"
          required
          class="mb-2"
        />

        <v-row dense>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.option_a" label="Option A" required />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.option_b" label="Option B" required />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.option_c" label="Option C" required />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.option_d" label="Option D" required />
          </v-col>
        </v-row>

        <div class="pa-4 mb-4 rounded border bg-background">
          <div class="text-caption font-weight-semibold gp-text-muted mb-1">
            {{
              form.question_type === 'MCQ'
                ? 'Correct Answer — MCQ allows exactly ONE option (Radio)'
                : 'Correct Answers — MSQ allows ONE OR MORE options (Checkboxes)'
            }}
          </div>

          <v-radio-group
            v-if="form.question_type === 'MCQ'"
            v-model="mcqSingle"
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

        <v-textarea
          v-model="form.explanation"
          label="Explanation / Rationale"
          rows="2"
          class="mb-4"
        />

        <v-btn type="submit" color="primary" :loading="saving">
          {{ isEdit ? 'Update Question' : 'Save Question to MySQL' }}
        </v-btn>
      </v-form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const isEdit = computed(() => Boolean(route.params.id))
const saving = ref(false)
const topics = ref([])

const form = reactive({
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

const mcqSingle = computed({
  get: () => form.correct_answers[0] || 'A',
  set: (v) => {
    form.correct_answers = [v]
  },
})

function handleTypeChange(t) {
  if (t === 'MCQ') {
    form.correct_answers = [form.correct_answers[0] || 'A']
  } else if (!form.correct_answers.length) {
    form.correct_answers = ['A']
  }
}

async function submitQuestion() {
  saving.value = true
  try {
    const payload = {
      ...form,
      difficulty: Number(form.difficulty),
    }
    if (isEdit.value) {
      await api.put(`/questions/${route.params.id}`, payload)
      auth.notify('Question updated.', 'success')
    } else {
      await api.post('/questions', payload)
      auth.notify('Question created.', 'success')
    }
    router.push('/setter/questions')
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to save question', 'error')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  const { data: topicRows } = await api.get('/questions/topics')
  topics.value = topicRows.map((t) => t.topic)
  if (!isEdit.value && topics.value.length) {
    form.topic = topics.value[0]
  }
  if (isEdit.value) {
    const { data } = await api.get(`/questions/${route.params.id}`)
    Object.assign(form, {
      question_type: data.question_type,
      topic: data.topic,
      difficulty: data.difficulty,
      question_text: data.question_text,
      option_a: data.option_a,
      option_b: data.option_b,
      option_c: data.option_c,
      option_d: data.option_d,
      correct_answers: data.correct_answers,
      explanation: data.explanation || '',
    })
  }
})
</script>
