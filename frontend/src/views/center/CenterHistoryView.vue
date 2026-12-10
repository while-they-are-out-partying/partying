<template>
  <div>
    <PageHeader
      title="Center Retrieval & Sync History"
      subtitle="Queued local IndexedDB events and server-verified offline audit synchronization logs."
    >
      <template #actions>
        <v-btn
          color="primary"
          variant="outlined"
          prepend-icon="mdi-sync"
          :disabled="!queuedEvents.length || !online"
          :loading="syncing"
          @click="syncQueued"
        >
          Sync Queued Events ({{ queuedEvents.length }})
        </v-btn>
      </template>
    </PageHeader>

    <div v-if="queuedEvents.length" class="mb-6">
      <h2 class="text-subtitle-1 font-weight-semibold mb-2">Pending Local IndexedDB Queue</h2>
      <div class="gp-section">
        <v-data-table :headers="queuedHeaders" :items="queuedEvents" class="gp-table-compact" hide-default-footer>
          <template #item.client_timestamp="{ item }">
            <span class="gp-mono">{{ formatLocalDateTime(item.client_timestamp) }}</span>
          </template>
        </v-data-table>
      </div>
    </div>

    <h2 class="text-subtitle-1 font-weight-semibold mb-2">Synced Offline Retrieval Events (MySQL)</h2>
    <div class="gp-section">
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <v-data-table :headers="syncedHeaders" :items="syncedEvents" class="gp-table-compact">
        <template #item.signature_valid="{ item }">
          <StatusChip
            :status="item.signature_valid ? 'valid' : 'invalid'"
            :label="item.signature_valid ? 'Ed25519 Verified' : 'Invalid'"
          />
        </template>
        <template #item.client_timestamp="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.client_timestamp) }}</span>
        </template>
        <template #item.synced_at="{ item }">
          <span class="gp-mono">{{ formatLocalDateTime(item.synced_at) }}</span>
        </template>
      </v-data-table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { getQueuedOfflineEvents, removeQueuedOfflineEvent } from '@/services/offlineCrypto'
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const auth = useAuthStore()
const loading = ref(false)
const syncing = ref(false)
const online = ref(navigator.onLine)
const queuedEvents = ref([])
const syncedEvents = ref([])
const tzLabel = getLocalTimezoneLabel()

const queuedHeaders = [
  { title: 'Event UUID', key: 'event_uuid' },
  { title: 'Paper ID', key: 'paper_id', width: 90 },
  { title: 'Type', key: 'event_type', width: 160 },
  { title: `Client Time (${tzLabel})`, key: 'client_timestamp' },
]

const syncedHeaders = [
  { title: 'Event UUID', key: 'event_uuid' },
  { title: 'Paper', key: 'paper_code', width: 120 },
  { title: 'Type', key: 'event_type', width: 150 },
  { title: 'Signature', key: 'signature_valid', width: 140 },
  { title: `Client Time (${tzLabel})`, key: 'client_timestamp' },
  { title: `Synced Time (${tzLabel})`, key: 'synced_at' },
]

async function loadAll() {
  loading.value = true
  try {
    queuedEvents.value = await getQueuedOfflineEvents()
    if (navigator.onLine) {
      const { data } = await api.get('/offline/events')
      syncedEvents.value = data
    }
  } finally {
    loading.value = false
  }
}

async function syncQueued() {
  syncing.value = true
  try {
    const { data } = await api.post('/offline/sync-events', { events: queuedEvents.value })
    for (const r of data.results || []) {
      if (r.status === 'accepted' || r.status === 'duplicate') {
        await removeQueuedOfflineEvent(r.event_uuid)
      }
    }
    auth.notify(`Synchronized ${data.accepted} offline event(s).`, 'success')
    await loadAll()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Sync failed', 'error')
  } finally {
    syncing.value = false
  }
}

onMounted(loadAll)
</script>
