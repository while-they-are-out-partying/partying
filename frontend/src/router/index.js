import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AppLayout from '@/layouts/AppLayout.vue'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { public: true, title: 'Sign In' },
  },
  {
    path: '/unauthorized',
    name: 'unauthorized',
    component: () => import('@/views/auth/UnauthorizedView.vue'),
    meta: { public: true, title: 'Unauthorized' },
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: '', redirect: '/login' },
      {
        path: 'profile',
        component: () => import('@/views/auth/ProfileView.vue'),
        meta: { title: 'Profile' },
      },
      // Administrator
      {
        path: 'admin/overview',
        component: () => import('@/views/admin/AdminOverviewView.vue'),
        meta: { roles: ['administrator'], title: 'Admin Overview' },
      },
      {
        path: 'admin/questions',
        component: () => import('@/views/admin/QuestionBankView.vue'),
        meta: { roles: ['administrator'], title: 'Question Bank' },
      },
      {
        path: 'admin/csv-import',
        component: () => import('@/views/admin/CsvImportView.vue'),
        meta: { roles: ['administrator'], title: 'Flexible CSV Import' },
      },
      {
        path: 'admin/import-history',
        component: () => import('@/views/admin/ImportHistoryView.vue'),
        meta: { roles: ['administrator'], title: 'Import History' },
      },
      {
        path: 'admin/directory',
        component: () => import('@/views/admin/DirectoryView.vue'),
        meta: { roles: ['administrator'], title: 'Setters, Trustees & Centers' },
      },
      {
        path: 'admin/papers',
        component: () => import('@/views/admin/PaperGenerationView.vue'),
        meta: { roles: ['administrator'], title: 'Paper Generation' },
      },
      {
        path: 'admin/assignments',
        component: () => import('@/views/admin/AssignmentsReleaseView.vue'),
        meta: { roles: ['administrator'], title: 'Assignments & Release' },
      },
      {
        path: 'admin/audit',
        component: () => import('@/views/auditor/AuditVerificationView.vue'),
        meta: { roles: ['administrator'], title: 'Audit Logs & Integrity' },
      },
      // Question Setter
      {
        path: 'setter/overview',
        component: () => import('@/views/setter/SetterOverviewView.vue'),
        meta: { roles: ['question_setter'], title: 'Setter Overview' },
      },
      {
        path: 'setter/questions',
        component: () => import('@/views/setter/SetterQuestionsView.vue'),
        meta: { roles: ['question_setter'], title: 'My Questions' },
      },
      {
        path: 'setter/add',
        component: () => import('@/views/setter/QuestionEditorView.vue'),
        meta: { roles: ['question_setter'], title: 'Add Question' },
      },
      {
        path: 'setter/edit/:id',
        component: () => import('@/views/setter/QuestionEditorView.vue'),
        meta: { roles: ['question_setter'], title: 'Edit Question' },
      },
      // Trustee
      {
        path: 'trustee/overview',
        component: () => import('@/views/trustee/TrusteeOverviewView.vue'),
        meta: { roles: ['trustee'], title: 'Trustee Overview' },
      },
      {
        path: 'trustee/approvals',
        component: () => import('@/views/trustee/TrusteeApprovalsView.vue'),
        meta: { roles: ['trustee'], title: 'Pending Approvals' },
      },
      {
        path: 'trustee/history',
        component: () => import('@/views/trustee/TrusteeHistoryView.vue'),
        meta: { roles: ['trustee'], title: 'Approval History' },
      },
      // Examination Center
      {
        path: 'center/overview',
        component: () => import('@/views/center/CenterOverviewView.vue'),
        meta: { roles: ['examination_center'], title: 'Center Overview' },
      },
      {
        path: 'center/papers',
        component: () => import('@/views/center/CenterPapersView.vue'),
        meta: { roles: ['examination_center'], title: 'Assigned Papers & Offline Retrieval' },
      },
      {
        path: 'center/history',
        component: () => import('@/views/center/CenterHistoryView.vue'),
        meta: { roles: ['examination_center'], title: 'Retrieval History' },
      },
      // Auditor
      {
        path: 'auditor/overview',
        component: () => import('@/views/auditor/AuditorOverviewView.vue'),
        meta: { roles: ['auditor'], title: 'Auditor Overview' },
      },
      {
        path: 'auditor/audit',
        component: () => import('@/views/auditor/AuditVerificationView.vue'),
        meta: { roles: ['auditor'], title: 'Audit Verification' },
      },
      {
        path: 'auditor/assignments',
        component: () => import('@/views/auditor/AssignmentIntegrityView.vue'),
        meta: { roles: ['auditor'], title: 'Assignment Integrity' },
      },
      {
        path: 'auditor/leaks',
        component: () => import('@/views/auditor/LeakInvestigationView.vue'),
        meta: { roles: ['auditor'], title: 'Leak Investigation' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/auth/NotFoundView.vue'),
    meta: { public: true, title: 'Not Found' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta?.public) {
    if (to.path === '/login' && auth.isAuthenticated) {
      return auth.homeRouteForRole()
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return '/login'
  }

  const allowed = to.meta?.roles
  if (allowed && !allowed.includes(auth.role)) {
    return '/unauthorized'
  }
  return true
})

export default router
