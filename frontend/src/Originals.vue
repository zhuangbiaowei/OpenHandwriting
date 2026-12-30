<script setup lang="ts">
import { onMounted, ref } from 'vue'

import SegmentEditor from './SegmentEditor.vue'
import Review from './Review.vue'
const reviewing = ref<Original>()
const editing = ref<Original>()

interface Original {
  id: string
  filename: string
  source: 'scan' | 'photo'
  width: number
  height: number
  size: number
  sha256: string
  created_at: string
}
const props = defineProps<{ base: string; title: string; language:string }>()
const emit = defineEmits<{ close: []; busy: [value:boolean] }>()
const images = ref<Original[]>([])
const source = ref<'scan' | 'photo'>('scan')
const picker = ref<HTMLInputElement>()
const working = ref(false)
const status = ref('')
const failures = ref<string[]>([])
const preview = ref<HTMLDialogElement>()
const current = ref<Original>()
const confirming = ref(false)
const deleteError = ref('')

function lock(value: boolean) {
  working.value = value
  emit('busy', value)
}
async function request(path = '', init: RequestInit = {}) {
  const res = await fetch(props.base + path, { cache:'no-store', ...init })
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail
    throw new Error(typeof detail === 'string' ? detail : '操作失败，请检查文件和本地服务。')
  }
  return res
}
async function refresh() {
  try {
    images.value = await (await request()).json()
  } catch (e) {
    failures.value.push('无法读取列表：' + (e as Error).message)
  }
}
onMounted(async () => {
  lock(true)
  await refresh()
  lock(false)
})
async function upload(files: FileList | null) {
  if (!files?.length || working.value) return
  const batch = Array.from(files)
  const kind = source.value
  failures.value = []
  lock(true)
  try {
    for (const [i, file] of batch.entries()) {
      status.value = '正在上传 ' + (i + 1) + ' / ' + batch.length
      try {
        if (file.size > 20 * 1024 * 1024) throw new Error('超过 20 MiB。')
        await request('?source=' + kind, {
          method:'POST', body:file,
          headers:{'X-Filename':encodeURIComponent(file.name),'Content-Type':'application/octet-stream'}
        })
      } catch (e) {
        failures.value.push(file.name + ' · ' + (e as Error).message)
      }
    }
    status.value = '已保存 ' + (batch.length - failures.value.length) + ' / ' + batch.length + ' 张'
    await refresh()
  } finally {
    if (picker.value) picker.value.value = ''
    lock(false)
  }
}
function show(item: Original) {
  current.value = item
  confirming.value = false
  deleteError.value = ''
  preview.value?.showModal()
}
async function remove() {
  if (!current.value || working.value) return
  lock(true)
  try {
    await request('/' + current.value.id, { method:'DELETE' })
    preview.value?.close()
    status.value = '原件已删除'
    failures.value = []
    await refresh()
  } catch (e) { deleteError.value = (e as Error).message }
  finally { lock(false) }
}
</script>

<template>
  <Review v-if="reviewing" :base="base+'/'+reviewing.id" :title="reviewing.filename"
    :language="language" @close="reviewing=undefined;lock(false)" />
  <SegmentEditor v-else-if="editing" :base="base+'/'+editing.id+'/segments'" :name="editing.filename"
    @close="editing=undefined;lock(false)" />
  <main v-else class="originals">
    <button :disabled="working" @click="emit('close')">← 返回笔迹档案</button>
    <div class="row">
      <h1>手稿原件 · {{ images.length }}</h1>
      <select aria-label="原件来源" v-model="source" :disabled="working">
        <option value="scan">扫描件</option><option value="photo">照片</option>
      </select>
    </div>
    <p>{{ title }}</p>
    <input hidden ref="picker" type="file" multiple accept="image/jpeg,image/png"
      @change="upload(picker?.files ?? null)">
    <button class="drop" :disabled="working" @click="picker?.click()" @dragover.prevent
      @drop.prevent="upload($event.dataTransfer?.files ?? null)">
      <b>＋ 选择图片或拖放到此处</b>
      <small>可多选 JPEG、PNG · 单张不超过 20 MiB 和 3200 万像素</small>
    </button>
    <p>请只上传本人或已获授权的手稿。原图保留拍摄位置等元数据，仅存于本机。</p>
    <p role="status">{{ status }}</p>
    <p role="alert" v-for="(msg,i) in failures" :key="i">{{ msg }}</p>
    <div class="cards">
      <article v-for="item in images" :key="item.id">
        <button :disabled="working" @click="show(item)">
          <img loading="lazy" :src="base+'/'+item.id+'?view=thumb'" alt="">
          <b dir="auto">{{ item.filename }}</b>
          <small>{{ item.source==='scan'?'扫描件':'照片' }} · {{ item.width }} × {{ item.height }} px</small>
        </button>
        <button class="primary" :disabled="working" @click="editing=item;lock(true)">处理与切分</button>
        <button :disabled="working" @click="reviewing=item;lock(true)">文字校对</button>
        <footer><a :href="base+'/'+item.id" download>下载原件</a>
          <button :disabled="working" @click="show(item)">查看</button></footer>
      </article>
    </div>
    <dialog ref="preview" @cancel="working && $event.preventDefault()" @close="current=undefined">
      <template v-if="current">
        <div class="row"><b dir="auto">{{ current.filename }}</b>
          <button :disabled="working" @click="preview?.close()">关闭</button></div>
        <img :src="base+'/'+current.id+'?view=preview'" alt="手稿预览">
        <small>{{ current.size.toLocaleString() }} 字节 · {{ current.created_at }} UTC</small>
        <small>SHA-256　{{ current.sha256 }}</small>
        <p role="alert" v-if="deleteError">{{ deleteError }}</p>
        <p v-if="confirming">将删除本档案中的原件、缩略图、标注及修订历史，无法撤销。</p>
        <footer v-if="confirming">
          <button :disabled="working" @click="confirming=false">取消</button>
          <button :disabled="working" class="primary remove" @click="remove">确认删除</button>
        </footer>
        <footer v-else><a :href="base+'/'+current.id" download>下载原件</a>
          <button class="danger" @click="confirming=true">删除原件</button></footer>
      </template>
    </dialog>
  </main>
</template>

<style scoped>
.originals { max-width:1200px; margin:auto }
input[hidden] { display:none }
.drop { width:100%; border:1px dashed #729384; background:#eaf2ea; padding:32px 10px }
.drop:hover { background:#dcecdf }
small { margin:6px 0 }
img { display:block; width:100%; object-fit:contain; height:190px; background:#f5f5f0; margin:12px 0 }
article button { overflow-wrap:anywhere; min-width:0 }
article footer { margin-top:auto }
dialog { width:min(880px,94vw) }
dialog img { height:48vh }
a { color:#175c49; margin-right:auto }
</style>
