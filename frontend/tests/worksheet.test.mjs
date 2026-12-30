import test from 'node:test'
import assert from 'node:assert/strict'
import { generate, renderSheet } from '../src/worksheet.ts'

for (const [language, targets] of Object.entries({
  'zh-CN': [100,300], zh: [100,300], en: [50,150], ja: [200,500], ko: [100,300], ar: [50,150]
})) {
  test(language + ' practice budgets and holdout separation', () => {
    const basic = generate(language, 'basic')
    const standard = generate(language, 'standard')
    const holdout = generate(language, 'test')
    assert.ok(basic.count >= targets[0] && standard.count >= targets[1])
    assert.equal(basic.split, 'reference')
    assert.equal(standard.split, 'reference')
    assert.equal(holdout.split, 'test')
    const reference = standard.pages.flat()
    assert.ok(basic.pages.flat().every(line => reference.includes(line)))
    assert.ok(holdout.count > 0 && holdout.pages.flat().every(line => !reference.includes(line)))
    for (const sheet of [basic, standard, holdout]) {
      assert.ok(sheet.pages.every(page => page.length > 0 && page.length <= 8))
    }
  })
  test(language + ' printable document and text escaping', () => {
    const html = renderSheet({language, tier:'standard', style:'</bdi><script>alert(1)</script>',
      label:'Demo', profileId:'12345678notprinted'})
    assert.ok(!html.includes('<script>') && !html.includes('notprinted'))
    assert.ok(html.includes('dir="' + (language === 'ar' ? 'rtl' : 'ltr') + '"'))
    assert.equal(html.split('<section>').length - 1, generate(language,'standard').pages.length)
  })
}
