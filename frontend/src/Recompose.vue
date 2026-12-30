<script setup lang="ts">
import {ref,watch} from 'vue'
const props=defineProps<{base:string;title:string;language:string}>()
defineEmits<{close:[]}>()
interface Result {
  matched:number;total:number;available:number;missing:string[];png?:string
  trace?:{unit:string;sid:string;target:string}[]
}
const text=ref(''), local=ref(false), seed=ref(0), busy=ref(false), error=ref('')
const result=ref<Result>()
watch([text,local,seed],()=>{result.value=undefined;error.value=''})
async function run(){
  result.value=undefined
  error.value=''
  busy.value=true
  try{
    const res=await fetch(props.base+'/recompose',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text:text.value,include_local:local.value,seed:seed.value})})
    const data=await res.json()
    if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'请输入有效正文和 0–9999 的整数种子。')
    result.value=data
  }catch(e){error.value=(e as Error).message}
  finally{busy.value=false}
}
</script>
<template>
  <main>
    <button @click="$emit('close')">← 返回笔迹档案</button>
    <h1>笔迹重排实验</h1>
    <p>{{title}}</p>
    <p>只使用当前档案已确认的参考样本。{{['en','ar'].includes(language)?'按整词匹配，标点单独采集。':'按单字匹配，标点也需要样本。'}} 每页最多 80 个单元。</p>
    <form @submit.prevent="run">
      <fieldset :disabled="busy">
        <label>试写正文<textarea v-model="text" :lang="language" :dir="language==='ar'?'rtl':'auto'" maxlength="300" rows="4" required /></label>
        <label><input type="checkbox" v-model="local"> 同时使用本档案已确认、未分组的笔迹。我确认有权使用，且其中不含评测页。</label>
        <div class="row">
          <label>同字选样种子 <input type="number" min="0" max="9999" v-model.number="seed" required></label>
          <button class="primary" :disabled="!text.trim()">{{busy?'正在排版…':'检查并试写'}}</button>
        </div>
      </fieldset>
    </form>
    <p v-if="error" role="alert">{{error}}</p>
    <section v-if="result">
      <p role="status">可用 {{result.available}} 种单元 · 正文匹配 {{result.matched}} / {{result.total}}</p>
      <template v-if="result.missing.length">
        <h2>还需补写</h2>
        <div class="gaps"><bdi v-for="s in result.missing" :key="s">{{s}}</bdi></div>
        <p>在「处理与切分」框选单字或单词，再到「文字校对」确认各选区。也可在「在线书写」每页单独写一个单元并确认。整段转写无法直接拆出对应字形。</p>
      </template>
      <template v-if="result.png">
        <a :href="'data:image/png;base64,'+result.png" download="OpenHandwriting-synthetic.png">下载合成稿 PNG</a>
        <img :src="'data:image/png;base64,'+result.png" alt="合成笔迹预览">
        <details><summary>查看每个单元的样本来源</summary>
          <p v-for="(r,i) in result.trace" :key="i">{{i+1}}　<bdi>{{r.unit}}</bdi>　{{r.sid}} / {{r.target}}</p>
        </details>
      </template>
    </section>
  </main>
</template>
<style scoped>
fieldset{display:grid;gap:16px;padding:20px;border:1px solid #cadbd3;border-radius:14px;background:white}
input{display:inline;width:auto}textarea{font-size:20px}
img{display:block;width:100%;max-width:760px;margin:20px auto;border:1px solid #d2ded8}
.gaps{display:flex;gap:8px;flex-wrap:wrap}
bdi{background:#e1efe8;padding:6px 10px;border-radius:6px;overflow-wrap:anywhere}
details{overflow-wrap:anywhere}
</style>
