const assert=require('node:assert/strict')
const {fit,best,evaluate}=require('../tools/ranker.js')
const options=[{x:[1,0,0]},{x:[0,1,0]},{x:[0,0,1]}]
const prior=[{options,vote:0}]
const data={prior,rows:Array.from({length:30},()=>({options}))}
const first=evaluate(data,Array(30).fill(2))
assert.equal(first.hits,10)
assert.equal(first.oldHits,0)
const second=evaluate(data,Array(20).fill(2).concat(Array(10).fill(0)))
assert.deepEqual(first.frozen,second.frozen)
assert.notDeepEqual(first.final,second.final)
assert.equal(second.hits,0)
assert.equal(second.oldHits,10)
assert.equal(evaluate(data,Array(30).fill(-1)).n,0)
assert.equal(best(fit(prior),{options:[...options].reverse()}),2)
