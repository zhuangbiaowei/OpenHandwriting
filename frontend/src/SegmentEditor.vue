<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

type Box = [number,number,number,number]
const kinds = { line:'整行', word:'单词', character:'单字' }
type Kind = keyof typeof kinds
interface Region {id:string; kind:Kind; box:Box; parent:string|null}
interface Settings {angle:number;mode:'color'|'gray'|'binary';threshold:number;contrast:boolean;denoise:boolean}
interface Recipe {revision:number;settings:Settings;crop:Box|null;regions:Region[]}
interface Result {recipe:Recipe;size:[number,number];region_px:Record<string,Box>}
const props=defineProps<{base:string;name:string}>()
const emit=defineEmits<{close:[]}>()
const defaults=():Settings=>({angle:0,mode:'color',threshold:155,contrast:false,denoise:false})
const data=ref<Recipe>({revision:0,settings:defaults(),crop:null,regions:[]})
const options=ref(defaults()), saved=ref(''), url=ref(''), note=ref(''), error=ref('')
const size=ref<[number,number]>([1,1]), zoom=ref(1), busy=ref(false), ready=ref(false)
const selected=ref(''), tool=ref<Kind|'crop'>('line'), replace=ref(false)
const svg=ref<SVGSVGElement>(), draft=ref<Box>()
const undo=ref<string[]>([]), redo=ref<string[]>([])
const current=computed(()=>data.value.regions.find(r=>r.id===selected.value))
const crop=computed<Box>(()=>data.value.crop || [0,0,...size.value])
const changed=computed(()=>JSON.stringify(options.value)!==JSON.stringify(data.value.settings))
const dirty=computed(()=>ready.value && (saved.value!==JSON.stringify(data.value)||changed.value))
const locked=computed(()=>busy.value || !ready.value)
const view=computed(()=>{const [x,y,r,b]=crop.value;return [x,y,r-x,b-y].join(' ')})
const boxAttrs=([x,y,r,b]:Box)=>({x,y,width:r-x,height:b-y})
const contains=(a:Box,b:Box)=>a[0]<=b[0]&&a[1]<=b[1]&&a[2]>=b[2]&&a[3]>=b[3]
const rank=(k:Kind)=>Object.keys(kinds).indexOf(k)
const length=computed(()=>Math.max(crop.value[2]-crop.value[0],crop.value[3]-crop.value[1])/45)
function parentOptions(region:Region) {
  return data.value.regions.filter(r=>rank(r.kind)<rank(region.kind)&&contains(r.box,region.box))
}
async function request(path='',method='GET',body?:unknown) {
  const response=await fetch(props.base+path,{method,cache:'no-store',
    headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined})
  if(!response.ok){
    const detail=(await response.json().catch(()=>({}))).detail
    throw new Error(typeof detail==='string'?detail:'处理失败，请检查角度、阈值和框选范围。')
  }
  return response
}
async function run(fn:()=>Promise<void>){
  if(busy.value)return
  busy.value=true
  note.value=error.value=''
  try{await fn()}catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
async function preview(settings:Settings){
  const res=await request('/preview','POST',settings)
  const next=URL.createObjectURL(await res.blob())
  URL.revokeObjectURL(url.value)
  url.value=next
  size.value=[Number(res.headers.get('X-Width')),Number(res.headers.get('X-Height'))]
}
function accept(result:Result){
  data.value=result.recipe
  saved.value=JSON.stringify(result.recipe)
  options.value={...result.recipe.settings}
  undo.value=[];redo.value=[];replace.value=false
}
async function load(){
  const result:Result=await (await request()).json()
  await preview(result.recipe.settings)
  accept(result)
  ready.value=true
}
function suggest(layout:boolean){
  run(async()=>{
    const result:{lines:{box:Box}[]} = await (await request(
      '/suggest?revision='+data.value.revision+'&layout='+layout,'POST',data.value)).json()
    const existing=data.value.regions.filter(r=>r.kind==='line')
    const fresh=result.lines.filter(({box:b})=>!existing.some(({box:a})=>
      Math.max(a[0],b[0])<Math.min(a[2],b[2]) && Math.max(a[1],b[1])<Math.min(a[3],b[3])))
    if(!fresh.length){note.value='没有找到新的行，请调整参数或手动框选。';return}
    if(data.value.regions.length+fresh.length>2000)throw Error('选区过多，请先裁边。')
    remember()
    for(const {box} of fresh)data.value.regions.push({id:crypto.randomUUID(),kind:'line',box,parent:null})
    selected.value=data.value.regions.at(-1)!.id
    replace.value=false
    note.value='新增 '+fresh.length+' 个候选行，跳过 '+(result.lines.length-fresh.length)+' 个重叠行。可撤销，核对后保存。'
  })
}
function remember(){
  undo.value.push(JSON.stringify(data.value))
  if(undo.value.length>40)undo.value.shift()
  redo.value=[]
  note.value=error.value=''
}
function history(back:boolean){
  const from=back?undo:redo, to=back?redo:undo
  const snapshot=from.value.at(-1)
  if(!snapshot)return
  run(async()=>{
    const next:Recipe=JSON.parse(snapshot)
    if(JSON.stringify(next.settings)!==JSON.stringify(data.value.settings))await preview(next.settings)
    to.value.push(JSON.stringify(data.value));from.value.pop()
    data.value=next;options.value={...next.settings};replace.value=false;selected.value=''
  })
}
function apply(){
  const rotated=options.value.angle!==data.value.settings.angle
  if(rotated&&(data.value.crop||data.value.regions.length)&&
    !confirm('改变角度需要重设裁边和选区。继续后可在保存前撤销，是否继续？'))return
  run(async()=>{
    const next={...options.value}
    await preview(next)
    remember()
    if(rotated){data.value.crop=null;data.value.regions=[];selected.value='';replace.value=false}
    data.value.settings=next
  })
}
let start:[number,number]=[0,0], pointer:number|null=null
function xy(e:PointerEvent):[number,number]{
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.value!.getScreenCTM()!.inverse())
  const [x,y,r,b]=crop.value
  return [Math.max(x,Math.min(r,Math.round(p.x))),Math.max(y,Math.min(b,Math.round(p.y)))]
}
function begin(e:PointerEvent){
  if(locked.value||pointer!==null||e.button!==0||!e.isPrimary)return
  svg.value!.setPointerCapture(e.pointerId)
  pointer=e.pointerId;start=xy(e);error.value=note.value=''
}
function move(e:PointerEvent){
  if(e.pointerId!==pointer)return
  const [x,y]=xy(e),[a,b]=start
  draft.value=[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)]
}
function cancel(e:PointerEvent){
  if(e.pointerId===pointer){draft.value=undefined;pointer=null}
}
function end(e:PointerEvent){
  if(pointer!==e.pointerId)return
  move(e)
  const box=draft.value!
  cancel(e)
  if(box[0]===box[2]||box[1]===box[3]){
    const hit=[...data.value.regions].reverse().find(r=>contains(r.box,box))
    if(hit){selected.value=hit.id;replace.value=false}
    return
  }
  const regions=data.value.regions
  const target=current.value
  if(replace.value&&target){
    const parent=regions.find(r=>r.id===target.parent)
    if((parent&&!contains(parent.box,box))||regions.some(r=>r.parent===target.id&&!contains(box,r.box))){
      error.value='重画范围须位于父框内，并覆盖所有子框。';return
    }
    remember();target.box=box;replace.value=false
  }else if(tool.value==='crop'){
    if(regions.some(r=>!contains(box,r.box))){error.value='裁边不能截断选区，请先调整选区。';return}
    remember();data.value.crop=box;tool.value='line'
  }else{
    if(regions.length>=2000){error.value='每页最多 2000 个选区。';return}
    const r:Region={id:crypto.randomUUID(),kind:tool.value,box,parent:null}
    r.parent=parentOptions(r).sort((a,b)=>rank(b.kind)-rank(a.kind))[0]?.id??null
    remember();regions.push(r);selected.value=r.id
  }
}
function reparent(event:Event){
  if(current.value){remember();current.value.parent=(event.target as HTMLSelectElement).value||null}
}
function remove(){
  if(data.value.regions.some(r=>r.parent===selected.value)){error.value='请先移除或重新指定子框的父级。';return}
  remember();data.value.regions=data.value.regions.filter(r=>r.id!==selected.value)
  selected.value='';replace.value=false
}
function save(){
  run(async()=>{
    accept(await (await request('','PUT',data.value)).json())
    note.value='已保存，可下载处理页或选区。'
  })
}
function clear(){
  if(!confirm('删除本页已保存的切分记录和未保存的修改？原件将保留。'))return
  run(async()=>{
    await request('?revision='+data.value.revision,'DELETE')
    ready.value=false;selected.value='';await load()
  })
}
function leave(e:BeforeUnloadEvent){if(dirty.value){e.preventDefault();e.returnValue=true}}
function close(){if(!dirty.value||confirm('放弃未保存的修改？'))emit('close')}
onMounted(()=>{window.addEventListener('beforeunload',leave);run(load)})
onBeforeUnmount(()=>{window.removeEventListener('beforeunload',leave);URL.revokeObjectURL(url.value)})
</script>

<template>
  <main class="editor">
    <div class="row">
      <button :disabled="busy" @click="close">← 返回原件</button>
      <strong>图像处理与切分　<bdi>{{ name }}</bdi></strong>
      <button class="primary" :disabled="locked||changed||!dirty" @click="save">保存切分</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p role="status">{{ busy?'正在处理…':changed?'参数已改变，请应用预览后再保存。':note||(dirty?'有未保存的修改':'') }}</p>
    <fieldset :disabled="locked" class="toolbar">
      <label>顺时针 ° <input type="number" min="-360" max="360" step="0.1" v-model.number="options.angle"></label>
      <button @click="options.angle=(options.angle+90)%360">↻ 90°</button>
      <select v-model="options.mode" aria-label="颜色模式">
        <option value="color">彩色</option><option value="gray">灰度</option><option value="binary">二值化</option>
      </select>
      <label v-if="options.mode==='binary'">阈值 <input type="number" min="1" max="254" v-model.number="options.threshold"></label>
      <label><input type="checkbox" v-model="options.contrast">增强对比</label>
      <label><input type="checkbox" v-model="options.denoise">中值去噪</label>
      <button :disabled="changed" @click="suggest(false)">OCR 分行</button>
      <button :disabled="changed" @click="suggest(true)">空白分行</button>
      <button @click="options=defaults()">默认参数</button>
      <button class="primary" :disabled="!changed" @click="apply">应用预览</button>
    </fieldset>
    <div v-if="ready" class="workspace">
      <section>
        <fieldset :disabled="locked">
          <button v-for="(label,k) in {crop:'裁边',...kinds}" :key="k" :aria-pressed="tool===k&&!replace"
            @click="tool=k;replace=false">{{ label }}</button>
          <button :disabled="!data.crop" @click="remember();data.crop=null">取消裁边</button>
          <button :disabled="!undo.length||changed" @click="history(true)">撤销</button>
          <button :disabled="!redo.length||changed" @click="history(false)">重做</button>
          <select aria-label="缩放" v-model="zoom"><option v-for="z in [1,1.5,2,3,4]" :key="z" :value="z">{{ z*100 }}%</option></select>
        </fieldset>
        <small>{{ replace?'拖动重画当前选区':'拖动框选，点按已有框选中' }} · {{ crop[2]-crop[0] }} × {{ crop[3]-crop[1] }} px</small>
        <div class="paper">
          <svg ref="svg" :viewBox="view" :style="{width:zoom*100+'%'}" aria-label="手稿切分画布"
            @pointerdown.prevent="begin" @pointermove="move" @pointerup="end" @pointercancel="cancel" @lostpointercapture="cancel">
            <image :href="url" :width="size[0]" :height="size[1]" preserveAspectRatio="none"/>
            <g v-for="(r,i) in data.regions" :key="r.id" :class="{active:selected===r.id}">
              <rect v-bind="boxAttrs(r.box)"/>
              <text :x="r.box[0]" :y="r.box[1]+length" :font-size="length">{{ i+1 }}</text>
            </g>
            <rect v-if="draft" v-bind="boxAttrs(draft)" class="draft"/>
          </svg>
        </div>
      </section>
      <section class="panel">
        <h2>选区 · {{ data.regions.length }}</h2>
        <div class="list">
          <button v-for="(r,i) in data.regions" :key="r.id" :aria-pressed="selected===r.id"
            @click="selected=r.id;replace=false">{{ i+1 }}　{{ kinds[r.kind] }} · {{ r.box[2]-r.box[0] }} × {{ r.box[3]-r.box[1] }}</button>
        </div>
        <fieldset v-if="current" :disabled="locked">
          <label>上级区域<select :value="current.parent||''" @change="reparent"><option value="">原页</option>
            <option v-for="p in parentOptions(current)" :key="p.id" :value="p.id">{{ data.regions.indexOf(p)+1 }} · {{ kinds[p.kind] }}</option>
          </select></label>
          <button :aria-pressed="replace" @click="replace=!replace">{{ replace?'取消重画':'重画选区' }}</button>
          <button class="danger" @click="remove">删除选区</button>
        </fieldset>
        <template v-if="data.revision&&!dirty">
          <a :href="base+'/png'" download="page.png">下载处理页 PNG</a>
          <a v-if="current" :href="base+'/png?region='+current.id" :download="current.id+'.png'">下载选区 PNG</a>
        </template>
        <button v-if="data.revision" :disabled="locked" class="danger" @click="clear">删除切分记录</button>
      </section>
    </div>
  </main>
</template>

<style scoped>
.editor{max-width:1500px;margin:auto;padding:16px 3%}
fieldset{border:none;padding:0;margin:8px 0;min-width:0;display:flex;align-items:center;gap:4px;flex-wrap:wrap}
label,input{margin:0;display:inline;width:auto}
input[type=number]{width:90px}
.toolbar,.panel{background:white;border:1px solid #dee4dc;padding:14px;border-radius:12px;gap:10px}
.workspace{display:grid;grid-template-columns:minmax(0,1fr) 265px;gap:18px}
.paper{overflow:auto;max-height:72vh;margin-top:10px;background:#e8ebe6}
svg{display:block;touch-action:none;user-select:none;cursor:crosshair}
rect{stroke:#087766;fill:#21765912;stroke-width:2;vector-effect:non-scaling-stroke}
text{fill:#075648;paint-order:stroke;stroke:white;stroke-width:2px}
.active rect,.draft{stroke:#c04c16;fill:#f769241c}
.draft{stroke-dasharray:5 3}
.list{max-height:34vh;overflow:auto}
.panel label,.panel select{width:100%}
a{display:block;color:#155743;margin:12px}
[aria-pressed=true]{box-shadow:inset 0 0 0 1px #437565}
@media(max-width:840px){.workspace{grid-template-columns:1fr}}
</style>
