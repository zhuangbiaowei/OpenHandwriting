<script setup lang="ts">
import { ref, watch } from 'vue'
interface Summary {
  pages:number; samples:number; splits:Record<string,number>; profiles?:number; writers?:number; existing?:string[]
  skipped?:{page:string;reason:string}[]; token?:string; bytes?:number; writer_id?:string
}
const props=defineProps<{path?:string;title?:string}>()
const emit=defineEmits<{close:[writer?:string]}>()
const file=ref<File>(), summary=ref<Summary>()
const consent=ref(''), split=ref('pending'), pending=ref(false)
const busy=ref(false), error=ref(''), done=ref(false)
const labels:Record<string,string>={pending:'待分组',train:'训练',reference:'参考',test:'测试'}
watch([file,consent,split,pending],()=>{summary.value=undefined;error.value='';done.value=false})
async function run(confirm:boolean){
  if(busy.value)return
  busy.value=true
  error.value=''
  try{
    const exporting=!!props.path
    const r=await fetch(props.path || '/api/writers/datasets/import?commit='+confirm,{
      method:'POST',headers:{'Content-Type':exporting?'application/json':'application/octet-stream'},
      body:exporting?JSON.stringify({consent:consent.value,split:split.value,include_pending:pending.value,
        token:confirm?summary.value?.token:''}):file.value
    })
    if(!r.ok){
      const detail=(await r.json().catch(()=>({}))).detail
      throw new Error(typeof detail==='string'?detail:'请检查授权编号和文件格式。')
    }
    if(confirm && exporting){
      const url=URL.createObjectURL(await r.blob())
      const link=document.createElement('a')
      link.href=url
      link.download='OpenHandwriting.zip'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(url),10000)
    }else summary.value=await r.json()
    done.value=confirm
  }catch(e){
    error.value=(e as Error).message
    summary.value=undefined
  }finally{busy.value=false}
}
</script>

<template>
  <main class="dataset">
    <button :disabled="busy" @click="emit('close',done?summary?.writer_id:undefined)">← 返回档案</button>
    <h1>{{ path?'导出数据集':'导入数据集' }}</h1>
    <p>{{ title || '导入 OH-001 标准数据包，先校验再写入本机。' }}</p>
    <fieldset :disabled="busy || done">
      <template v-if="path">
        <label>新采集图片的授权记录编号
          <input v-model.trim="consent" maxlength="96" placeholder="本人手稿可填 self，代采请填授权编号">
        </label>
        <label>本地新采集页的用途
          <select v-model="split">
            <option v-for="(label,key) in labels" :key="key" :value="key">{{label}} · {{key}}</option>
          </select>
        </label>
        <label><input type="checkbox" v-model="pending">包含未确认但已有转写的页面，按 pending 导出</label>
        <small>已导入页保留原授权和分组。请先核对授权范围。ZIP 包含完整原图、EXIF 和笔迹，裁边不会移除原图内容。含排除项的页面整页跳过。</small>
      </template>
      <template v-else>
        <label>选择 ZIP 或纯轨迹 JSONL
          <input type="file" accept=".zip,.jsonl" @change="file=($event.target as HTMLInputElement).files?.[0]">
        </label>
        <small>ZIP 根目录需有 manifest.jsonl 和清单引用的图片。文件及展开后均不得超过 128 MiB。相同书写者 ID 会匹配现有书写者；重复页或冲突会取消整包导入。</small>
      </template>
      <button class="primary" :disabled="!path&&!file" @click="run(false)">预检数据集</button>
    </fieldset>
    <p role="alert" v-if="error">{{error}}</p>
    <p role="status" v-if="busy">正在处理，请稍候…</p>
    <section v-if="summary">
      <h2>{{ done?(path?'已生成下载':'导入完成'):'预检结果' }}</h2>
      <p v-if="!path">{{ summary.writers }} 位书写者 · {{ summary.profiles }} 份档案</p>
      <p v-if="summary.existing?.length">匹配现有书写者 ID：{{summary.existing.join('、')}}</p>
      <p>{{ summary.pages }} 页 · {{ summary.samples }} 条样本
        <span v-if="summary.bytes"> · {{ (summary.bytes/1024).toFixed(1) }} KiB</span></p>
      <p><span v-for="(n,k) in summary.splits" :key="k">{{labels[k]}} {{n}} 页　</span></p>
      <details v-if="summary.skipped?.length" open>
        <summary>跳过 {{summary.skipped.length}} 页</summary>
        <p v-for="(s,i) in summary.skipped" :key="i">{{s.page}} · {{s.reason}}</p>
      </details>
      <p v-if="!summary.pages">没有可导出的样本，请检查档案、转写与授权编号。</p>
      <button v-else-if="!done" class="primary" :disabled="busy" @click="run(true)">
        {{path?'下载 ZIP':'确认导入'}}
      </button>
      <button v-else class="primary" @click="emit('close',summary.writer_id)">查看档案</button>
    </section>
  </main>
</template>

<style scoped>
.dataset{max-width:790px;margin:auto;padding:24px 4%}
fieldset,section{border:1px solid #dce3de;border-radius:14px;padding:20px;margin:16px 0;background:white;min-width:0}
input[type=checkbox]{display:inline;width:auto;margin-right:8px}
.primary{margin-top:18px}
details{max-height:220px;overflow:auto}
</style>
