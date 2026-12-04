import type { MaterialSource } from './types'

export default function MaterialCitations({ ids, sources }: { ids: string[]; sources: Record<string, MaterialSource> }) {
  return ids.map(id => {
    const source = sources[id]
    if (!source) return null
    return <details key={id}>
      <summary>{id} · {source.kind === 'saved' ? '收藏资料' : '补搜摘要（待核实）'} · {source.title}</summary>
      <blockquote className="plan-material-text">{source.text}</blockquote>
      {/^https?:\/\//i.test(source.url) && <a href={source.url} target="_blank" rel="noopener noreferrer">查看来源</a>}
    </details>
  })
}
