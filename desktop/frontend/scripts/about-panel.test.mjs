import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import ts from 'typescript'

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (!context.parentURL?.endsWith('AboutPanel.tsx')) return nextResolve(specifier, context)
    if (specifier === 'react') {
      return { shortCircuit: true, url: 'data:text/javascript,export const useState=()=>[globalThis.copyState,(value)=>globalThis.copyState=value];export const useEffect=()=>{}' }
    }
    if (specifier === 'react/jsx-runtime') {
      return { shortCircuit: true, url: 'data:text/javascript,export const jsx=(type,props)=>({type,props});export const jsxs=jsx;' }
    }
    if (specifier.startsWith('.')) {
      return { shortCircuit: true, url: 'data:text/javascript,export const PanelHeader="header";export const IdentityPanel="identity";export const BackupPanel="backup";' }
    }
    return nextResolve(specifier, context)
  },
  load(url, context, nextLoad) {
    if (!url.endsWith('AboutPanel.tsx')) return nextLoad(url, context)
    const { outputText } = ts.transpileModule(readFileSync(new URL(url), 'utf8'), {
      compilerOptions: { target: ts.ScriptTarget.ES2023, module: ts.ModuleKind.ESNext, jsx: ts.JsxEmit.ReactJSX },
    })
    return { shortCircuit: true, format: 'module', source: outputText }
  },
})

const { AboutPanel } = await import('../src/components/settings/AboutPanel.tsx')

function nodes(tree) {
  if (Array.isArray(tree)) return tree.flatMap(nodes)
  if (!tree || typeof tree !== 'object') return []
  return [tree, ...nodes(tree.props?.children)]
}

test('diagnostics copy reports a blocked clipboard and supports a retry', async () => {
  const props = {
    buildInfo: { consistency: {}, react: { release_status: {}, component_build_ids: {}, product_version: 'test' } },
    workspace: 'synthetic workspace',
  }
  const render = () => nodes(AboutPanel(props))
  const button = () => render().find(node => node.type === 'button')
  globalThis.copyState = 'idle'
  const firstAttempt = Promise.withResolvers()
  navigator.clipboard = { writeText: () => firstAttempt.promise }
  const pending = button().props.onClick()
  assert.equal(button().props.disabled, true)
  firstAttempt.reject(new Error('Clipboard unavailable'))
  await pending
  assert.equal(button().props.disabled, false)
  assert.equal(render().find(node => node.props?.role === 'status').props.children, '复制失败，请重试。')

  navigator.clipboard.writeText = async text => assert.match(text, /synthetic workspace/)
  await button().props.onClick()
  assert.match(button().props.children.join(''), /已复制构建信息/)
  assert.equal(render().some(node => node.props?.role === 'status'), false)
})
