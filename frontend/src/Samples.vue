<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { analyze, characters, coverage, template, type Sample } from './coverage'
import { recommend } from './supplement'
import { renderSheet, type Lang } from './worksheet'
import Review from './Review.vue'

const props=defineProps<{base:string; title:string; language:Lang}>()
const emit=defineEmits<{close:[]}>()
const sources={scan:'扫描件',photo:'照片',canvas:'在线书写'}
const kinds={page:'整页',line:'整行',word:'单词',character:'单字'}
const statuses={pending:'未标注',draft:'待校对',confirmed:'已确认',excluded:'已排除'}
const samples=shallowRef<Sample[]>([])
const loading=ref(false), error=ref('')
const tier=ref<'basic'|'standard'|'custom'>('standard'), custom=ref('')
const goal=computed(()=>tier.value==='custom'?custom.value:template(props.language,tier.value))
const stats=computed(()=>analyze(samples.value))
const summary=computed(()=>coverage(stats.value,goal.value))
const limit=ref(5), skipped=ref(new Set<string>())
watch(goal,()=>skipped.value.clear())
const plan=computed(()=>recommend(props.language,stats.value.counted,goal.value,limit.value,skipped.value))
function exportPlan(){
  const html=renderSheet({language:props.language,tier:'standard',label:'OpenHandwriting',
    profileId:props.base.split('/').at(-1)!,style:'补充采样',supplement:plan.value.lines.map(l=>l.text)})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}))
  a.download='OH-014-'+props.language+'.html'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
const repeated=ref(false), charPage=ref(0), page=ref(0)
const frequencies=computed(()=>[...stats.value.frequencies]
  .filter(([,v])=>!repeated.value||v.samples>1)
  .sort((a,b)=>b[1].occurrences-a[1].occurrences))
const source=ref(''), kind=ref(''), status=ref(''), query=ref(''), focus=ref('')
const filtered=computed(()=>samples.value.filter(s=>{
  if(source.value && s.source!==source.value || kind.value && s.kind!==kind.value) return false
  if(status.value==='counted' ? !stats.value.counted.has(s) : status.value && s.status!==status.value) return false
  if(focus.value && !characters(s.text).includes(focus.value)) return false
  const q=query.value.normalize('NFC')
  return !q || s.text.normalize('NFC').includes(q) || s.name.normalize('NFC').includes(q)
}))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/15)))
watch([source,kind,status,query,focus],()=>page.value=0)
watch(repeated,()=>charPage.value=0)
function reset(){
  query.value=source.value=kind.value=status.value=focus.value=''
}
function selectChar(c:string){
  reset()
  status.value='counted'
  focus.value=c
  document.querySelector('#inventory')?.scrollIntoView({block:'start'})
}
const selected=shallowRef<Sample>()
const ink=ref('')
function path(s:Sample){return props.base+'/'+(s.source==='canvas'?'ink':'originals')+'/'+s.sid}
async function get(url:string) {
  const response=await fetch(url,{cache:'no-store'})
  if(!response.ok)throw new Error('无法读取档案，请检查本地服务并刷新。')
  return response.json()
}
async function refresh(){
  selected.value=undefined
  error.value=''
  loading.value=true
  try {
    samples.value=await get(props.base+'/samples')
    charPage.value=0
    page.value=Math.min(page.value,pages.value-1)
  } catch(e){ error.value=(e as Error).message }
  finally{ loading.value=false }
}
interface Point {x:number;y:number;pressure?:number}
function draw({trajectory:lines,region_px:[,,w,h]}:{trajectory:Point[][];region_px:number[]}){
  const canvas=document.createElement('canvas')
  canvas.width=1200
  canvas.height=600
  const ctx=canvas.getContext('2d')!
  const scale=Math.min(1200/w,600/h)
  ctx.translate((1200-w*scale)/2,(600-h*scale)/2)
  ctx.scale(scale,scale)
  ctx.strokeStyle='#163a35'
  ctx.lineCap='round'
  for(const line of lines){
    line.forEach((pt,i)=>{
      const from=line[i-1]??pt
      ctx.lineWidth=pt.pressure===undefined?4:1.5+pt.pressure*6
      ctx.beginPath()
      ctx.moveTo(from.x,from.y)
      ctx.lineTo(pt.x,pt.y)
      ctx.stroke()
    })
  }
  return canvas.toDataURL()
}
async function open(s:Sample){
  loading.value=true
  error.value=''
  try{
    ink.value=s.source==='canvas'?draw((await get(path(s))).sample):''
    selected.value=s
  }catch(e){error.value=(e as Error).message}
  finally{loading.value=false}
}
function download(){
  const url=URL.createObjectURL(new Blob([summary.value.missing.join(' ')+'\n'],{type:'text/plain;charset=utf-8'}))
  const a=document.createElement('a')
  a.href=url
  a.download='missing-'+props.language+'-'+tier.value+'.txt'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),10000)
}
onMounted(refresh)
</script>

<template>
  <Review v-if="selected" :base="path(selected)" :title="title+' / '+selected.name" :language="language"
    :ink="ink" :initial-target="selected.target" @close="refresh"/>
  <main v-else class="samples">
    <div class="row">
      <button @click="emit('close')">← 返回笔迹档案</button>
      <button :disabled="loading" @click="refresh">↻ 刷新统计</button>
    </div>
    <h1>样本与覆盖率</h1>
    <p>{{ title }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="loading" role="status">正在读取…</p>
    <template v-else-if="!error">
      <div class="metrics">
        <div v-for="[label,value] in [['采集页数',stats.pages],['样本总数',samples.length],['计入统计',stats.counted.size],['字符总次数',stats.total],['不同字符',stats.frequencies.size]]" :key="label">
          <small>{{ label }}</small><b>{{ value }}</b>
        </div>
      </div>
      <details>
        <summary>哪些样本计入统计？</summary>
        <p>整页与切片分别列出。统计只计有效的已确认项，同一条层级链优先取上级，排除项的祖先不计。未建立父子关系的重叠框可能重复。按字素计数，区分大小写，含数字和标点，忽略空白。已标记 test 的导入页不计。下方筛选不改变档案统计。</p>
      </details>
      <div class="columns">
        <section>
          <div class="row">
            <h2>目标字符覆盖率</h2>
            <select aria-label="覆盖目标" v-model="tier">
              <option value="basic">基础采样模板</option><option value="standard">标准采样模板</option>
              <option value="custom">自定义文本</option>
            </select>
          </div>
          <textarea v-if="tier==='custom'" v-model="custom" maxlength="20000" aria-label="自定义目标" placeholder="输入目标文章或字符表，仅本次使用" :dir="language==='ar'?'rtl':'auto'" rows="3"></textarea>
          <div class="row measure">
            <b>{{ summary.percent===null?'—':summary.percent+'%' }}</b>
            <span>已覆盖 {{ summary.covered }} / {{ summary.size }} 个目标字符</span>
          </div>
          <progress :max="summary.size||1" :value="summary.covered" aria-label="字符覆盖率"></progress>
          <small>目标按字符去重，仅衡量所选文本。模板包含补充数字与符号。</small>
          <div class="row">
            <h3>待补写 · {{ summary.missing.length }}</h3>
            <button v-if="summary.missing.length" @click="download">下载清单 TXT</button>
          </div>
          <p class="missing" :dir="language==='ar'?'rtl':'auto'">{{ summary.missing.join(' ') || (summary.size?'目标字符已全部出现。':'请输入目标文本。') }}</p>
        </section>
        <section>
          <div class="row"><h2>字符频次</h2><label><input type="checkbox" v-model="repeated">仅看多份样本</label></div>
          <small>每格依次显示出现次数和样本份数。点选字符查看对应样本。</small>
          <div class="chars">
            <button v-for="[c,n] in frequencies.slice(charPage*18,charPage*18+18)" :key="c" @click="selectChar(c)" :aria-pressed="focus===c">
              <bdi>{{ c }}</bdi><small>{{ n.occurrences }}次 / {{ n.samples }}份</small>
            </button>
          </div>
          <p v-if="!frequencies.length">{{ repeated?'还没有跨样本重复的字符。':'请先确认转写文字。' }}</p>
          <div class="row" v-if="frequencies.length>18">
            <button :disabled="!charPage" @click="charPage--">上一组</button>
            {{ charPage+1 }} / {{ Math.ceil(frequencies.length/18) }}
            <button :disabled="(charPage+1)*18>=frequencies.length" @click="charPage++">下一组</button>
          </div>
        </section>
      </div>
      <section class="extra">
        <div class="row">
          <h2>智能补写</h2>
          <div>
            <select v-model.number="limit" aria-label="补写题数">
              <option v-for="n in [3,5,8]" :key="n" :value="n">最多 {{ n }} 题</option>
            </select>
            <button v-if="skipped.size" @click="skipped.clear()">恢复跳过项</button>
            <button class="primary" :disabled="!plan.lines.length" @click="exportPlan">下载 A4 补写页</button>
          </div>
        </div>
        <p v-if="!summary.size">请先输入目标文本。</p>
        <p v-else-if="!plan.absent&&!plan.initial">当前目标的字符和可识别结构都已覆盖。</p>
        <template v-else>
          <p role="status">预计补齐 {{plan.absent-plan.remaining}} / {{plan.absent}} 个缺字 ·
            {{plan.initial-plan.unmet}} / {{plan.initial}} 个结构缺口</p>
          <small>依据已确认转写推算，无法判断实际笔顺或连笔。下载页可能含自定义原文。补写后上传并确认转写，刷新即可重算。</small>
          <p v-if="!plan.lines.length">暂无更多适用题目。请检查档案语言、评测句或恢复跳过项。</p>
          <div v-for="(line,i) in plan.lines" :key="line.text" class="prompt">
            <div>
              <strong :lang="language" :dir="language==='ar'?'rtl':'auto'">{{line.text}}</strong>
              <small v-if="line.added.length">新增字符 · <bdi>{{line.added.join(' ')}}</bdi></small>
              <small v-if="line.features.length">新增结构 · <bdi>{{line.features.join('、')}}</bdi></small>
            </div>
            <button :aria-label="'跳过第'+(i+1)+'题'" @click="skipped.add(line.text)">跳过</button>
          </div>
        </template>
      </section>
      <section id="inventory">
        <div class="row">
          <h2>样本浏览 · {{ filtered.length }}</h2>
          <button v-if="focus" @click="focus=''">字符「{{ focus }}」 ×</button>
          <button @click="reset">重置筛选</button>
        </div>
        <div class="filters">
          <input v-model="query" type="search" placeholder="搜索转写文字或文件名" aria-label="样本搜索">
          <select v-model="source" aria-label="采集来源"><option value="">全部来源</option>
            <option v-for="(label,key) in sources" :key="key" :value="key">{{label}}</option></select>
          <select v-model="kind" aria-label="样本层级"><option value="">全部层级</option>
            <option v-for="(label,key) in kinds" :key="key" :value="key">{{label}}</option></select>
          <select v-model="status" aria-label="校对状态"><option value="">全部状态</option><option value="counted">计入统计</option>
            <option v-for="(label,key) in statuses" :key="key" :value="key">{{label}}</option></select>
        </div>
        <button v-for="s in filtered.slice(page*15,page*15+15)" :key="s.sid+s.target" class="entry" @click="open(s)">
          <span>{{ sources[s.source] }} · {{ kinds[s.kind] }} {{ s.position||'' }}<small>{{ s.split==="test"?"独立评测 · ":"" }}{{ s.name }} · {{ s.created_at }} UTC</small></span>
          <b dir="auto">{{ s.text||'尚无转写' }}</b>
          <span>{{ statuses[s.status] }}<small>{{ s.stale?'切分已变更':stats.counted.has(s)?'计入统计':'未计入' }}</small></span>
          <span>查看与校对 ›</span>
        </button>
        <p v-if="!filtered.length">{{ samples.length?'没有匹配样本，请调整筛选。':'暂无样本。请从档案上传手稿或保存在线书写。' }}</p>
        <div class="row" v-if="pages>1">
          <button :disabled="page===0" @click="page--">上一页</button>
          {{ page+1 }} / {{ pages }}
          <button :disabled="page+1>=pages" @click="page++">下一页</button>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.samples{max-width:1320px;margin:auto;padding:20px 4%}
.metrics,.columns,.chars,.filters,.entry{display:grid;gap:12px}
.metrics{grid-template-columns:repeat(5,1fr);background:#204f43;border-radius:14px;padding:20px;color:white}
.metrics small{color:#d3e7d9}
.metrics b,.measure b{font: bold 30px/1.45 Georgia,serif}
details{margin:12px 0;color:#54675f}
summary{cursor:pointer}
.columns{grid-template-columns:repeat(2,minmax(0,1fr))}
section{padding:20px;background:white;border:1px solid #dee4dd;border-radius:14px;min-width:0}
progress{width:100%;accent-color:#17634d}
.measure{margin-top:14px}
.missing{max-height:160px;overflow:auto;margin:0;line-height:1.9;font-size:17px}
label{margin:6px 0}
input{margin:0;min-width:0}
input[type=checkbox]{width:auto;display:inline}
.chars{grid-template-columns:repeat(auto-fit,minmax(72px,1fr));gap:6px;margin:14px 0}
.chars button{background:#eff4ee;padding:6px 2px;overflow-wrap:anywhere}
.chars button:hover,.chars button[aria-pressed=true]{background:#cee8db}
bdi{font-size:20px}
#inventory,.extra{margin-top:16px}
.extra select{width:auto}
.prompt{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:center;padding:14px 0;border-top:1px solid #dee4dd;margin-top:12px}
.prompt strong,.prompt small{display:block;overflow-wrap:anywhere;line-height:1.7}
.prompt strong{font-size:19px}
.prompt bdi{font-size:inherit}
.filters{grid-template-columns:2fr repeat(3,1fr);margin:12px 0}
.entry{width:100%;grid-template-columns:1fr 1.6fr 90px 100px;text-align:start;align-items:center;border-top:1px solid #e4eae5;border-radius:0}
.entry span,.entry b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media(max-width:810px){.columns{grid-template-columns:1fr}.metrics{grid-template-columns:repeat(3,1fr)}.filters,.entry{grid-template-columns:repeat(2,minmax(0,1fr))}.filters input{grid-column:span 2}section{padding:12px}}
</style>
