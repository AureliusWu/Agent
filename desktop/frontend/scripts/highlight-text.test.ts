import assert from 'node:assert/strict'
import { highlightSegments } from '../src/shared/highlightText.ts'

assert.deepEqual(highlightSegments('alpha beta alpha', ['alpha']), [
  { text: 'alpha', matched: true },
  { text: ' beta ', matched: false },
  { text: 'alpha', matched: true },
])
assert.deepEqual(highlightSegments('没有匹配', []), [{ text: '没有匹配', matched: false }])

// The RegExp itself determines which spans are hits. Contextual casing (e.g.
// final sigma) can differ when the same substring is lowercased in isolation.
assert.deepEqual(highlightSegments('Σ ς σ', ['σ']), [
  { text: 'Σ', matched: true },
  { text: ' ', matched: false },
  { text: 'ς', matched: true },
  { text: ' ', matched: false },
  { text: 'σ', matched: true },
])
assert.deepEqual(highlightSegments('回留回留.[a]+🙂', [' 回 ', '回留', '回留', '.[a]+', '']), [
  { text: '回留', matched: true },
  { text: '回留', matched: true },
  { text: '.[a]+', matched: true },
  { text: '🙂', matched: false },
])
assert.deepEqual(highlightSegments('No matches', ['other']), [{ text: 'No matches', matched: false }])
assert.deepEqual(highlightSegments('', ['x']), [])

console.log('Search highlight tests passed')
