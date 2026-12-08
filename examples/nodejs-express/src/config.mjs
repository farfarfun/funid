/**
 * OIDC 与会话配置加载及严格校验。
 */

export function loadConfig(env = process.env) {
  const keys = [
    ['issuer', 'OIDC_ISSUER'],
    ['clientId', 'OIDC_CLIENT_ID'],
    ['clientSecret', 'OIDC_CLIENT_SECRET'],
    ['redirectUri', 'OIDC_REDIRECT_URI'],
    ['adminSubject', 'OIDC_ADMIN_SUBJECT'],
  ]

  const values = Object.fromEntries(keys.map(([k, envKey]) => [k, String(env[envKey] || '').trim()]))
  const populated = Object.values(values).filter(Boolean)

  let oidc = null
  if (populated.length > 0) {
    if (populated.length !== keys.length) {
      throw new Error('五个 OIDC_* 配置项必须全部设置')
    }
    const issuer = values.issuer.replace(/\/+$/, '')
    const issuerUrl = new URL(issuer)
    if (issuerUrl.protocol !== 'https:' || issuerUrl.pathname !== '/' || issuerUrl.search || issuerUrl.hash) {
      throw new Error('OIDC_ISSUER 必须是无路径的 HTTPS 地址')
    }
    const redirectUrl = new URL(values.redirectUri)
    if (redirectUrl.protocol !== 'https:' || redirectUrl.search || redirectUrl.hash) {
      throw new Error('OIDC_REDIRECT_URI 必须是无查询参数和片段的 HTTPS 地址')
    }
    oidc = { ...values, issuer }
  }

  const sessionSecret = String(env.SESSION_SECRET || '').trim()
  if (oidc && sessionSecret.length < 32) {
    throw new Error('启用 OIDC 时 SESSION_SECRET 长度至少为 32 字符')
  }

  return {
    port: Number(env.PORT || 18821),
    oidc,
    sessionSecret: sessionSecret || 'dev-ephemeral-secret-do-not-use-in-production',
    sessionMaxAgeMs: Number(env.SESSION_MAX_AGE_MS || 2592000000),
    sessionCookieSecure: String(env.SESSION_COOKIE_SECURE ?? 'true').toLowerCase() !== 'false',
  }
}

/**
 * 仅放行站内相对路径，拦截开放重定向、双斜杠、反斜杠与控制字符。
 */
export function safeNextPath(raw, fallback = '/') {
  if (typeof raw !== 'string' || !raw || raw.length > 512) return fallback
  if (!raw.startsWith('/') || raw.startsWith('//') || raw.includes('\\')) return fallback
  for (let i = 0; i < raw.length; i++) {
    const code = raw.charCodeAt(i)
    if (code < 32 || code === 127) return fallback
  }
  try {
    const parsed = new URL(raw, 'https://placeholder.local')
    if (parsed.origin !== 'https://placeholder.local') return fallback
    return `${parsed.pathname}${parsed.search}`
  } catch {
    return fallback
  }
}
