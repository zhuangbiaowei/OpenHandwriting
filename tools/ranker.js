// L2-regularized conditional logit. Each row carries one winner, or -1 for none.
function fit(rows) {
  const valid = rows.filter(r => Number.isInteger(r.vote) && r.vote >= 0)
  if (!valid.length) throw Error('No preference labels')
  const w = valid[0].options[0].x.map(() => 0)
  for (let iter=0; iter<160; iter++) {
    const g = w.map(v => -2*v)
    for (const {options,vote} of valid) {
      const logits = options.map(o => dot(w,o.x))
      const exp = logits.map(v => Math.exp(v-Math.max(...logits)))
      const sum = exp.reduce((a,b)=>a+b,0)
      options.forEach((o,i) => o.x.forEach((x,j) => {
        g[j] += x*((i===vote?1:0)-exp[i]/sum)
      }))
    }
    w.forEach((_,i)=>w[i]+=g[i]*.28/(valid.length+2))
  }
  return w
}
function dot(w,x) { return x.reduce((s,v,j)=>s+w[j]*v,0) }
function best(w,row) {
  const scores = row.options.map(o=>dot(w,o.x))
  return scores.indexOf(Math.max(...scores))
}
function evaluate(data, votes) {
  const rows = data.rows.map((r,i)=>({...r,vote:votes[i]}))
  const old = fit(data.prior)
  const frozen = fit(data.prior.concat(rows.slice(0,20)))
  const check = rows.slice(20).filter(r=>r.vote>=0 && Number.isInteger(r.vote))
  const hits = w=>check.filter(r=>best(w,r)===r.vote).length
  return {initial:old, frozen, n:check.length, oldHits:hits(old), hits:hits(frozen),
          final:fit(data.prior.concat(rows))}
}
if(typeof module!=='undefined') module.exports={fit,best,evaluate}
