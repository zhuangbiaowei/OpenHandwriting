import { prompts } from './prompts.ts'

export const tiers = { basic: '基础采样', standard: '标准采样', test: '独立评测' }
export type Tier = keyof typeof tiers
export type Lang = keyof typeof prompts | 'zh-CN'
export interface SheetOptions {
  language: Lang
  style: string
  label: string
  profileId: string
  supplement?: string[]
  tier: Tier
}
const budgets = {
  zh: [100, 300], ja: [200, 500], ko: [100, 300], en: [50, 150], ar: [50, 150]
}
const symbols = {
  zh: '0123456789　，。！？「」　09:35',
  ja: '0123456789　、。！？「」　09:35',
  ko: '0123456789　,.!? ( )　09:35',
  en: '0123456789   , . ! ? ( ) & %   09:35',
  ar: '٠١٢٣٤٥٦٧٨٩   ، ؛ ؟ !   09:35'
}

export function generate(language: Lang, tier: Tier) {
  const key = language === 'zh-CN' ? 'zh' : language
  const words = key === 'ar' || key === 'en'
  const unit = words ? '词' : key === 'ko' ? '音节块' : '字'
  const test = tier === 'test'
  const target = test ? Infinity : budgets[key][tier === 'basic' ? 0 : 1]
  const lines: string[] = []
  let count = 0
  for (const line of prompts[key][test ? 'test' : 'practice'].split('\n')) {
    count += words ? line.trim().split(/\s+/u).length : (line.match(/\p{L}/gu) ?? []).length
    lines.push(line)
    if (count >= target) break
  }
  if (!test) lines.push(symbols[key])
  const pages: string[][] = []
  for (let i = 0; i < lines.length; i += 8) pages.push(lines.slice(i, i + 8))
  return { pages, count, unit, split: test ? 'test' : 'reference' }
}

function escapeText(value: string) {
  return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

export function renderSheet(options: SheetOptions) {
  const { language, profileId, label, style, tier } = options
  const extra = options.supplement
  if(extra && (tier==='test'||!extra.length||extra.length>8))throw Error('仅允许 1 至 8 条补写题')
  const { pages, count, unit, split } = extra
    ? {pages:[extra],count:extra.length,unit:'条',split:'reference'}
    : generate(language,tier)
  const rtl = language === 'ar'
  const title = escapeText(label) + ' · ' + (extra?'智能补写':tiers[tier])
  const instruction = tier === 'test' ? '仅供评测，请与学习样本分开保存。' : '请按日常习惯抄写，每句下方留有书写区。'
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title} · OpenHandwriting</title>
<style>
@page{size:A4 portrait;margin:0}
*{box-sizing:border-box}
body{margin:0;background:#e3e8e4;color:#193b35;font:10pt/1.4 system-ui,sans-serif}
section{background:white;width:210mm;height:295mm;padding:13mm 15mm;margin:0 auto 4mm;break-after:page}
section:last-child{break-after:auto}
header,footer{display:flex;justify-content:space-between;align-items:center;gap:8px}
h1{font-size:16pt;margin:0}
p{margin:2mm 0;overflow-wrap:anywhere}
article{height:27mm;border-bottom:1px solid #9aa8a4;position:relative;padding-top:2mm}
article:after{content:'';position:absolute;bottom:6mm;left:0;right:0;border-bottom:1px dashed #ced6d1}
b{display:block;font-size:13pt;font-weight:400}
b:lang(ar){font:16pt/1.6 "Noto Naskh Arabic",serif}
footer{margin-top:5mm;font-size:9pt}
@media print{body{background:white}section{margin:0}}
@media screen and (max-width:800px){section{width:100%;padding:5%;height:auto}article{height:auto;min-height:27mm;padding-bottom:17mm}header,footer{flex-wrap:wrap}}
</style></head><body>${pages.map((page, index) => `
<section>
<header><h1>${title}</h1><span>OpenHandwriting　${index+1} / ${pages.length}</span></header>
<p>风格　<bdi>${escapeText(style)}</bdi></p>
<p>${instruction}　全文 ${count} ${unit}</p>
${page.map(line => `<article><b lang="${language}" dir="${rtl ? 'rtl' : 'ltr'}">${escapeText(line)}</b></article>`).join('')}
<footer><span>${extra?'OH-014':'OH-004'} v1 · ${language} · ${extra?'supplement':tier} · ${split} · #${escapeText(profileId.slice(0,8))}</span>
<span>日期　____ / ____ / ____</span></footer>
</section>`).join('')}</body></html>`
}
