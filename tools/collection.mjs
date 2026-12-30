// Run with Node >=22.12 and --experimental-strip-types from the source checkout.
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { generate, renderSheet } from '../frontend/src/worksheet.ts'

const dir = process.argv[2]
if (!dir) throw Error('Specify a new output directory')
mkdirSync(dir, {mode: 0o700})
const roster = ['slot,language,writer_id,consent_ref,approved']
const plan = {}
for (const [language, target] of Object.entries({zh:5,en:5,ja:3,ko:3,ar:3})) {
  const reference = generate(language, 'standard')
  const test = generate(language, 'test')
  plan[language] = {target, reference, test}
  for (let i=1; i<=target; i++) {
    const slot = language + String(i).padStart(2,'0')
    roster.push([slot, language, '', '', 'no'].join(','))
    for (const tier of ['standard','test']) {
      const html = renderSheet({language,tier,label:slot,style:'自然书写',profileId:slot})
      writeFileSync(join(dir, slot+'-'+tier+'.html'), html)
    }
  }
}
writeFileSync(join(dir,'roster.csv'), roster.join('\n')+'\n')
writeFileSync(join(dir,'plan.json'), JSON.stringify(plan,null,2))
