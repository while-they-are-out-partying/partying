<template>
  <div>
    <PageHeader
      title="Examination Center Overview"
      subtitle="Encrypted paper pre-positioning, IndexedDB offline cache, and deferred audit sync."
    >
      <template #actions>
        <v-btn color="primary" prepend-icon="mdi-download-lock-outline" to="/center/papers">
          Manage Assigned Papers
        </v-btn>
      </template>
    </PageHeader>

    <div class="gp-section mb-6">
      <v-row no-gutters>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Center Code</div>
          <div class="text-h6 font-weight-semibold gp-mono mt-1">
            {{ auth.user?.center_code || '-' }}
          </div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Assigned Papers</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ metrics.assigned_papers ?? cachedCount }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4" style="border-right: 1px solid #E5E7EB;">
          <div class="text-caption gp-text-muted text-uppercase">Cached in IndexedDB</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ cachedCount }}</div>
        </v-col>
        <v-col cols="6" sm="3" class="pa-4">
          <div class="text-caption gp-text-muted text-uppercase">Queued Offline Events</div>
          <div class="text-h5 font-weight-semibold mt-1">{{ queuedCount }}</div>
        </v-col>
      </v-row>
    </div>

    <div class="gp-section pa-5">
      <div class="d-flex flex-wrap justify-space-between align-center ga-3">
        <div>
          <h2 class="text-subtitle-1 font-weight-semibold">Connectivity & Deferred Audit Sync</h2>
          <p class="text-body-2 gp-text-muted mb-0 mt-1">
            Status: <strong>{{ online ? 'Connected to Server' : 'Offline Mode (IndexedDB Active)' }}</strong>.
            Queued offline retrieval events are Ed25519-signed locally and verified by the server on sync.
          </p>
        </div>
        <v-btn
          color="primary"
          variant="outlined"
          :disabled="!online || queuedCount === 0"
          :loading="syncing"
          prepend-icon="mdi-sync"
          @click="syncNow"
        >
          Sync {{ queuedCount }} Queued Event(s)
        </v-btn>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import {
  getQueuedOfflineEvents,
  getStoredPackages,
  removeQueuedOfflineEvent,
} from '@/services/offlineCrypto'
import PageHeader from '@/components/PageHeader.vue'

const auth = useAuthStore()
const metrics = ref({})
const cachedCount = ref(0)
const queuedCount = ref(0)
const online = ref(navigator.onLine)
const syncing = ref(false)

async function refreshLocal() {
  const [pkgs, evs] = await Promise.all([getStoredPackages(), getQueuedOfflineEvents()])
  cachedCount.value = pkgs.length
  queuedCount.value = evs.length
}

async function syncNow() {
  syncing.value = true
  try {
    const events = await getQueuedOfflineEvents()
    if (!events.length) return
    const { data } = await api.post('/offline/sync-events', { events })
    for (const res of data.results || []) {
      if (res.status === 'accepted' || res.status === 'duplicate') {
        await removeQueuedOfflineEvent(res.event_uuid)
      }
    }
    auth.notify(`Synced: ${data.accepted} accepted, ${data.duplicates} duplicate(s).`, 'success')
    await refreshLocal()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Sync failed', 'error')
  } finally {
    syncing.value = false
  }
}

onMounted(async () => {
  await refreshLocal()
  if (navigator.onLine) {
    try {
      const { data } = await api.get('/dashboard/overview')
      metrics.value = data.metrics || {}
    } catch {
      // Offline fallback uses IndexedDB counts
    }
  }
})
</script>
