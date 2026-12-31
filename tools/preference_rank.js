// Local file-only CLI. Do not execute code embedded in the ballot.
const fs = require("node:fs")
const {fit,best,evaluate} = require("./ranker.js")
const [file, votesFile] = process.argv.slice(2)
if(!file)throw Error("node tools/preference_rank.js ballot.html [votes.json]")
const data = JSON.parse(fs.readFileSync(file,"utf8").split("const data=")[1].split(", $=id=>")[0])
let initial=fit(data.prior), model={initial,final:initial}
if(votesFile) {
  const v=JSON.parse(fs.readFileSync(votesFile,"utf8"))
  if(v.id!==data.id || !Array.isArray(v.votes) || v.votes.length!==30 ||
     !v.votes.every(i=>[-1,0,1,2].includes(i))) throw Error("Require a complete matching ballot")
  model=evaluate(data,v.votes)
}
const picks=data.rows.map(row=>({char:row.char,method:row.options[best(model.final,row)].method}))
console.log(JSON.stringify({id:data.id,features:data.features,model,picks},null,2))
