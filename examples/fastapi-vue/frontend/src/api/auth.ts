/**
 * farfarfun 前端统一认证 API 封装（不保存任何 OIDC Token 或 Secret）。
 */

export interface CurrentUser {
  id: string
  username: string
  role: 'admin' | 'guest'
}

export async function fetchOidcConfig(): Promise<{ enabled: boolean }> {
  const res = await fetch('/api/v1/auth/oidc/config', { credentials: 'same-origin' })
  if (!res.ok) return { enabled: false }
  return res.json()
}

export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  const res = await fetch('/api/v1/auth/me', { credentials: 'same-origin' })
  if (!res.ok) return null
  return res.json()
}

export async function logout(): Promise<void> {
  await fetch('/api/v1/auth/logout', { method: 'POST', credentials: 'same-origin' })
}

/** 仅放行站内相对路径，拦截外部跳转（//evil.com）与 /login 自循环。 */
export function safeRedirectPath(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  if (!raw.startsWith('/') || raw.startsWith('//')) return null
  if (raw === '/login' || raw.startsWith('/login?')) return null
  return raw
}

/** 通过整页跳转进入后端 OIDC 登录端点（不要用 fetch/XHR）。 */
export function startOidcLogin(redirectQuery: unknown, appBase = '/web'): void {
  const safe = safeRedirectPath(redirectQuery)
  const next = safe ? `${appBase}${safe}` : `${appBase}/`
  window.location.assign(`/api/v1/auth/oidc/login?next=${encodeURIComponent(next)}`)
}
