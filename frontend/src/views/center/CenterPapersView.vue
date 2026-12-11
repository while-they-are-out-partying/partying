<template>
  <div>
    <PageHeader
      title="Assigned Papers & Offline PWA Retrieval"
      subtitle="Pre-position encrypted payloads in IndexedDB and unlock using a ≤200-byte CBOR release token."
    >
      <template #actions>
        <v-switch
          v-model="simulateOffline"
          label="Test Offline Mode"
          color="warning"
          hide-details
          density="compact"
          class="mr-2"
        />
        <v-btn
          color="primary"
          variant="outlined"
          prepend-icon="mdi-cloud-download-outline"
          :disabled="effectiveOffline"
          :loading="downloading"
          @click="downloadAllToIndexedDb"
        >
          Pre-Position Encrypted Papers
        </v-btn>
      </template>
    </PageHeader>

    <v-alert
      v-if="effectiveOffline"
      type="warning"
      variant="tonal"
      density="compact"
      class="mb-4"
    >
      Running in Offline Retrieval Mode (IndexedDB + Service Worker).
    </v-alert>

    <!-- <v-alert type="info" variant="tonal" density="compact" class="mb-5">
      <strong>Security & Clock Limitations:</strong> Plaintext papers are never downloaded before authorization.
      Online release enforces server UTC time. A browser PWA cannot independently verify a tamper-proof hardware clock while completely offline; it validates the signed <span class="gp-mono">nbf</span>/<span class="gp-mono">exp</span> bounds inside the compact release token issued only at/after server release time.
    </v-alert> -->

    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4" />

    <div v-if="!loading && !displayPackages.length" class="gp-section pa-8 text-center gp-text-muted">
      No assigned papers found. Click "Pre-Position Encrypted Papers" once an Administrator assigns a paper to your center.
    </div>

    <div
      v-for="pkg in displayPackages"
      :key="pkg.paper_id"
      class="gp-section pa-5 mb-4"
    >
      <div class="d-flex flex-wrap justify-space-between align-center ga-3 mb-3">
        <div>
          <div class="d-flex align-center ga-2">
            <span class="gp-mono font-weight-semibold">{{ pkg.paper_code }}</span>
            <StatusChip :status="pkg.release_status || pkg.assignment_status" />
            <v-chip
              v-if="cachedIds.has(pkg.paper_id)"
              color="success"
              variant="tonal"
              label
            >
              <v-icon start size="14">mdi-database-check-outline</v-icon>
              Cached in IndexedDB
            </v-chip>
          </div>
          <h2 class="text-subtitle-1 font-weight-semibold mt-1">{{ pkg.paper_title }}</h2>
          <div class="text-body-2 gp-text-muted">
            Assignment: <span class="gp-mono">{{ pkg.assignment_code }}</span> |
            Questions: {{ pkg.question_count }} |
            Trustee Approvals: <strong>{{ pkg.valid_approvals }} / {{ pkg.required_approvals }}</strong>
          </div>
        </div>

        <div class="text-right">
          <div class="text-caption gp-text-muted">Scheduled Release ({{ tzLabel }})</div>
          <div class="gp-mono font-weight-semibold">
            {{ formatLocalDateTime(pkg.scheduled_release_at) }}
          </div>
          <div class="text-caption mt-1" :class="countdownSeconds(pkg) === 0 ? 'text-success' : 'text-warning'">
            {{ countdownSeconds(pkg) === 0 ? 'Release Time Reached' : `${formatDurationHms(countdownSeconds(pkg))} remaining` }}
          </div>
        </div>
      </div>

      <div class="pa-3 bg-background rounded border mb-4 text-caption">
        <div><strong>Ciphertext SHA-256:</strong> <span class="gp-mono">{{ pkg.payload_sha256 }}</span></div>
        <div v-if="pkg.compact_token_b64u" class="mt-1">
          <strong>Compact CBOR Release Token ({{ pkg.compact_token_bytes }} bytes ≤ 200B):</strong>
          <div class="gp-mono text-break mt-1">{{ pkg.compact_token_b64u }}</div>
        </div>
      </div>

      <div class="d-flex flex-wrap align-center ga-2">
        <v-btn
          v-if="!effectiveOffline"
          color="primary"
          prepend-icon="mdi-lock-open-outline"
          :loading="retrievingId === pkg.paper_id"
          @click="retrieveOnline(pkg)"
        >
          Authorize & Retrieve Online
        </v-btn>

        <v-btn
          color="secondary"
          variant="outlined"
          prepend-icon="mdi-cellphone-key"
          :disabled="!cachedIds.has(pkg.paper_id)"
          @click="openOfflineUnlock(pkg)"
        >
          Decrypt Offline with Compact Token
        </v-btn>
      </div>
    </div>

    <!-- Offline Token Unlock Dialog -->
    <v-dialog v-model="offlineDialog" max-width="580">
      <v-card class="pa-5" v-if="unlockTarget">
        <h2 class="text-h6 font-weight-semibold mb-2">
          Offline CBOR Token Verification & AES-256-GCM Decryption
        </h2>
        <p class="text-body-2 gp-text-muted mb-3">
          Enter or confirm the compact CBOR release token (≤ 200 bytes) for
          <span class="gp-mono">{{ unlockTarget.paper_code }}</span>. Decryption executes locally in your browser via WebCrypto and TweetNaCl.
        </p>
        <v-textarea
          v-model="tokenInput"
          label="Compact Release Token (base64url CBOR)"
          rows="3"
          class="gp-mono mb-3"
        />
        <v-alert v-if="offlineErr" type="error" variant="tonal" density="compact" class="mb-3">
          {{ offlineErr }}
        </v-alert>
        <div class="d-flex justify-end ga-2">
          <v-btn variant="outlined" color="secondary" @click="offlineDialog = false">Cancel</v-btn>
          <v-btn color="primary" :loading="decrypting" @click="executeOfflineDecrypt">
            Verify & Decrypt Locally
          </v-btn>
        </div>
      </v-card>
    </v-dialog>

    <!-- Decrypted Paper Viewer Dialog -->
    <v-dialog v-model="viewerDialog" max-width="920">
      <v-card class="pa-6" v-if="decryptedPaper">
        <div class="d-flex justify-space-between align-center mb-4 gp-border-bottom pb-3">
          <div>
            <h2 class="text-h6 font-weight-semibold">
              {{ decryptedPaper.paper_code }} — {{ decryptedPaper.title }}
            </h2>
            <div class="text-caption gp-text-muted">
              {{ decryptedPaper.question_count }} Questions | Decrypted Mode: {{ decryptionMode }}
              <template v-if="activeCenterCode || activeCenterName">
                | Center: <span class="gp-mono">{{ [activeCenterCode, activeCenterName].filter(Boolean).join(' / ') }}</span>
              </template>
            </div>
          </div>
          <v-btn variant="outlined" color="secondary" @click="viewerDialog = false">Close</v-btn>
        </div>

        <div class="position-relative overflow-hidden">
          <PaperWatermark
            :center-code="activeCenterCode"
            :center-name="activeCenterName"
            :exam-name="decryptedPaper.title"
            :exam-code="decryptedPaper.paper_code"
          />

          <div style="max-height: 65vh; overflow-y: auto;">
            <div
              v-for="q in decryptedPaper.questions"
              :key="q.position"
              class="pa-4 mb-3 border rounded bg-background"
            >
              <div class="d-flex justify-space-between align-center mb-2">
                <span class="text-caption font-weight-semibold text-primary">
                  Question {{ q.position }} ({{ q.question_type }}) — {{ q.topic }}
                </span>
                <span class="text-caption gp-text-muted">Difficulty {{ q.difficulty }}</span>
              </div>
              <p class="text-body-2 font-weight-medium mb-2">{{ q.question_text }}</p>
              <v-row dense>
                <v-col v-for="(txt, optKey) in q.options" :key="optKey" cols="12" sm="6">
                  <div class="text-body-2"><strong>{{ optKey }}.</strong> {{ txt }}</div>
                </v-col>
              </v-row>
            </div>
          </div>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import {
  getStoredCenterMaterial,
  getStoredPackages,
  queueSignedOfflineEvent,
  storeCenterOfflineBundle,
  verifyAndDecryptOfflinePaper,
} from '@/services/offlineCrypto'
import PageHeader from '@/components/PageHeader.vue'
import PaperWatermark from '@/components/PaperWatermark.vue'
import StatusChip from '@/components/StatusChip.vue'
import {
  formatDurationHms,
  formatLocalDateTime,
  getLocalTimezoneLabel,
  parseUtcDate,
} from '@/utils/time'

const auth = useAuthStore()
const tzLabel = getLocalTimezoneLabel()
const loading = ref(false)
const downloading = ref(false)
const retrievingId = ref(null)
const decrypting = ref(false)
const simulateOffline = ref(false)
const browserOnline = ref(navigator.onLine)
const serverPackages = ref([])
const cachedPackages = ref([])
const serverClockOffsetMs = ref(0)
const nowTick = ref(Date.now())

const offlineDialog = ref(false)
const unlockTarget = ref(null)
const tokenInput = ref('')
const offlineErr = ref('')

const viewerDialog = ref(false)
const decryptedPaper = ref(null)
const decryptionMode = ref('Online AES-256-GCM')
const centerInfo = ref(null)

const effectiveOffline = computed(() => !browserOnline.value || simulateOffline.value)
const cachedIds = computed(() => new Set(cachedPackages.value.map((p) => p.paper_id)))
const displayPackages = computed(() =>
  effectiveOffline.value ? cachedPackages.value : serverPackages.value
)
const activeCenterCode = computed(
  () => centerInfo.value?.center_code || auth.user?.center_code || ''
)
const activeCenterName = computed(
  () => centerInfo.value?.name || auth.user?.center_name || ''
)

let timerId = null

function updateBrowserOnline() {
  browserOnline.value = navigator.onLine
}

function countdownSeconds(pkg) {
  const relDate = parseUtcDate(pkg.scheduled_release_at)
  if (!relDate) return 0
  const approxServerNow = nowTick.value + serverClockOffsetMs.value
  return Math.max(0, Math.floor((relDate.getTime() - approxServerNow) / 1000))
}

function syncServerOffset(assignments) {
  if (assignments.length && assignments[0].server_utc_now) {
    const srvDate = parseUtcDate(assignments[0].server_utc_now)
    if (srvDate) {
      serverClockOffsetMs.value = srvDate.getTime() - Date.now()
    }
  }
}

async function loadData() {
  loading.value = true
  try {
    const [pkgs, mat] = await Promise.all([getStoredPackages(), getStoredCenterMaterial()])
    cachedPackages.value = pkgs
    if (mat?.center) {
      centerInfo.value = mat.center
    }
    if (!effectiveOffline.value && auth.user?.center_id) {
      const { data } = await api.get(`/centers/${auth.user.center_id}/assigned-paper`)
      serverPackages.value = data.assignments || []
      if (data.center) {
        centerInfo.value = data.center
      }
      syncServerOffset(serverPackages.value)
    }
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Loaded cached IndexedDB packages', 'warning')
  } finally {
    loading.value = false
  }
}

async function downloadAllToIndexedDb() {
  if (!auth.user?.center_id) return
  downloading.value = true
  try {
    const { data } = await api.get(`/centers/${auth.user.center_id}/assigned-paper`)
    await storeCenterOfflineBundle(data)
    if (data.center) {
      centerInfo.value = data.center
    }
    for (const pkg of data.assignments || []) {
      await queueSignedOfflineEvent({
        paperId: pkg.paper_id,
        releaseRequestId: pkg.release_request_id,
        eventType: 'offline_prepared',
        metadata: { assignment_code: pkg.assignment_code },
      })
    }
    cachedPackages.value = await getStoredPackages()
    serverPackages.value = data.assignments || []
    syncServerOffset(serverPackages.value)
    auth.notify(`Stored ${cachedPackages.value.length} encrypted paper(s) in IndexedDB.`, 'success')
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Failed to cache packages', 'error')
  } finally {
    downloading.value = false
  }
}

async function retrieveOnline(pkg) {
  retrievingId.value = pkg.paper_id
  try {
    // Ensure release is authorized if trustees approved and release time arrived
    if (pkg.release_status !== 'released') {
      await api.post(`/release/${pkg.paper_id}/authorize`, {
        center_id: auth.user.center_id,
      })
    }
    const { data } = await api.post(`/release/${pkg.paper_id}/retrieve`, {
      center_id: auth.user.center_id,
    })
    decryptedPaper.value = data
    decryptionMode.value = 'Online Server-Verified AES-256-GCM'
    viewerDialog.value = true
    await loadData()
  } catch (err) {
    auth.notify(err.response?.data?.detail || 'Paper retrieval rejected', 'error')
  } finally {
    retrievingId.value = null
  }
}

function openOfflineUnlock(pkg) {
  unlockTarget.value = pkg
  tokenInput.value = pkg.compact_token_b64u || ''
  offlineErr.value = ''
  offlineDialog.value = true
}

async function executeOfflineDecrypt() {
  if (!unlockTarget.value || !tokenInput.value.trim()) {
    offlineErr.value = 'Provide a valid compact CBOR release token.'
    return
  }
  offlineErr.value = ''
  decrypting.value = true
  try {
    const [cachedPkg, mat] = [
      cachedPackages.value.find((p) => p.paper_id === unlockTarget.value.paper_id),
      await getStoredCenterMaterial(),
    ]
    if (!cachedPkg) throw new Error('Encrypted payload not found in IndexedDB.')
    if (mat?.center) {
      centerInfo.value = mat.center
    }
    const res = await verifyAndDecryptOfflinePaper(cachedPkg, tokenInput.value)
    await queueSignedOfflineEvent({
      paperId: cachedPkg.paper_id,
      releaseRequestId: cachedPkg.release_request_id,
      eventType: 'offline_unlocked',
      metadata: { token_bytes: res.tokenBytes },
    })
    decryptedPaper.value = res.paper
    decryptionMode.value = `Offline Browser AES-256-GCM (CBOR token: ${res.tokenBytes} bytes)`
    offlineDialog.value = false
    viewerDialog.value = true
    auth.notify('Paper decrypted offline and signed audit event queued.', 'success')
  } catch (err) {
    offlineErr.value = err.message || 'Offline decryption failed'
  } finally {
    decrypting.value = false
  }
}

onMounted(() => {
  window.addEventListener('online', updateBrowserOnline)
  window.addEventListener('offline', updateBrowserOnline)
  timerId = setInterval(() => {
    nowTick.value = Date.now()
  }, 1000)
  loadData()
})

onUnmounted(() => {
  window.removeEventListener('online', updateBrowserOnline)
  window.removeEventListener('offline', updateBrowserOnline)
  if (timerId) clearInterval(timerId)
})
</script>
