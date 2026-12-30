import test from 'node:test'
import assert from 'node:assert/strict'
import { analyze, characters, coverage, template } from '../src/coverage.ts'

const row = (text,extra={})=>({text,sid:'a',target:'page',parent:null,source:'scan',status:'confirmed',...extra})
test('NFC, combining marks, case and punctuation',()=>{
  assert.deepEqual(characters('e\u0301 É\nか\u3099 شَ 한 A a。'),['é','É','が','شَ','한','A','a','。'])
})
test('target is distinct and empty target has no percentage',()=>{
  const stats=analyze([row('天天向上')])
  assert.deepEqual(coverage(stats,'天 天 下'),{covered:1,size:2,missing:['下'],percent:'50.0'})
  assert.equal(coverage(stats,'  ').percent,null)
  assert.equal(coverage(analyze([]),'abc').percent,'0.0')
})
test('one transcription per hierarchy branch, independent of item order',()=>{
  const line=row('天天',{target:'line',parent:'page'})
  const char=row('天',{target:'char',parent:'line'})
  const sheet=row('天天向上')
  const stats=analyze([char,line,sheet,row('天',{sid:'b',source:'canvas'})])
  assert.equal(stats.pages,2)
  assert.equal(stats.counted.size,2)
  assert.equal(stats.total,5)
  assert.deepEqual(stats.frequencies.get('天'),{occurrences:3,samples:2})
  assert.equal(analyze([char,line,{...sheet,status:'draft'}]).total,2)
})
test('excluded child blocks ancestors, valid sibling still contributes',()=>{
  const rows=[row('AB'),row('A',{target:'a',parent:'page',status:'excluded'}),
    row('B',{target:'b',parent:'page'}),row('C',{sid:'3',stale:true}),
    row('D',{sid:'4',status:'pending'})]
  assert.deepEqual([...analyze(rows).frequencies.keys()],['B'])
})
for (const lang of ['zh-CN','zh','ja','en','ko','ar']){
  test(lang+' worksheet coverage',()=>{
    const full=template(lang,'standard')
    const basic=template(lang,'basic')
    assert.ok(full.length>basic.length)
    const stats=analyze([row(full)])
    assert.equal(coverage(stats,basic).missing.length,0)
    assert.equal(coverage(stats,full).percent,'100.0')
  })
}
