/**
 * Express 应用装配：Casdoor OIDC 登录、本地用户映射与超级管理员守卫。
 */
import crypto from 'node:crypto'
import { fileURLToPath } from 'node:url'
import express from 'express'
import session from 'express-session'

import { loadConfig, safeNextPath } from './config.mjs'
import { createOpenIdClientAdapter } from './oidc.mjs'

export function createApp(config = loadConfig(), oidcAdapter = null) {
  const app = express()
  // 反代（Caddy / Nginx）后必须开启 trust proxy，否则 Secure Cookie 无法写入
  app.set('trust proxy', 1)
  app.use(express.json())
  app.use(
    session({
      name: 'funid_sid',
      secret: config.sessionSecret,
      resave: false,
      saveUninitialized: false,
      cookie: {
        httpOnly: true,
        secure: config.sessionCookieSecure,
        sameSite: 'lax',
        maxAge: config.sessionMaxAgeMs,
      },
    }),
  )

  // 示例内存用户表（生产环境请替换为 PostgreSQL / SQLite 并建 UNIQUE(oidc_issuer, oidc_subject)）
  const usersByIdentity = new Map()
  const usersById = new Map()
  const adapter = oidcAdapter || (config.oidc ? createOpenIdClientAdapter(config.oidc) : null)

  function requireUser(req, res, next) {
    const userId = req.session.userId
    if (!userId) return res.status(401).json({ detail: '请先登录' })
    const user = usersById.get(userId)
    if (!user || !user.isActive) {
      delete req.session.userId
      return res.status(403).json({ detail: '账号不可用' })
    }
    req.currentUser = user
    return next()
  }

  function requireAdmin(req, res, next) {
    return requireUser(req, res, () => {
      const user = req.currentUser
      if (
        user.role !== 'admin' ||
        !config.oidc ||
        user.oidcIssuer !== config.oidc.issuer ||
        user.oidcSubject !== config.oidc.adminSubject
      ) {
        return res.status(403).json({ detail: '需要管理员权限' })
      }
      return next()
    })
  }

  if (config.oidc) {
    app.post(['/api/v1/auth/login', '/api/v1/auth/register'], (_req, res) => {
      res.status(404).json({ detail: '请使用单点登录' })
    })
  }

  app.get('/api/v1/auth/oidc/config', (_req, res) => {
    res.json({ enabled: Boolean(config.oidc) })
  })

  app.get('/api/v1/auth/oidc/login', async (req, res) => {
    if (!config.oidc || !adapter) {
      return res.status(404).json({ detail: '未配置单点登录' })
    }
    try {
      const flow = await adapter.createAuthorizationRedirect()
      req.session.oidcFlow = {
        codeVerifier: flow.codeVerifier,
        state: flow.state,
        nonce: flow.nonce,
        next: safeNextPath(req.query.next),
      }
      return res.redirect(302, flow.url)
    } catch {
      return res.status(502).json({ detail: '单点登录服务暂不可用' })
    }
  })

  app.get('/api/v1/auth/oidc/callback', async (req, res) => {
    if (!config.oidc || !adapter) {
      return res.status(404).json({ detail: '未配置单点登录' })
    }
    const flow = req.session.oidcFlow
    delete req.session.oidcFlow
    if (!flow) {
      return res.status(400).json({ detail: '缺少单点登录状态' })
    }

    let claims
    try {
      const currentUrl = new URL(req.originalUrl, config.oidc.redirectUri)
      claims = await adapter.exchangeCallback(currentUrl, flow)
    } catch {
      return res.status(400).json({ detail: '单点登录校验失败' })
    }

    if (claims.iss !== config.oidc.issuer || !claims.sub || String(claims.sub).length > 255) {
      return res.status(400).json({ detail: '单点登录身份无效' })
    }

    const subject = String(claims.sub)
    const identityKey = `${config.oidc.issuer}\0${subject}`
    const role = subject === config.oidc.adminSubject ? 'admin' : 'guest'

    let user = usersByIdentity.get(identityKey)
    if (!user) {
      const digest = crypto.createHash('sha256').update(identityKey).digest('hex').slice(0, 16)
      const preferred = String(claims.preferred_username || subject.split('/').pop() || 'user')
        .replace(/[^A-Za-z0-9_-]/g, '_')
        .slice(0, 32)
      user = {
        id: crypto.randomUUID(),
        username: `sso_${preferred || 'user'}_${digest}`,
        role,
        isActive: true,
        oidcIssuer: config.oidc.issuer,
        oidcSubject: subject,
      }
      usersByIdentity.set(identityKey, user)
      usersById.set(user.id, user)
    }

    if (!user.isActive) {
      delete req.session.userId
      return res.status(403).json({ detail: '账号已停用' })
    }
    user.role = role
    req.session.userId = user.id

    const nextPath = safeNextPath(flow.next)
    return res.redirect(303, nextPath)
  })

  app.get('/api/v1/auth/me', requireUser, (req, res) => {
    const { id, username, role } = req.currentUser
    res.json({ id, username, role })
  })

  app.post('/api/v1/auth/logout', (req, res) => {
    req.session.destroy(() => {
      res.clearCookie('funid_sid')
      res.json({ ok: true })
    })
  })

  app.get('/api/v1/admin/stats', requireAdmin, (req, res) => {
    res.json({ operator: req.currentUser.username, status: 'ok' })
  })

  app.locals.usersByIdentity = usersByIdentity
  return app
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const cfg = loadConfig()
  const app = createApp(cfg)
  app.listen(cfg.port, '127.0.0.1', () => {
    console.log(`funid nodejs-express example listening on http://127.0.0.1:${cfg.port}`)
  })
}
