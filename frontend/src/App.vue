<script setup lang="ts">
import { onMounted, ref } from 'vue'

const busy = ref(false)
const schema = ref('')
const error = ref('')

async function check() {
  busy.value = true
  schema.value = error.value = ''
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 5000)
  try {
    const response = await fetch('/api/health', { signal: controller.signal, cache: 'no-store' })
    if (response.status === 503) {
      error.value = 'SQLite 暂不可用，请检查数据目录和数据库版本。'
      return
    }
    if (!response.ok) throw new Error()
    const data = await response.json()
    if (data.status !== 'ok' || data.database !== 'sqlite' || !data.schema_version) throw new Error()
    schema.value = data.schema_version
  } catch {
    error.value = '无法连接本地服务，请确认后端已启动。'
  } finally {
    clearTimeout(timer)
    busy.value = false
  }
}
onMounted(check)
</script>

<template>
  <main>
    <header>✎　OpenHandwriting <i>Studio</i></header>
    <h1>本地环境检查</h1>
    <section aria-live="polite">
      <p v-if="busy">正在检查服务…</p>
      <p v-else-if="error" role="alert">{{ error }}</p>
      <template v-else>
        <p>●　服务已就绪</p>
        <dl>
          <dt>后端服务</dt><dd>FastAPI</dd>
          <dt>本地存储</dt><dd>SQLite</dd>
          <dt>笔迹数据规范</dt><dd>v{{ schema }}</dd>
        </dl>
      </template>
    </section>
    <button :disabled="busy" @click="check">重新检查</button>
  </main>
</template>

<style>
body { background:#faf9f3; color:#163934; font:16px/1.6 system-ui,sans-serif }
main { width:min(88%, 580px); margin:10vh auto }
header { font: bold 22px Georgia,serif }
h1 { margin:60px 0 18px; font-size:32px }
section { background:white; border:1px solid #deded4; padding:8px 24px; border-radius:12px }
p { color:#087354; font-weight:bold }
[role=alert] { color:#a33923 }
dl { display:grid; grid-template-columns:1fr auto; line-height:2.8; border-top:1px solid #eee }
dd { font-family:monospace; text-align:right }
button { margin-top:20px; border:0; border-radius:8px; padding:12px 20px; color:white; background:#14614f; cursor:pointer }
button:disabled { opacity:.6 }
</style>
