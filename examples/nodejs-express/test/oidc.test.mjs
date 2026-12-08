import assert from 'node:assert/strict'
import test from 'node:test'

import { loadConfig, safeNextPath } from '../src/config.mjs'
import { createApp } from '../src/server.mjs'

function makeTestConfig() {
  return loadConfig({
    OIDC_ISSUER: 'https://id.farfarfun.com',
    OIDC_CLIENT_ID: 'funread',
    OIDC_CLIENT_SECRET: 'super-secret',
    OIDC_REDIRECT_URI: 'https://read.farfarfun.com/api/v1/auth/oidc/callback',
    OIDC_ADMIN_SUBJECT: 'built-in/admin-uid',
    SESSION_SECRET: '0123456789abcdef0123456789abcdef0123456789abcdef',
    SESSION_COOKIE_SECURE: 'false', // 本地 HTTP 测试环回
  })
}

async function startServer(app) {
  return new Promise((resolve) => {
    const server = app.listen(0, '127.0.0.1', () => {
      const { port } = server.address()
      resolve({ server, baseUrl: `http://127.0.0.1:${port}` })
    })
  })
}

test('config validation & safeNextPath guard', () => {
  assert.throws(() => loadConfig({ OIDC_ISSUER: 'https://id.farfarfun.com' }), /五个 OIDC_\*/)
  assert.equal(safeNextPath('/books/12?page=2'), '/books/12?page=2')
  assert.equal(safeNextPath('https://evil.example.com/'), '/')
  assert.equal(safeNextPath('//evil.example.com/x'), '/')
  assert.equal(safeNextPath('/ok\\bad'), '/')
})

test('Node.js Express Casdoor OIDC full lifecycle', async () => {
  let mockClaims = {
    iss: 'https://id.farfarfun.com',
    sub: 'farfarfun/alice',
    preferred_username: 'alice',
  }
  const fakeAdapter = {
    async createAuthorizationRedirect() {
      return {
        url: 'https://id.farfarfun.com/login/oauth/authorize?code_challenge_method=S256',
        codeVerifier: 'v-123',
        state: 's-123',
        nonce: 'n-123',
      }
    },
    async exchangeCallback() {
      return mockClaims
    },
  }

  const app = createApp(makeTestConfig(), fakeAdapter)
  const { server, baseUrl } = await startServer(app)
  try {
    let cookie = ''
    const req = async (path, options = {}) => {
      const res = await fetch(`${baseUrl}${path}`, {
        redirect: 'manual',
        ...options,
        headers: {
          ...(cookie ? { Cookie: cookie } : {}),
          ...(options.headers || {}),
        },
      })
      const setCookie = res.headers.get('set-cookie')
      if (setCookie) cookie = setCookie.split(';')[0]
      return res
    }

    // 1. 探测与关闭本地登录
    const cfgRes = await req('/api/v1/auth/oidc/config')
    assert.deepEqual(await cfgRes.json(), { enabled: true })
    assert.equal((await req('/api/v1/auth/login', { method: 'POST' })).status, 404)

    // 2. 普通用户登录
    const loginRes = await req('/api/v1/auth/oidc/login?next=/shelf/1')
    assert.equal(loginRes.status, 302)
    const cbRes = await req('/api/v1/auth/oidc/callback?code=ok&state=s-123')
    assert.equal(cbRes.status, 303)
    assert.equal(cbRes.headers.get('location'), '/shelf/1')

    const meRes = await req('/api/v1/auth/me')
    const me = await meRes.json()
    assert.equal(me.role, 'guest')
    assert.ok(me.username.startsWith('sso_alice_'))
    assert.equal((await req('/api/v1/admin/stats')).status, 403)

    // 3. 超级管理员登录
    mockClaims = {
      iss: 'https://id.farfarfun.com',
      sub: 'built-in/admin-uid',
      preferred_username: 'admin',
    }
    await req('/api/v1/auth/oidc/login')
    assert.equal((await req('/api/v1/auth/oidc/callback?code=ok&state=s-123')).status, 303)
    assert.equal((await req('/api/v1/admin/stats')).status, 200)

    // 4. 登出后失效
    assert.equal((await req('/api/v1/auth/logout', { method: 'POST' })).status, 200)
    assert.equal((await req('/api/v1/auth/me')).status, 401)

    // 5. 错误 issuer 被拦截
    mockClaims = { iss: 'https://other.example.com', sub: 'built-in/admin-uid' }
    await req('/api/v1/auth/oidc/login')
    assert.equal((await req('/api/v1/auth/oidc/callback?code=ok&state=s-123')).status, 400)
  } finally {
    server.close()
  }
})
