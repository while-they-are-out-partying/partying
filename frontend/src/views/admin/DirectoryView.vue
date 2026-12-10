<template>
  <div>
    <PageHeader
      title="Setters, Trustees & Examination Centers"
      subtitle="Registered system participants, Ed25519 verification keys, and account status."
    />

    <v-tabs v-model="tab" color="primary" class="mb-4">
      <v-tab value="setters">Question Setters ({{ setters.length }})</v-tab>
      <v-tab value="trustees">Trustees ({{ trustees.length }})</v-tab>
      <v-tab value="centers">Examination Centers ({{ centers.length }})</v-tab>
    </v-tabs>

    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />

      <v-window v-model="tab">
        <v-window-item value="setters">
          <v-data-table :headers="setterHeaders" :items="setters" class="gp-table-compact">
            <template #item.is_active="{ item }">
              <StatusChip :status="item.is_active ? 'active' : 'inactive'" />
            </template>
            <template #item.actions="{ item }">
              <v-btn
                size="x-small"
                variant="outlined"
                :color="item.is_active ? 'error' : 'success'"
                @click="toggleStatus(item)"
              >
                {{ item.is_active ? 'Deactivate' : 'Activate' }}
              </v-btn>
            </template>
          </v-data-table>
        </v-window-item>

        <v-window-item value="trustees">
          <v-data-table :headers="trusteeHeaders" :items="trustees" class="gp-table-compact" hide-default-footer>
            <template #item.share_index="{ item }">
              <span class="gp-mono font-weight-semibold">Share #{{ item.share_index }}</span>
            </template>
            <template #item.public_key_b64="{ item }">
              <span class="gp-mono">{{ item.public_key_b64 }}</span>
            </template>
            <template #item.is_active="{ item }">
              <StatusChip :status="item.is_active ? 'active' : 'inactive'" />
            </template>
          </v-data-table>
        </v-window-item>

        <v-window-item value="centers">
          <v-data-table :headers="centerHeaders" :items="centers" class="gp-table-compact" hide-default-footer>
            <template #item.center_code="{ item }">
              <span class="gp-mono font-weight-semibold">{{ item.center_code }}</span>
            </template>
            <template #item.is_offline_capable="{ item }">
              <v-chip size="x-small" :color="item.is_offline_capable ? 'primary' : 'secondary'" variant="tonal">
                {{ item.is_offline_capable ? 'PWA Offline Ready' : 'Online Only' }}
              </v-chip>
            </template>
            <template #item.public_key_b64="{ item }">
              <span class="gp-mono">{{ item.public_key_b64.slice(0, 24) }}...</span>
            </template>
          </v-data-table>
        </v-window-item>
      </v-window>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'

const auth = useAuthStore()
const tab = ref('setters')
const loading = ref(false)
const setters = ref([])
const trustees = ref([])
const centers = ref([])

const setterHeaders = [
  { title: 'ID', key: 'id', width: 70 },
  { title: 'Name', key: 'name' },
  { title: 'Email', key: 'email' },
  { title: 'Questions', key: 'question_count', width: 110 },
  { title: 'Status', key: 'is_active', width: 110 },
  { title: '', key: 'actions', sortable: false, width: 120 },
]

const trusteeHeaders = [
  { title: 'Share', key: 'share_index', width: 100 },
  { title: 'Name', key: 'name' },
  { title: 'Email', key: 'email' },
  { title: 'Ed25519 Public Key', key: 'public_key_b64' },
  { title: 'Status', key: 'is_active', width: 110 },
]

const centerHeaders = [
  { title: 'Code', key: 'center_code', width: 140 },
  { title: 'Center Name', key: 'name' },
  { title: 'Location', key: 'location' },
  { title: 'Email', key: 'email' },
  { title: 'Offline PWA', key: 'is_offline_capable', width: 150 },
  { title: 'Public Key', key: 'public_key_b64' },
]

async function loadAll() {
  loading.value = true
  try {
    const [sRes, tRes, cRes] = await Promise.all([
      api.get('/users/setters'),
      api.get('/users/trustees'),
      api.get('/users/centers'),
    ])
    setters.value = sRes.data
    trustees.value = tRes.data
    centers.value = cRes.data
  } finally {
    loading.value = false
  }
}

async function toggleStatus(item) {
  try {
    await api.patch(`/users/${item.id}/status`, { is_active: !item.is_active })
    item.is_active = !item.is_active
    auth.notify(`Updated status for ${item.name}`, 'success')
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to update status', 'error')
  }
}

onMounted(loadAll)
</script>
