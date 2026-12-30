import { characters, type Sample } from './coverage.ts'
import { generate, type Lang } from './worksheet.ts'

// Only label known examples. An unlisted ideograph still contributes its grapheme.
const parts: Record<string,string> = {
  '左氵':'河海江湖清浅泊洗沿浇池流港深温洋浪潮泥法注波活游油',
  '左木':'树林桥楼梯板杯样模桂梧桐棵棋机村枝根校桃杨杠构格',
  '左扌':'推挂找把指拱拍摄描抽打抄拉提接换排抬招扫控持',
  '左亻':'你他们位借仔低作体什住伴停传信供像但休便使',
  '左讠':'说话读语记认试请讲让议词谢该诉课调计论识证',
  '左纟':'红给绕纸细绿线级经约练结织续统组编',
  '左口':'吃喝唱听响叫吗喊呼鸣吹嘴吧呢哪吸味',
  '上艹':'花草菜蓝茶荷苗苹落节英著药苦芽薄蒸',
  '上宀':'家室字安宁宽完定实宝守客宫',
  '上⺮':'笔笑管第等答箱篮简算筒笼篇签',
  '全包围囗':'国围园图圆回因团困四',
  '半包围门':'问间阅闭闪闻阔闹闲闷',
  '走之底':'过这还远进道边近送通选迷连退追递',
  '下心':'思意志念想总急您息感忽愿悉忘恩',
  '独体':'一二三十人大小山木水火土日月口手上下中天田白本禾鸟车',
  '笔形·横折钩':'月门问用同周习句向有力',
  '笔形·竖弯钩':'儿元先光见地池也己色电七北',
  '笔形·斜钩':'我成戈武战找代式试'
}
const japanese = (c:string) => /\p{sc=Han}/u.test(c)?'汉字':/\p{sc=Hiragana}/u.test(c)?'平假名':/\p{sc=Katakana}/u.test(c)?'片假名':''
const arabic = (c:string) => /^[ء-غف-يٱ]$/u.test(c)
const forward = (c:string) => arabic(c) && !'ءاآأإؤدذرزوٱ'.includes(c)

export function structures(lang:Lang, text:string){
  const out=new Set<string>()
  const chars=Array.from(text.normalize('NFC').replace(/[\u064b-\u065f\u0670]/gu,''))
  for(const [i,c] of chars.entries()){
    const prev=chars[i-1]??'', next=chars[i+1]??''
    if(lang==='zh'||lang==='zh-CN'){
      for(const [part,examples] of Object.entries(parts))if(examples.includes(c))out.add(part)
    }else if(lang==='en' && /[a-zA-Z]/.test(c)){
      out.add(/[A-Z]/.test(c)?'大写':/[bdfhklt]/.test(c)?'升部':/[gjpqy]/.test(c)?'降部':'中部')
      if(/[a-zA-Z]/.test(next))out.add('相邻 '+c+next)
    }else if(lang==='ja'){
      const a=japanese(c),b=japanese(next)
      if(a)out.add(a)
      if(a&&b&&a!==b)out.add(a+'→'+b)
      if(/[ぁぃぅぇぉゃゅょっァィゥェォャュョッ]/u.test(c))out.add('小假名 '+c)
      if(c.normalize('NFD').includes('\u3099'))out.add('浊音')
      if(c.normalize('NFD').includes('\u309a'))out.add('半浊音')
      if(c==='ー')out.add('长音')
    }else if(lang==='ko' && /[가-힣]/u.test(c)){
      const n=c.charCodeAt(0)-0xac00
      out.add('初声 '+String.fromCharCode(0x1100+Math.floor(n/588)))
      out.add('中声 '+String.fromCharCode(0x1161+Math.floor(n/28)%21))
      out.add(n%28?'终声 '+String.fromCharCode(0x11a7+n%28):'无终声')
    }else if(lang==='ar' && arabic(c)){
      const before=forward(prev)&&c!=='ء', after=forward(c)&&arabic(next)&&next!=='ء'
      out.add(c+' · '+(before?(after?'中连':'尾连'):(after?'首连':'独立')))
    }
  }
  if(lang==='ar')for(const mark of text.match(/[\u064b-\u065f\u0670]/gu)??[])out.add('附标 ◌'+mark)
  return out
}

const scripts={zh:/\p{sc=Han}/u,'zh-CN':/\p{sc=Han}/u,en:/\p{sc=Latin}/u,
  ja:/[\p{sc=Han}\p{sc=Hiragana}\p{sc=Katakana}ー]/u,ko:/\p{sc=Hangul}/u,ar:/\p{sc=Arabic}/u}

export function recommend(lang:Lang, counted:Set<Sample>, goal:string, limit:number, skip:Set<string>){
  const known=new Set<string>(), seen=new Set<string>()
  for(const sample of counted){
    if(sample.split==='test'||sample.stale||sample.status!=='confirmed')continue
    for(const c of characters(sample.text))known.add(c)
    for(const f of structures(lang,sample.text))seen.add(f)
  }
  const held=generate(lang,'test').pages.flat().map(s=>s.normalize('NFC').replace(/\s/g,''))
  const reserved=(s:string)=>held.some(t=>s.normalize('NFC').replace(/\s/g,'').includes(t))
  const target=new Set(characters(goal))
  const missing=new Set([...target].filter(c=>!known.has(c)))
  const gaps=new Set([...structures(lang,goal)].filter(f=>!seen.has(f)))
  const initial=gaps.size, absent=missing.size
  const pool=new Set(generate(lang,'standard').pages.flat())

  // Bound long pasted lines and never join fragments across an unsupported script.
  for(const line of goal.normalize('NFC').split(/[\r\n]+/)){
    if(reserved(line))continue
    let part='',n=0
    const add=()=>{if(part.trim())pool.add(part.trim());part='';n=0}
    for(const {segment:c} of segmenter.segment(line)){
      if(!scripts[lang].test(c)&&!/^[\p{N}\p{P}\p{Zs}]+$/u.test(c)){add();continue}
      if((n>=24&&(/\s/.test(c)||lang!=='en'&&lang!=='ar'))||n>=36)add()
      part+=c;n++
    }
    add()
  }
  const candidates=[...pool].filter(s=>!skip.has(s)&&!reserved(s)).map(text=>{
    const units=characters(text)
    return {text,units:new Set(units),features:structures(lang,text),cost:Math.sqrt(6+units.length)}
  })
  const lines:{text:string;added:string[];features:string[]}[]=[]
  while(lines.length<limit){
    let best, score=0
    for(const q of candidates){
      const added=[...q.units].filter(c=>missing.has(c))
      const features=[...q.features].filter(f=>gaps.has(f))
      const value=(added.length+features.length*1.5)/q.cost
      if(value>score){best={text:q.text,added,features};score=value}
    }
    if(!best)break
    lines.push(best)
    best.added.forEach(c=>missing.delete(c))
    best.features.forEach(f=>gaps.delete(f))
  }
  return {lines,absent,initial,remaining:missing.size,unmet:gaps.size}
}
const segmenter=new Intl.Segmenter(undefined,{granularity:'grapheme'})
