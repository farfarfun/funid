<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { fetchOidcConfig, startOidcLogin } from '@/api/auth'

const route = useRoute()
const loading = ref(true)
const oidcEnabled = ref(false)

onMounted(async () => {
  try {
    const cfg = await fetchOidcConfig()
    oidcEnabled.value = cfg.enabled
  } finally {
    loading.value = false
  }
})

function onLoginClick() {
  startOidcLogin(route.query.redirect)
}
</script>

<template>
  <main class="login-page">
    <section class="login-card">
      <h1>登录 farfarfun 应用</h1>
      <p v-if="loading">正在检测认证配置...</p>
      <template v-else-if="oidcEnabled">
        <p>本站已接入统一认证中心（id.farfarfun.com），支持 GitHub / Steam / 微信 / QQ / 支付宝 / 邮箱登录。</p>
        <button type="button" class="primary-btn" @click="onLoginClick">
          使用统一账号登录
        </button>
      </template>
      <p v-else>当前环境尚未配置 Casdoor SSO，请检查后端 config.toml。</p>
    </section>
  </main>
</template>
