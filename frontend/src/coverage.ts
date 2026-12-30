import { generate, type Lang } from './worksheet.ts'

export interface Sample {
  sid: string
  split?: "pending"|"reference"|"train"|"test"
  name: string
  position: number
  source: 'canvas' | 'scan' | 'photo'
  target: string
  parent: string | null
  kind: 'page' | 'line' | 'word' | 'character'
  status: 'pending' | 'draft' | 'confirmed' | 'excluded'
  text: string
  stale: boolean
  created_at: string
}

const segmenter = new Intl.Segmenter(undefined, { granularity: 'grapheme' })
export function characters(text: string) {
  const result: string[] = []
  for (const {segment} of segmenter.segment(text.normalize('NFC'))) {
    if (/[^\s\p{Cf}\p{Cc}]/u.test(segment)) result.push(segment)
  }
  return result
}

export function template(language: Lang, tier: 'basic'|'standard') {
  return generate(language,tier).pages.flat().join('\n')
}

export function analyze(rows: Sample[]) {
  const pages = new Map<string, Map<string,Sample>>()
  for (const row of rows) {
    const key = row.source + '/' + row.sid
    if (!pages.has(key)) pages.set(key,new Map())
    pages.get(key)!.set(row.target,row)
  }
  const counted = new Set<Sample>()
  const frequencies = new Map<string,{occurrences:number; samples:number}>()
  let total = 0
  for (const group of pages.values()) {
    function ancestors(row:Sample) {
      const result: Sample[] = []
      let parent = row.parent
      while (parent) {
        const item = group.get(parent)
        if (!item) break
        result.push(item)
        parent = item.parent
      }
      return result
    }
    // Avoid crediting excluded content through a broader transcription.
    const blocked = new Set<Sample>()
    for (const row of group.values()) {
      if (row.status === 'excluded') ancestors(row).forEach(parent=>blocked.add(parent))
    }
    const eligible = (s:Sample) => s.split !== 'test' && s.status === 'confirmed' && !s.stale && !blocked.has(s)
    for (const row of group.values()) {
      if (!eligible(row) || ancestors(row).some(eligible)) continue
      counted.add(row)
      const seen = new Set<string>()
      for (const char of characters(row.text)) {
        const entry = frequencies.get(char) ?? {occurrences:0, samples:0}
        entry.occurrences++
        total++
        if (!seen.has(char)) entry.samples++
        seen.add(char)
        frequencies.set(char,entry)
      }
    }
  }
  return { pages:pages.size, counted, frequencies, total }
}

export function coverage(stats:ReturnType<typeof analyze>, goal:string) {
  const target = new Set(characters(goal))
  const missing = [...target].filter(c=>!stats.frequencies.has(c))
  const covered = target.size - missing.length
  return { missing, covered, size:target.size,
    percent:target.size ? (covered*100/target.size).toFixed(1) : null }
}
