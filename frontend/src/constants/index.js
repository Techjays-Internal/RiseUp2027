// Product name in one place: change here to rebrand the whole UI.
export const APP_NAME = 'Nextday'
export const APP_TAGLINE = 'Know what your business needs tomorrow'

export const API_BASE = import.meta.env.VITE_API_BASE || '/api'
export const UNAUTHORIZED_EVENT = 'auth:unauthorized'

export const JOB_POLL_MS = 2000
export const HEALTH_POLL_MS = 20000

export const ACCEPTED_FILE_TYPES = '.csv,.xlsx,.xls,.xlsm'
export const MAX_UPLOAD_MB = 10
export const MIN_PASSWORD_LENGTH = 8

export const ACTIVE_JOB_STATUSES = ['queued', 'running']
export const MAX_ATTACHED_FILES = 5

export const ROUTES = {
  home: '/',
  login: '/login',
  onboarding: '/onboarding',
  app: '/app',
  chat: '/app/chat',
  runs: '/app/runs',
  procurement: '/app/procurement',
  seller: '/app/seller',
  threads: '/app/threads',
  profile: '/app/profile',
}
