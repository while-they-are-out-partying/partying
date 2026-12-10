<template>
  <v-layout class="min-h-screen">
    <v-navigation-drawer
      v-model="drawer"
      :rail="rail"
      width="256"
      color="surface"
      class="border-e"
    >
      <div class="d-flex align-center px-4 py-3 gp-border-bottom" style="height: 56px;">
        <v-icon color="primary" size="22" class="mr-2">mdi-shield-lock-outline</v-icon>
        <span v-if="!rail" class="text-subtitle-1 font-weight-semibold text-on-surface">
          Ghost Paper
        </span>
      </div>

      <div v-if="!rail && auth.user" class="px-4 py-3 gp-border-bottom">
        <div class="text-caption gp-text-muted text-uppercase font-weight-medium">
          {{ roleLabel }}
        </div>
        <div class="text-body-2 font-weight-medium text-truncate mt-1">
          {{ auth.user.name }}
        </div>
      </div>

      <v-list density="compact" nav class="px-2 py-3">
        <v-list-item
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          :prepend-icon="item.icon"
          :title="item.title"
          color="primary"
          rounded="md"
          class="mb-1"
        />
      </v-list>

      <template #append>
        <div class="pa-2 gp-border-bottom" style="border-top: 1px solid #E5E7EB;">
          <v-list density="compact" nav>
            <v-list-item
              to="/profile"
              prepend-icon="mdi-account-cog-outline"
              title="Profile & Keys"
              color="primary"
              rounded="md"
            />
          </v-list>
        </div>
      </template>
    </v-navigation-drawer>

    <v-app-bar flat height="56" color="surface" class="gp-border-bottom px-2">
      <v-btn
        icon="mdi-menu"
        variant="text"
        color="secondary"
        @click="toggleDrawer"
      />
      <v-btn
        icon="mdi-dock-left"
        variant="text"
        color="secondary"
        class="d-none d-md-inline-flex"
        @click="rail = !rail"
      />

      <v-breadcrumbs :items="breadcrumbs" density="compact" class="text-body-2 ml-2 d-none d-sm-flex">
        <template #divider>
          <v-icon size="14">mdi-chevron-right</v-icon>
        </template>
      </v-breadcrumbs>

      <v-spacer />

      <v-chip
        :color="isOnline ? 'success' : 'warning'"
        variant="tonal"
        class="mr-3"
        label
      >
        <v-icon start size="14">
          {{ isOnline ? 'mdi-wifi' : 'mdi-wifi-off' }}
        </v-icon>
        {{ isOnline ? 'Online' : 'Offline Mode' }}
      </v-chip>

      <v-menu>
        <template #activator="{ props }">
          <v-btn v-bind="props" variant="text" color="on-surface" class="px-2">
            <v-icon start size="18" color="secondary">mdi-account-circle-outline</v-icon>
            <span class="d-none d-sm-inline mr-1">{{ auth.user?.name }}</span>
            <v-icon size="16">mdi-chevron-down</v-icon>
          </v-btn>
        </template>
        <v-list density="compact" min-width="200">
          <v-list-item to="/profile" prepend-icon="mdi-account-outline" title="My Profile" />
          <v-divider class="my-1" />
          <v-list-item
            prepend-icon="mdi-logout"
            title="Sign Out"
            base-color="error"
            @click="handleLogout"
          />
        </v-list>
      </v-menu>
    </v-app-bar>

    <v-main class="bg-background">
      <v-container fluid class="pa-5 pa-md-7" style="max-width: 1440px;">
        <router-view />
      </v-container>
    </v-main>
  </v-layout>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const drawer = ref(true)
const rail = ref(false)
const isOnline = ref(navigator.onLine)

function updateOnline() {
  isOnline.value = navigator.onLine
}

onMounted(() => {
  window.addEventListener('online', updateOnline)
  window.addEventListener('offline', updateOnline)
})

onUnmounted(() => {
  window.removeEventListener('online', updateOnline)
  window.removeEventListener('offline', updateOnline)
})

function toggleDrawer() {
  drawer.value = !drawer.value
}

const ROLE_LABELS = {
  administrator: 'Administrator',
  question_setter: 'Question Setter',
  trustee: 'Trustee',
  examination_center: 'Examination Center',
  auditor: 'Auditor',
}

const roleLabel = computed(() => ROLE_LABELS[auth.role] || 'User')

const NAV_BY_ROLE = {
  administrator: [
    { title: 'Overview', to: '/admin/overview', icon: 'mdi-view-dashboard-outline' },
    { title: 'Question Bank', to: '/admin/questions', icon: 'mdi-database-search-outline' },
    { title: 'CSV Import', to: '/admin/csv-import', icon: 'mdi-file-delimited-outline' },
    { title: 'Import History', to: '/admin/import-history', icon: 'mdi-history' },
    { title: 'Setters & Directory', to: '/admin/directory', icon: 'mdi-account-group-outline' },
    { title: 'Paper Generation', to: '/admin/papers', icon: 'mdi-file-document-multiple-outline' },
    { title: 'Assignments & Release', to: '/admin/assignments', icon: 'mdi-send-lock-outline' },
    { title: 'Audit Logs', to: '/admin/audit', icon: 'mdi-shield-check-outline' },
  ],
  question_setter: [
    { title: 'Overview', to: '/setter/overview', icon: 'mdi-view-dashboard-outline' },
    { title: 'My Questions', to: '/setter/questions', icon: 'mdi-format-list-bulleted' },
    { title: 'Add Question', to: '/setter/add', icon: 'mdi-plus-box-outline' },
  ],
  trustee: [
    { title: 'Overview', to: '/trustee/overview', icon: 'mdi-view-dashboard-outline' },
    { title: 'Pending Approvals', to: '/trustee/approvals', icon: 'mdi-draw-pen' },
    { title: 'Approval History', to: '/trustee/history', icon: 'mdi-clipboard-check-outline' },
  ],
  examination_center: [
    { title: 'Center Overview', to: '/center/overview', icon: 'mdi-view-dashboard-outline' },
    { title: 'Assigned Papers & Offline', to: '/center/papers', icon: 'mdi-download-lock-outline' },
    { title: 'Retrieval History', to: '/center/history', icon: 'mdi-history' },
  ],
  auditor: [
    { title: 'Auditor Overview', to: '/auditor/overview', icon: 'mdi-view-dashboard-outline' },
    { title: 'Audit Verification', to: '/auditor/audit', icon: 'mdi-shield-search' },
    { title: 'Assignment Integrity', to: '/auditor/assignments', icon: 'mdi-file-sign' },
    { title: 'Leak Investigation', to: '/auditor/leaks', icon: 'mdi-magnify-scan' },
  ],
}

const navItems = computed(() => NAV_BY_ROLE[auth.role] || [])

const breadcrumbs = computed(() => {
  const items = [{ title: 'Ghost Paper', disabled: false, to: auth.homeRouteForRole() }]
  if (route.meta?.title) {
    items.push({ title: route.meta.title, disabled: true })
  }
  return items
})

async function handleLogout() {
  await auth.logout()
  router.push('/login')
}
</script>
