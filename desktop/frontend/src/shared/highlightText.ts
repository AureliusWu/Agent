export interface HighlightSegment { text: string; matched: boolean }

export function highlightSegments(text: string, terms: string[]): HighlightSegment[] {
  const normalized = [...new Set(terms.map(term => term.trim()).filter(Boolean))]
  if (!normalized.length) return [{ text, matched: false }]
  const escaped = normalized.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).sort((a, b) => b.length - a.length)
  const pattern = new RegExp(`(${escaped.join('|')})`, 'gi')
  // The single capture puts each hit at an odd index, including adjacent hits.
  // Keep those indices before dropping empty gaps; no second case-fold or term scan.
  const segments: HighlightSegment[] = []
  for (const [index, part] of text.split(pattern).entries()) {
    if (part) segments.push({ text: part, matched: index % 2 === 1 })
  }
  return segments
}
