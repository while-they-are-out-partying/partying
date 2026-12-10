<template>
  <div>
    <PageHeader
      title="User Profile & Cryptographic Identity"
      subtitle="Account credentials, assigned role, and public verification key metadata."
    />

    <div class="gp-section pa-5" v-if="auth.user">
      <v-row>
        <v-col cols="12" md="6">
          <div class="text-caption gp-text-muted text-uppercase mb-1">Full Name</div>
          <div class="text-body-1 font-weight-medium mb-4">{{ auth.user.name }}</div>

          <div class="text-caption gp-text-muted text-uppercase mb-1">Email</div>
          <div class="text-body-1 mb-4">{{ auth.user.email }}</div>

          <div class="text-caption gp-text-muted text-uppercase mb-1">Role</div>
          <StatusChip :status="'active'" :label="auth.user.role" />
        </v-col>

        <v-col cols="12" md="6">
          <template v-if="auth.user.trustee_id">
            <div class="text-caption gp-text-muted text-uppercase mb-1">Trustee Share Index</div>
            <div class="text-body-1 font-weight-medium mb-3">
              Share #{{ auth.user.share_index }} (3-of-5 Shamir Quorum)
            </div>
            <div class="text-caption gp-text-muted text-uppercase mb-1">Ed25519 Public Key</div>
            <div class="gp-mono pa-2 bg-background rounded border text-break">
              {{ auth.user.trustee_public_key_b64 }}
            </div>
          </template>

          <template v-else-if="auth.user.center_id">
            <div class="text-caption gp-text-muted text-uppercase mb-1">Examination Center</div>
            <div class="text-body-1 font-weight-medium mb-2">
              {{ auth.user.center_code }} — {{ auth.user.center_name }}
            </div>
            <div class="text-body-2 gp-text-muted">{{ auth.user.center_location }}</div>
          </template>

          <template v-else>
            <div class="text-caption gp-text-muted text-uppercase mb-1">Account Status</div>
            <div class="text-body-2 mb-3">Active (JWT-authenticated session)</div>
            <div class="text-caption gp-text-muted text-uppercase mb-1">Created ({{ tzLabel }})</div>
            <div class="gp-mono">{{ formatLocalDateTime(auth.user.created_at) }}</div>
          </template>
        </v-col>
      </v-row>
    </div>
  </div>
</template>

<script setup>
import PageHeader from '@/components/PageHeader.vue'
import StatusChip from '@/components/StatusChip.vue'
import { useAuthStore } from '@/stores/auth'
import { formatLocalDateTime, getLocalTimezoneLabel } from '@/utils/time'

const auth = useAuthStore()
const tzLabel = getLocalTimezoneLabel()
</script>
