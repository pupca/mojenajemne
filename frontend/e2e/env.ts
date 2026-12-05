/* Where the e2e stack runs: its own backend, frontend, database, media and mail, apart from dev. */
import path from 'node:path'

export const BACKEND_DIR = path.resolve(import.meta.dirname, '../../backend')
const E2E_DIR = path.join(BACKEND_DIR, '.e2e')
/** Captured e-mails (filebased backend), read by the signing spec. */
export const MAIL_DIR = path.join(E2E_DIR, 'mail')
export const BACKEND_URL = 'http://127.0.0.1:8001'
export const BASE_URL = 'http://localhost:5174'
export const PYTHON = process.env.E2E_PYTHON ?? path.join(BACKEND_DIR, '.venv/bin/python')
export const DEMO_PASSWORD = 'demo-heslo-2026'

/** The dev database URL with `_e2e` appended to its name; `manage.py e2e_db` refuses any other. */
function databaseUrl() {
  const url = new URL(process.env.DATABASE_URL ?? 'postgres://mojenajemne:mojenajemne@localhost:5432/mojenajemne')
  url.pathname = `${url.pathname.replace(/_e2e$/, '')}_e2e`
  return url.toString()
}

export const backendEnv: NodeJS.ProcessEnv = {
  ...process.env,
  DJANGO_DEBUG: '1',
  // Close the DB connection after each request: runserver uses a new thread per request.
  DJANGO_CONN_MAX_AGE: '0',
  DATABASE_URL: databaseUrl(),
  MEDIA_ROOT: path.join(E2E_DIR, 'media'),
  DJANGO_EMAIL_BACKEND: 'django.core.mail.backends.filebased.EmailBackend',
  EMAIL_FILE_PATH: MAIL_DIR,
  APP_BASE_URL: BASE_URL,
  DJANGO_CSRF_TRUSTED_ORIGINS: BASE_URL,
}
