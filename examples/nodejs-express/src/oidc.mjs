/**
 * 基于官方 openid-client v6 的 Casdoor OIDC 适配器（Authorization Code + PKCE S256）。
 */
import * as client from 'openid-client'

export function createOpenIdClientAdapter(oidcConfig) {
  let discoveredPromise = null

  async function getConfiguration() {
    if (!discoveredPromise) {
      discoveredPromise = client
        .discovery(new URL(oidcConfig.issuer), oidcConfig.clientId, oidcConfig.clientSecret)
        .catch((err) => {
          discoveredPromise = null
          throw err
        })
    }
    return discoveredPromise
  }

  return {
    async createAuthorizationRedirect() {
      const configuration = await getConfiguration()
      const codeVerifier = client.randomPKCECodeVerifier()
      const codeChallenge = await client.calculatePKCECodeChallenge(codeVerifier)
      const state = client.randomState()
      const nonce = client.randomNonce()

      const redirectTo = client.buildAuthorizationUrl(configuration, {
        redirect_uri: oidcConfig.redirectUri,
        scope: 'openid profile email',
        code_challenge: codeChallenge,
        code_challenge_method: 'S256',
        state,
        nonce,
      })

      return { url: redirectTo.href, codeVerifier, state, nonce }
    },

    async exchangeCallback(currentUrl, { codeVerifier, state, nonce }) {
      const configuration = await getConfiguration()
      const tokens = await client.authorizationCodeGrant(configuration, currentUrl, {
        pkceCodeVerifier: codeVerifier,
        expectedState: state,
        expectedNonce: nonce,
        idTokenExpected: true,
      })
      const claims = tokens.claims()
      if (!claims || !claims.iss || !claims.sub) {
        throw new Error('ID Token 缺少有效身份声明')
      }
      return claims
    },
  }
}
