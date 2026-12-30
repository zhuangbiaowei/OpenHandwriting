<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import Review from './Review.vue'
const reviewing = ref('')
const excluded = ref(false)
const attached = ref(false)
interface Point { x:number; y:number; t_ms:number; pressure?:number; tilt_x?:number; tilt_y?:number }
interface Stroke { device:string; points:Point[] }
interface Entry { id:string; text:string; strokes:number; points:number; created_at:string }
interface RecordData { sample:{image?:string;region_px:number[];trajectory:Point[][]; text:string; style:string}; devices:string[] }
const props = defineProps<{base:string; title:string; language:string}>()
const emit = defineEmits<{close:[]}>()
const pad = ref<HTMLCanvasElement>()
const text = ref(''), consent = ref(''), message = ref(''), error = ref('')
const pressure = ref(false), tilt = ref(false), penOnly = ref(false)
const entries = ref<Entry[]>([]), selected = ref('')
const busy = ref(false), playing = ref(false), speed = ref(1)
const points = ref(0), count = ref(0), reading = ref(''), active = ref(false)
const locked = computed(() => busy.value || playing.value || active.value)
const dirty = computed(() => !selected.value && !!(count.value || text.value))
const width = 1200, height = 600
let strokes: Stroke[] = [], undone: Stroke[] = []
let pointer: number | null = null, origin = 0, frame = 0

function draw(p:Point, prev?:Point) {
  const ctx = pad.value!.getContext('2d')!
  const size = p.pressure === undefined ? 4 : 1.5 + p.pressure * 6
  ctx.fillStyle = ctx.strokeStyle = '#163a35'
  ctx.beginPath()
  if (!prev) {
    ctx.arc(p.x,p.y,size/2,0,Math.PI*2)
    ctx.fill()
  } else {
    ctx.lineWidth = size
    ctx.lineCap = 'round'
    ctx.moveTo(prev.x,prev.y)
    ctx.lineTo(p.x,p.y)
    ctx.stroke()
  }
}
function blank() { pad.value?.getContext('2d')?.clearRect(0,0,width,height) }
function redraw() {
  blank()
  for (const stroke of strokes) stroke.points.forEach((p,i,a) => draw(p,a[i-1]))
  points.value = strokes.reduce((n,s)=>n+s.points.length,0)
  count.value = strokes.length
  reading.value = [...new Set(strokes.map(s=>s.device))].join(' / ')
}
function record(e:PointerEvent) {
  if (points.value >= 50000) { error.value='已达 50000 点，请保存后另起一页。'; return }
  const box = pad.value!.getBoundingClientRect()
  const line = strokes.at(-1)!.points
  const prev = line.at(-1)
  const last = prev ?? strokes.at(-2)?.points.at(-1)
  const p:Point = {
    x:Math.max(0, Math.min(width-0.01, (e.clientX-box.left)*width/box.width)),
    y:Math.max(0, Math.min(height-0.01, (e.clientY-box.top)*height/box.height)),
    t_ms:Math.max(last?.t_ms ?? 0, e.timeStamp-origin)
  }
  if (e.pointerType==='pen' && e.type!=='pointerup') {
    if (pressure.value && Number.isFinite(e.pressure)) p.pressure=e.pressure
    if (tilt.value && Number.isFinite(e.tiltX) && Number.isFinite(e.tiltY)) {
      p.tilt_x=e.tiltX
      p.tilt_y=e.tiltY
    }
  }
  line.push(p)
  points.value++
  draw(p,prev)
  reading.value = e.pointerType + (p.pressure == null ? '' : ' · 压力 '+p.pressure.toFixed(2))
    + (p.tilt_x == null ? '' : ' · 倾角 '+p.tilt_x+'° / '+p.tilt_y+'°')
}
function start(e:PointerEvent) {
  if (locked.value || selected.value || e.button!==0 || !e.isPrimary ||
      (penOnly.value && e.pointerType!=='pen') || !['touch','mouse','pen'].includes(e.pointerType)) return
  if (points.value>=50000 || strokes.length>=2000) { error.value='本页已满，请保存后另起一页。'; return }
  pad.value!.setPointerCapture(e.pointerId)
  pointer=e.pointerId
  active.value=true
  message.value=error.value=''
  if (!strokes.length) origin=e.timeStamp
  undone=[]
  strokes.push({device:e.pointerType,points:[]})
  count.value=strokes.length
  record(e)
}
function move(e:PointerEvent) {
  if (pointer!==e.pointerId) return
  const samples=e.getCoalescedEvents?.()
  if (samples?.length) samples.forEach(record)
  else record(e)
}
function finish(e:PointerEvent) {
  if (pointer!==e.pointerId) return
  if (e.type==='pointerup') record(e)
  else { error.value='输入中断，已保留收到的笔迹。'; }
  pointer=null
  active.value=false
}
function undo(redo=false) {
  const stroke=(redo?undone:strokes).pop()
  if (stroke) (redo?strokes:undone).push(stroke)
  redraw()
}
function reset() {
  excluded.value=false
  attached.value=false
  strokes=[]
  undone=[]
  selected.value=text.value=message.value=error.value=''
  redraw()
}
function discard() {
  return !dirty.value || window.confirm('当前页尚未保存，确定放弃吗？')
}
function stop() {
  cancelAnimationFrame(frame)
  playing.value=false
  redraw()
}
function replay() {
  if (playing.value) return stop()
  blank()
  playing.value=true
  let i=0, j=0
  const since=performance.now()
  function step(now:number) {
    const until=(now-since)*speed.value
    while (i<strokes.length) {
      const line=strokes[i].points
      if (line[j].t_ms>until) { frame=requestAnimationFrame(step); return }
      draw(line[j],line[j-1])
      if (++j===line.length) { i++; j=0 }
    }
    playing.value=false
  }
  frame=requestAnimationFrame(step)
}
function scripts(value:string) {
  const rules = { Hani:/\p{Script=Han}/u, Latn:/\p{Script=Latin}/u, Hira:/\p{Script=Hiragana}/u,
    Kana:/\p{Script=Katakana}/u, Hang:/\p{Script=Hangul}/u, Arab:/\p{Script=Arabic}/u,
    Zyyy:/\p{Script=Common}/u, Zinh:/\p{Script=Inherited}/u }
  return Object.entries(rules).filter(([,rule])=>rule.test(value)).map(([key])=>key)
}
async function request(path='', init:RequestInit={}) {
  const res=await fetch(props.base+path,{cache:'no-store',...init})
  if (!res.ok) throw new Error(res.status===422?'请检查授权编号、文本及轨迹范围。':'操作失败，请检查档案和本地服务。')
  return res
}
async function run(task:()=>Promise<void>) {
  busy.value=true
  error.value=''
  try { await task() } catch(e) { error.value=(e as Error).message }
  finally { busy.value=false }
}
async function refresh() { entries.value=await (await request()).json() }
function save() {
  run(async()=>{
    const data = {text:text.value,consent_ref:consent.value,scripts:scripts(text.value),
      trajectory:strokes.map(s=>s.points),devices:strokes.map(s=>s.device)}
    const res=await request('',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
    selected.value=(await res.json()).id
    message.value='已保存，待校对。点击「新一页」继续书写。'
    await refresh()
  })
}
function load(id:string) {
  if (!discard()) return
  run(async()=>{
    const data:RecordData=await (await request('/'+id)).json()
    reset()
    selected.value=id
    excluded.value=(await (await request('/'+id+'/annotations')).json()).items[0].status==='excluded'
    attached.value=!!data.sample.image
    text.value=data.sample.text
    const entry=entries.value.find(item=>item.id===id)
    if(entry)entry.text=data.sample.text
    message.value='只读 · 采集时风格：'+data.sample.style
    const [,,w,h]=data.sample.region_px
    const scale=Math.min(width/w,height/h)
    strokes=data.sample.trajectory.map((line,i)=>({device:data.devices[i],points:line.map(p=>({
      ...p,x:(width-w*scale)/2+p.x*scale,y:(height-h*scale)/2+p.y*scale
    }))}))
    redraw()
  })
}
function remove() {
  if (!window.confirm('删除本页轨迹、转写文本及标注历史？此操作无法撤销。')) return
  run(async()=>{ await request('/'+selected.value,{method:'DELETE'}); reset(); await refresh() })
}
function leave(e:BeforeUnloadEvent) {
  if (dirty.value) { e.preventDefault(); e.returnValue=true }
}
onMounted(()=>{window.addEventListener('beforeunload',leave);run(refresh)})
onBeforeUnmount(()=>{window.removeEventListener('beforeunload',leave);cancelAnimationFrame(frame)})
</script>

<template>
  <Review v-if="reviewing" :ink="reviewing" :base="base+'/'+selected" :language="language"
    :title="title" @close="reviewing='';load(selected)" />
  <main v-show="!reviewing" class="ink">
    <button :disabled="busy || active" @click="discard() && emit('close')">← 返回笔迹档案</button>
    <div class="row"><h1>在线书写</h1><button :disabled="locked" @click="discard() && reset()">＋ 新一页</button></div>
    <p>{{ title }}</p>
    <div class="work">
      <section>
        <label>对应文字
          <input v-model="text" placeholder="输入本页要写的文字" :disabled="!!selected || locked" maxlength="500"
            :dir="language==='ar'?'rtl':'auto'" :lang="language">
        </label>
        <div v-if="!selected" class="options">
          <label><input type="checkbox" v-model="penOnly" :disabled="locked">仅手写笔</label>
          <label><input type="checkbox" v-model="pressure" :disabled="locked">记录笔压</label>
          <label><input type="checkbox" v-model="tilt" :disabled="locked">记录倾角</label>
          <small>确认手写笔支持后再开启传感器选项。</small>
        </div>
        <canvas ref="pad" :width="width" :height="height" aria-label="笔迹画布"
          @pointerdown.prevent="start" @pointermove="move" @pointerup="finish"
          @pointercancel="finish" @lostpointercapture="finish" @contextmenu.prevent></canvas>
        <div class="row"><small>{{ count }} 笔 · {{ points }} 点</small><small>{{ reading }}</small></div>
        <div class="row tools">
          <div v-if="!selected">
            <button :disabled="locked || !count" @click="undo()">撤销</button>
            <button :disabled="locked || !undone.length" @click="undo(true)">重做</button>
            <button :disabled="locked || !count" @click="undone=[...strokes].reverse();strokes=[];redraw()">清空</button>
          </div>
          <div>
            <select v-model="speed" :disabled="locked" aria-label="回放速度">
              <option v-for="n in [0.5,1,2,4]" :key="n" :value="n">{{ n }}×</option>
            </select>
            <button :disabled="!count || busy || active" @click="replay">{{ playing?'停止':'回放' }}</button>
          </div>
        </div>
        <p v-if="error" role="alert">{{ error }}</p>
        <p role="status">{{ message }}</p>
        <form v-if="!selected" @submit.prevent="save">
          <label>本地授权记录编号
            <input required v-model.trim="consent" maxlength="96" pattern="[a-zA-Z0-9][a-zA-Z0-9_\-]{0,95}"
              placeholder="本人书写可填 self，代采请填授权记录编号">
          </label>
          <small>仅保存本人或已获授权的笔迹。编号使用字母、数字、下划线或短横线。</small>
          <button class="primary" :disabled="locked || !count || !text.trim() || !consent">保存轨迹</button>
        </form>
        <div class="row" v-else>
          <button :disabled="locked" @click="reviewing=pad!.toDataURL()">文字校对</button>
          <small v-if="excluded">已排除，暂停导出</small>
          <small v-else-if="attached">含图片附件，请从档案导出数据集</small>
          <a v-else :href="base+'/'+selected+'?download=true'" download>下载 JSONL</a>
          <button class="danger" :disabled="locked" @click="remove">删除轨迹</button>
        </div>
      </section>
      <section>
        <h2>已保存 · {{ entries.length }}</h2>
        <p v-if="!entries.length">保存后可在这里查看、回放或下载。</p>
        <button v-for="entry in entries" :key="entry.id" :disabled="locked" class="entry"
          :aria-pressed="selected===entry.id" @click="load(entry.id)">
          <b dir="auto">{{ entry.text }}</b><small>{{ entry.strokes }} 笔 · {{ entry.points }} 点</small>
          <small>{{ entry.created_at }} UTC</small>
        </button>
      </section>
    </div>
  </main>
</template>

<style scoped>
.ink {max-width:1350px;margin:auto;padding:24px 4%}
.work {display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:30px}
section {min-width:0}
canvas {display:block;touch-action:none;user-select:none;width:100%;height:auto;outline:1px solid #ccd7cd;
  margin:16px 0 8px;background-color:white;cursor:crosshair;
  background-image:linear-gradient(#76928a22 1px,transparent 1px),linear-gradient(90deg,#76928a22 1px,transparent 1px);
  background-size:6.25% 12.5%}
.options {display:flex;gap:10px;align-items:center;flex-wrap:wrap}
label {margin:0}
input[type=checkbox] {width:auto;display:inline;margin-right:6px}
.tools, form button, small {margin-top:10px}
.entry {width:100%;text-align:start;overflow-wrap:anywhere;margin-top:10px;background:white}
.entry[aria-pressed=true] {background:#e0ede5}
a {color:#215343}
@media(max-width:820px){.work{grid-template-columns:1fr}}
</style>
