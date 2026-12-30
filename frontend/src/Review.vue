<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps<{ base:string; title:string; ink?:string; language:string; initialTarget?:string }>()
const emit = defineEmits<{ close:[] }>()
const states = {pending:'未标注',draft:'待校对',confirmed:'已确认',excluded:'已排除'}
const kinds = {page:'整页',line:'整行',word:'单词',character:'单字'}
interface Revision {
  revision:number
  text:string
  status:keyof typeof states
  note:string
  created_at?:string
}
interface Item extends Revision {target:string;kind:keyof typeof kinds;stale:boolean}
const items=ref<Item[]>([]), index=ref(0), version=ref(0)
const originalText=ref('')
const active=computed(()=>items.value[index.value])
const text=ref(''), note=ref(''), message=ref(''), error=ref('')
const history=ref<Revision[]>([]), showHistory=ref(false)
const busy=ref(false), loaded=ref(false), zoom=ref(1), onlyPending=ref(false)
const dirty=computed(()=>!!active.value && (text.value!==active.value.text || note.value!==active.value.note))
const pending=(item:Item)=>item.status==='pending'||item.status==='draft'
const left=computed(()=>items.value.filter(pending).length)
const visible=computed(()=>items.value.map((item,i)=>({item,i})).filter(({item,i})=>
  !onlyPending.value||pending(item)||i===index.value))
const src=computed(()=>props.ink || props.base+'/segments/png?v='+version.value+
  (active.value?.target.startsWith('r-')?'&region='+active.value.target.slice(2):''))
function discard(){return !dirty.value || confirm('当前文字或备注尚未保存，确定放弃吗？')}
async function request(path='',method='GET',body?:object) {
  const res=await fetch(props.base+'/annotations'+path,{method,cache:'no-store',
    headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined})
  if(!res.ok){
    const detail=(await res.json().catch(()=>({}))).detail
    throw new Error(typeof detail==='string'?detail:'保存失败，请检查文字和备注长度。')
  }
  return res.status===204?null:res.json()
}
async function run(task:()=>Promise<void>){
  if(busy.value)return
  busy.value=true
  error.value=message.value=''
  try{await task()}catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
const candidate=ref<{text:string;lines:{confidence:number}[]}>()
function recognize(){
  run(async()=>{
    candidate.value=undefined
    const params=new URLSearchParams({revision:String(version.value)})
    if(active.value.target.startsWith('r-'))params.set('region',active.value.target.slice(2))
    const res=await fetch(props.base+'/segments/suggest?'+params,{method:'POST',cache:'no-store'})
    const result=await res.json()
    if(!res.ok)throw Error(result.detail||'识别失败')
    if(!result.text)throw Error('未识别到文字，请调整图像或手工转写。')
    candidate.value=result
  })
}
function useCandidate(){
  if(candidate.value && (!text.value||confirm('用识别结果替换输入框中的文字？保存前不会修改历史记录。'))){
    text.value=candidate.value.text
    candidate.value=undefined
  }
}
function choose(i:number){
  candidate.value=undefined
  if(i!==index.value){loaded.value=false;zoom.value=1}
  index.value=i
  text.value=active.value.text
  note.value=active.value.note
  showHistory.value=false
  history.value=[]
  error.value=message.value=''
}
async function refresh(){
  const data=await request()
  originalText.value=data.original_text
  version.value=data.segment_revision
  items.value=data.items
  choose(Math.max(0,items.value.findIndex(item=>item.target===props.initialTarget)))
}
function save(status:Exclude<keyof typeof states,'pending'>){
  run(async()=>{
    const item=active.value
    const result=await request('/'+item.target,'PUT',{
      text:text.value,note:note.value,status,revision:item.revision,segment_revision:version.value
    })
    candidate.value=undefined
    Object.assign(item,{status,revision:result.revision,text:text.value,note:note.value,stale:false})
    showHistory.value=false
    if(status!=='draft' && left.value){
      let next=items.value.findIndex((r,i)=>i>index.value && pending(r))
      if(next<0)next=items.value.findIndex(pending)
      choose(next)
    }
    message.value=states[status]+' · '+kinds[item.kind]+'已保存'
  })
}
function clear(){
  if(!confirm('永久清除此项的全部标注和修订历史？原始手稿或采集文字将保留。'))return
  run(async()=>{
    await request('/'+active.value.target+'?revision='+active.value.revision+'&segment_revision='+version.value,'DELETE')
    await refresh()
    message.value='标注已清除'
  })
}
function toggleHistory(){
  if(showHistory.value){showHistory.value=false;return}
  run(async()=>{history.value=await request('/'+active.value.target);showHistory.value=true})
}
function leave(event:BeforeUnloadEvent){if(dirty.value){event.preventDefault();event.returnValue=true}}
onMounted(()=>{window.addEventListener('beforeunload',leave);run(refresh)})
onBeforeUnmount(()=>window.removeEventListener('beforeunload',leave))
</script>

<template>
  <main class="review">
    <div class="row">
      <button :disabled="busy" @click="discard() && emit('close')">← {{ initialTarget?'返回样本':ink?'返回书写':'返回原件' }}</button>
      <h1>文字标注与校对</h1>
      <span>待处理 {{ left }} / {{ items.length }}</span>
    </div>
    <p dir="auto">{{ title }}</p>
    <div v-if="error" role="alert">{{ error }}</div>
    <div v-if="active" class="desk">
      <section>
        <div class="row">
          <h2>{{ index+1 }} · {{ kinds[active.kind] }}　{{ states[active.status] }}</h2>
          <select aria-label="预览缩放" v-model="zoom">
            <option v-for="z in [1,1.5,2,3]" :key="z" :value="z">{{ z*100 }}%</option>
          </select>
        </div>
        <div class="paper">
          <img :key="src" :src="src" :style="{width:zoom*100+'%'}" alt="待校对笔迹"
            @load="loaded=true" @error="loaded=false;error='预览不可用，请重新打开。'">
        </div>
        <p v-if="active.stale" role="alert">切分或处理参数已改变。已保留旧文字，请重新核对。</p>
        <p v-if="ink" dir="auto">采集原文　<bdi>{{ originalText }}</bdi></p>
        <fieldset :disabled="busy">
          <template v-if="!ink">
            <button :disabled="!loaded" @click="recognize">{{busy?'处理中…':'本地 OCR 识别'}}</button>
            <div v-if="candidate" class="suggestion">
              <small>候选 {{candidate.lines.length}} 行 · 最低行均分 {{Math.min(...candidate.lines.map(l=>l.confidence))}} / 100 · 请逐字核对</small>
              <p :lang="language" dir="auto">{{candidate.text}}</p>
              <button @click="useCandidate">填入转写框</button>
              <button @click="candidate=undefined">放弃候选</button>
            </div>
          </template>
          <label>转写文字
            <textarea v-model="text" :lang="language" :dir="language==='ar'?'rtl':'auto'"
              rows="3" maxlength="20000" placeholder="按原稿输入，保留标点、换行和空格"></textarea>
          </label>
          <label>备注 / 排除原因
            <input v-model="note" maxlength="500" dir="auto" placeholder="如旁注、污损、其他人的笔迹">
          </label>
          <div class="row">
            <button class="danger" @click="save('excluded')">排除样本</button>
            <button @click="save('draft')">保存草稿</button>
            <button class="primary" :disabled="!loaded||!text.trim()" @click="save('confirmed')">确认文字</button>
          </div>
          <p role="status">{{ dirty?'有未保存的修改':message }}</p>
          <small>确认或排除后自动跳到下一待处理项。每个选区独立校对。</small>
          <div v-if="active.revision">
            <button @click="toggleHistory">{{ showHistory?'收起历史':'修订历史' }}</button>
            <button class="danger" @click="clear">清除标注</button>
            <article v-for="r in showHistory?history:[]" :key="r.revision">
              <small>{{ states[r.status] }} · {{ r.created_at }} UTC</small>
              <p dir="auto">{{ r.text }}</p><small dir="auto">{{ r.note }}</small>
              <button @click="if(discard()){text=r.text;note=r.note}">载入此版文字</button>
            </article>
          </div>
        </fieldset>
      </section>
      <section>
        <div class="row"><h2>校对清单</h2>
          <label><input type="checkbox" v-model="onlyPending">只看待处理</label>
        </div>
        <div class="queue">
          <button v-for="{item,i} in visible" :key="item.target" :disabled="busy"
            :aria-pressed="i===index" @click="discard() && choose(i)">
            {{ i+1 }} · {{ kinds[item.kind] }}　{{ states[item.status] }}
            <small dir="auto">{{ item.text||'—' }}</small>
          </button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.suggestion{padding:12px;border:1px solid #b6d4cc;border-radius:10px;background:#f1faf7;margin:10px 0}
.suggestion p{white-space:pre-wrap;overflow-wrap:anywhere;max-height:14rem;overflow:auto;font-size:19px}
.review{max-width:1300px;margin:auto;padding:24px 4%}
.desk{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:24px}
section{min-width:0;background:white;border:1px solid #d8dfda;border-radius:14px;padding:16px}
.paper{margin-top:14px;overflow:auto;max-height:42vh;background:#fafaf7;border:1px solid #dde2dc}
img{display:block;min-height:90px;object-fit:contain}
fieldset{border:none;padding:0;margin:0;min-width:0}
textarea{font-size:20px}
.queue{overflow:auto;max-height:70vh}
.queue button{display:block;width:100%;text-align:left;margin:6px 0}
.queue small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
input[type=checkbox]{display:inline;width:auto;margin-right:5px}
article p{white-space:pre-wrap}
@media(max-width:800px){.desk{grid-template-columns:1fr}.review{padding:12px}}
</style>
