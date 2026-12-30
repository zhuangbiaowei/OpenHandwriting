<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import './style.css'
import Recompose from './Recompose.vue'
import Dataset from './Dataset.vue'
import Samples from './Samples.vue'
import Ink from './Ink.vue'
import Originals from './Originals.vue'
import Worksheet from './Worksheet.vue'

interface Writer { writer_id: string; name: string; notes: string; profile_count: number }
const languages = {
  'zh-CN': ['中文', '墨'], en: ['英文', 'Aa'], ja: ['日文', 'あ'],
  ko: ['韩文', '한'], ar: ['阿拉伯文', 'ع'], zh: ['中文（未指定地区）', '字']
}
type Language = keyof typeof languages
interface Profile { ink_count: number; original_count: number; profile_id: string; language: Language; style: string; notes: string }
const writers = ref<Writer[]>([])
const profiles = ref<Profile[]>([])
const transfer=ref<{path?:string;title?:string}>()
function finishTransfer(writer?:string){
  transfer.value=undefined
  if(writer){search.value='';reload(writer)}
}
const composing=ref<Profile>()
const browsing = ref<Profile>()
const ink = ref<Profile>()
const gallery = ref<Profile>()
const uploading = ref(false)
const templateProfile = ref<Profile>()
const selected = ref('')
const current = computed(() => writers.value.find(w => w.writer_id === selected.value))
const search = ref('')
const results = computed(() => writers.value.filter(w =>
  (w.name + ' ' + w.writer_id).toLowerCase().includes(search.value.trim().toLowerCase())))
const filter = ref('')
const visible = computed(() => profiles.value.filter(p => !filter.value || p.language === filter.value))
const busy = ref(false), error = ref(''), version = ref('')
const modal = ref<HTMLDialogElement>()
const kind = ref<'书写者' | '档案'>('书写者')
const action = ref<'新建' | '编辑' | '删除'>('新建')
const name = ref(''), notes = ref(''), language = ref<Language>('zh-CN')
const path = ref(''), formError = ref(''), saving = ref(false)
const originals = ref(0)
const blocked = computed(() => action.value === '删除' &&
  (kind.value === '书写者' ? !!current.value?.profile_count : originals.value > 0))

async function api<T>(url: string, method = 'GET', data?: object): Promise<T> {
  const response = await fetch('/api/' + url, {
    method, cache: 'no-store', signal: AbortSignal.timeout(6000),
    headers: data ? { 'Content-Type': 'application/json' } : {},
    body: data ? JSON.stringify(data) : undefined
  }).catch(() => { throw new Error('无法连接本地服务，请确认后端已启动。') })
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(response.status === 503 ? 'SQLite 暂不可用，请检查本地数据库。' :
      typeof detail === 'string' ? detail : '操作失败，请检查输入或重新连接。')
  }
  return response.status === 204 ? undefined as T : response.json()
}

async function reload(id = selected.value) {
  if (busy.value) return
  ink.value = undefined
  gallery.value = undefined
  templateProfile.value = undefined
  busy.value = true
  error.value = ''
  filter.value = ''
  profiles.value = []
  try {
    version.value = (await api<{ schema_version: string }>('health')).schema_version
    writers.value = await api<Writer[]>('writers')
    selected.value = writers.value.find(w => w.writer_id === id)?.writer_id || writers.value[0]?.writer_id || ''
    if (selected.value) profiles.value = await api<Profile[]>('writers/' + selected.value + '/profiles')
  } catch (e) {
    error.value = (e as Error).message
  } finally { busy.value = false }
}

function open(type: typeof kind.value, op: typeof action.value, profile?: Profile) {
  originals.value = (profile?.original_count || 0) + (profile?.ink_count || 0)
  kind.value = type
  action.value = op
  const writer = type === '书写者'
  const item = writer ? current.value : profile
  name.value = op === '新建' ? '' : (writer ? current.value?.name : profile?.style) || ''
  notes.value = op === '新建' ? '' : item?.notes || ''
  language.value = profile?.language || (filter.value as Language) || 'zh-CN'
  path.value = writer ? 'writers' + (op === '新建' ? '' : '/' + selected.value)
    : 'writers/' + selected.value + '/profiles' + (profile ? '/' + profile.profile_id : '')
  formError.value = ''
  modal.value?.showModal()
}

async function submit() {
  if (saving.value || blocked.value) return
  saving.value = true
  formError.value = ''
  try {
    const data = kind.value === '书写者' ? { name: name.value, notes: notes.value }
      : { language: language.value, style: name.value, notes: notes.value }
    const result = await api<{writer_id:string} | undefined>(path.value,
      { 新建:'POST', 编辑:'PUT', 删除:'DELETE' }[action.value], action.value === '删除' ? undefined : data)
    modal.value?.close()
    search.value = ''
    await reload(result?.writer_id || selected.value)
  } catch (e) { formError.value = (e as Error).message }
  finally { saving.value = false }
}
onMounted(() => reload())
</script>

<template>
  <header>
    <strong><svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#214f43"/>
      <path d="M5 22Q15 3 17 8T9 23Q25 9 20 19T27 17" fill="none" stroke="white" stroke-width="2"/>
    </svg>OpenHandwriting <i>Studio</i></strong>
    <button class="status" :disabled="busy || uploading || !!ink || !!composing || !!browsing || !!transfer" @click="reload()">
      {{ busy ? '检查中…' : error ? '连接异常' : '● 本地 SQLite · 数据规范 v' + version }}　↻ 重新检查
    </button>
  </header>
  <div v-if="error" role="alert">{{ error }}</div>
  <Dataset v-else-if="transfer" v-bind="transfer" @close="finishTransfer"/>
  <Recompose v-else-if="composing" :base="'/api/writers/'+selected+'/profiles/'+composing.profile_id"
    :title="[current?.name,languages[composing.language][0],composing.style].join(' / ')" :language="composing.language"
    @close="composing=undefined" />
  <Samples v-else-if="browsing" :base="'/api/writers/'+selected+'/profiles/'+browsing.profile_id"
    :title="[current?.name,languages[browsing.language][0],browsing.style].join(' / ')" :language="browsing.language"
    @close="browsing=undefined" />
  <Ink v-else-if="ink" :base="'/api/writers/'+selected+'/profiles/'+ink.profile_id+'/ink'"
    :title="[current?.name,languages[ink.language][0],ink.style].join(' / ')" :language="ink.language"
    @close="reload()" />
  <Originals v-else-if="gallery" :language="gallery.language" :base="'/api/writers/'+selected+'/profiles/'+gallery.profile_id+'/originals'"
    :title="[current?.name, languages[gallery.language][0], gallery.style].join(' / ')"
    @busy="uploading=$event" @close="reload()" />
  <Worksheet v-else-if="templateProfile" :profile-id="templateProfile.profile_id"
    :language="templateProfile.language" :label="languages[templateProfile.language][0]"
    :style-name="templateProfile.style" @close="templateProfile = undefined" />
  <div class="layout" v-else>
    <aside>
      <div class="row"><h2>书写者 · {{ writers.length }}</h2>
        <button class="add" :disabled="busy" @click="open('书写者','新建')">＋ 新建书写者</button>
      </div>
      <button :disabled="busy" @click="transfer={}">导入数据集</button>
      <input type="search" v-model="search" placeholder="搜索昵称或 ID" aria-label="搜索书写者">
      <div class="list">
        <button v-for="w in results" :key="w.writer_id" :aria-pressed="w.writer_id === selected"
          :disabled="busy" @click="reload(w.writer_id)">
          <b dir="auto">{{ w.name }}</b><small>#{{ w.writer_id.slice(0,8) }} · {{ w.profile_count }} 份档案</small>
        </button>
        <small v-if="!results.length && !busy">{{ writers.length ? '未找到匹配项' : '尚未添加书写者' }}</small>
      </div>
    </aside>
    <main v-if="!busy && current">
      <div class="row">
        <div><small :title="selected">书写者　/　#{{ selected.slice(0,8) }}</small>
          <h1 dir="auto">{{ current.name }}</h1></div>
        <div><button @click="open('书写者','编辑')">编辑书写者</button>
          <button class="danger" @click="open('书写者','删除')">删除书写者</button></div>
      </div>
      <p dir="auto" v-if="current.notes">{{ current.notes }}</p>
      <div class="row bar">
        <h2>笔迹档案 · {{ profiles.length }}</h2>
        <div><select v-model="filter" aria-label="筛选语言"><option value="">全部语言</option>
          <option v-for="(value,key) in languages" :key="key" :value="key">{{ value[0] }}</option>
        </select> <button class="primary" @click="open('档案','新建')">＋ 新建档案</button></div>
      </div>
      <div class="cards">
        <article v-for="p in visible" :key="p.profile_id">
          <div class="glyph" aria-hidden="true" :lang="p.language">{{ languages[p.language][1] }}</div>
          <small>{{ languages[p.language][0] }}</small>
          <h2 dir="auto">{{ p.style }}</h2><p dir="auto">{{ p.notes }}</p>
          <button @click="composing=p">笔迹重排实验</button>
          <button @click="browsing=p">样本与覆盖率</button>
          <button @click="ink=p">在线书写 · {{ p.ink_count }} 页</button>
          <button @click="gallery=p">手稿原件 · {{ p.original_count }} 张</button>
          <button @click="transfer={path:'/api/writers/'+selected+'/profiles/'+p.profile_id+'/dataset',
            title:[current.name,languages[p.language][0],p.style].join(' / ')}">导出数据集</button>
          <footer><button class="primary sheet" @click="templateProfile = p">采样模板</button>
            <button @click="open('档案','编辑',p)">编辑</button>
            <button class="danger" @click="open('档案','删除',p)">删除</button></footer>
        </article>
      </div>
      <p v-if="!visible.length">{{ filter ? '该语言暂无档案。' : '新建一份档案，为每种语言分别记录书写风格。' }}</p>
    </main>
    <main v-else-if="!busy" class="empty">
      <svg width="160" height="92" viewBox="0 0 160 92" aria-hidden="true">
        <g transform="rotate(-8 80 45)"><rect x="35" y="10" width="90" height="70" rx="5" fill="white" stroke="#9eab9e"/>
        <path d="M45 30h70M45 45h70M45 60h70" stroke="#d9dfd8"/>
        <path d="M40 52Q85 4 69 35T56 60Q100 22 89 44T112 42" stroke="#215343" fill="none" stroke-width="3"/></g>
      </svg>
      <h1>创建第一位书写者</h1><p>用昵称开始，再按语言和风格整理笔迹档案。数据保存在本机。</p>
      <button class="primary" @click="open('书写者','新建')">开始创建</button>
    </main>
  </div>
  <dialog ref="modal" aria-labelledby="title" @cancel="saving && $event.preventDefault()">
    <form @submit.prevent="submit">
      <h2 id="title">{{ action }}{{ kind }}</h2>
      <p v-if="blocked && originals">请先处理该档案的 {{ originals }} 份原件或轨迹，再删除档案。</p>
      <p v-else-if="blocked">请先处理该书写者的 {{ current?.profile_count }} 份档案，再删除书写者。</p>
      <p v-else-if="action === '删除'">确认删除{{ kind }}「<bdi>{{ name }}</bdi>」{{ kind === '档案' ? '（'+languages[language][0]+'）' : '' }}？此操作无法撤销。</p>
      <template v-else>
        <label v-if="kind === '档案'">语言<select v-model="language" :disabled="originals > 0">
          <option v-for="(value,key) in languages" :key="key" :value="key">{{ value[0] }}</option>
        </select><small v-if="originals">已有原件或轨迹，语言已锁定。</small></label>
        <label>{{ kind === '书写者' ? '昵称' : '风格名称' }}
          <input v-model.trim="name" required maxlength="80" dir="auto" :placeholder="kind === '书写者' ? '例如 小林' : '例如 日常笔记'">
        </label>
        <label>备注（可选）<textarea v-model="notes" dir="auto" maxlength="500" rows="3"></textarea></label>
      </template>
      <p v-if="formError" role="alert">{{ formError }}</p>
      <footer><button type="button" :disabled="saving" @click="modal?.close()">{{ blocked ? '关闭' : '取消' }}</button>
        <button v-if="!blocked" class="primary" :class="{remove:action==='删除'}"
          :disabled="saving || (action!=='删除' && !name.trim())">{{ action==='删除' ? '确认删除' : '保存' }}</button></footer>
    </form>
  </dialog>
</template>
