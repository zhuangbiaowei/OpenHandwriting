<script setup lang="ts">
import { computed, ref } from 'vue'
import { generate, renderSheet, tiers, type Lang, type Tier } from './worksheet'

const props = defineProps<{ language: Lang; profileId: string; styleName: string; label: string }>()
const emit = defineEmits<{ close: [] }>()
const tier = ref<Tier>('basic')
const frame = ref<HTMLIFrameElement>()
const ready = ref(false)
const sheet = computed(() => generate(props.language, tier.value))
const html = computed(() => renderSheet({ ...props, style: props.styleName, tier: tier.value }))
function download() {
  const url = URL.createObjectURL(new Blob([html.value], { type: 'text/html;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `OH-v1-${props.profileId.slice(0,8)}-${props.language}-${tier.value}.html`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
function printSheet() {
  frame.value?.contentWindow?.print()
}
</script>

<template>
  <div class="studio">
    <button @click="emit('close')">← 返回笔迹档案</button>
    <div class="row">
      <h1>采样模板</h1>
      <div><button @click="download">下载 HTML</button>
        <button class="primary" :disabled="!ready" @click="printSheet">打印 / 存为 PDF</button></div>
    </div>
    <p>{{ label }}　/　<bdi>{{ styleName }}</bdi></p>
    <div class="row">
      <div><button v-for="(text,key) in tiers" :key="key" :aria-pressed="tier === key"
        @click="if (tier !== key) { ready = false; tier = key }">{{ text }}</button></div>
      <strong aria-live="polite">{{ sheet.count }} {{ sheet.unit }} · {{ sheet.pages.length }} 页</strong>
    </div>
    <p v-if="tier === 'test'">仅供评测，单独保存。请勿用这些样本训练或补充个人档案。</p>
    <p v-else>标准版包含基础版正文。末行数字和符号不计入正文采样量。</p>
    <small>打印请选择 A4 纵向，关闭浏览器页眉和页脚。下载件包含风格名称和档案短 ID，不含昵称与备注。</small>
    <iframe :key="tier" ref="frame" title="手写采样模板预览" :srcdoc="html" @load="ready = true"></iframe>
  </div>
</template>

<style scoped>
.studio { max-width:930px; margin:auto; padding:20px 3% }
iframe { margin-top:14px; width:100%; height:72vh; border:1px solid #d5dbd7; background:#e3e8e4 }
strong { font:600 15px system-ui }
button[aria-pressed=true] { color:#155743; box-shadow:inset 0 0 0 1px #a7beb3 }
</style>
