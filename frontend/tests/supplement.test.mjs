import test from 'node:test'
import assert from 'node:assert/strict'
import { recommend, structures } from '../src/supplement.ts'
import { analyze, template } from '../src/coverage.ts'
import { generate, renderSheet } from '../src/worksheet.ts'

const sample=(text,split='reference')=>({text,status:'confirmed',split,source:'scan',sid:'a',target:'page'})
const plan=(lang,goal,rows=[],skip=[])=>recommend(lang,analyze(rows).counted,goal,5,new Set(skip))

test('five language structure rules',()=>{
  assert.ok(structures('zh-CN','河').has('左氵'))
  assert.ok(structures('zh','我').has('笔形·斜钩'))
  assert.ok(!structures('en','a b').has('相邻 ab'))
  assert.ok(structures('ja','学校へ').has('汉字→平假名'))
  assert.ok(structures('ja','キャップ').has('半浊音'))
  assert.equal(structures('ko','한').size,3)
  assert.ok(structures('ko','가').has('无终声'))
  const arabic=structures('ar','بَتب')
  for(const key of ['ب · 首连','ت · 中连','ب · 尾连','附标 ◌َ'])assert.ok(arabic.has(key))
  assert.ok(structures('ar','اد').has('د · 独立'))
})
test('structural gaps survive full character coverage',()=>{
  const p=plan('en','ab',[sample('a b')])
  assert.equal(p.absent,0)
  assert.deepEqual(p.lines[0].features,['相邻 ab'])
  assert.equal(plan('en','ab',[sample('ab')]).lines.length,0)
})
test('held out, stale and draft records cannot fill gaps',()=>{
  for(const s of [sample('河','test'),{...sample('河'),stale:true},{...sample('河'),status:'draft'}]){
    assert.equal(plan('zh','河',[s]).absent,1)
  }
  assert.equal(plan('zh','Qwerty').lines.length,0)
})
for(const lang of ['zh-CN','en','ja','ko','ar']){
  test(lang+' marginal gains, skip and holdout isolation',()=>{
    const goal=template(lang,'standard')
    const p=plan(lang,goal)
    assert.equal(p.lines.length,5)
    for(const field of ['added','features']){
      const values=p.lines.flatMap(l=>l[field])
      assert.equal(values.length,new Set(values).size)
    }
    const skip=p.lines[0].text
    assert.ok(!plan(lang,goal,[],[skip]).lines.some(l=>l.text===skip))
    const held=generate(lang,'test').pages.flat()
    assert.ok(!plan(lang,held.join('\n')).lines.some(l=>held.includes(l.text)))
    assert.equal(plan(lang,goal,[sample(goal)]).lines.length,0)
  })
}
test('printable custom text is escaped and cannot enter test sheets',()=>{
  const opts={language:'ar',style:'pen',profileId:'abc',label:'test',tier:'standard',supplement:['<img src=x>']}
  const html=renderSheet(opts)
  assert.ok(html.includes('&lt;img src=x&gt;') && html.includes('dir="rtl"'))
  assert.throws(()=>renderSheet({...opts,tier:'test'}))
})
