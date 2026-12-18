import { createRoot } from 'react-dom/client'
import { Box, Tldraw, createShapeId, loadSnapshot, parseTldrawJsonFile } from 'tldraw'
import 'tldraw/tldraw.css'
import { getAssetUrlsByImport } from '@tldraw/assets/imports'

const doc = (texto) => ({ type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: texto }] }] })
const pecas = () => window.editor.getCurrentPageShapes().filter((s) => s.meta.passo)

window.pronto = new Promise((ok) => { window.__ok = ok })
window.abrir = (json) => {
  const e = window.editor
  const r = parseTldrawJsonFile({ json, schema: e.store.schema })
  if (!r.ok) throw new Error(JSON.stringify(r.error))
  loadSnapshot(e.store, r.value.getStoreSnapshot())
  e.user.updateUserPreferences({ colorScheme: 'dark' })
  e.selectNone()
  e.setCamera({ x: 0, y: 0, z: 1 }, { immediate: true })
  return pecas().length
}
window.medir = (textos, px) => textos.map((texto, i) => {
  const e = window.editor
  const id = createShapeId(`medida-${i}`)
  e.createShape({ id, type: 'text', x: 0, y: 9000 + i * 100, props: { size: 'm', font: 'draw', scale: px / 24, autoSize: true, richText: doc(texto) } })
  const b = e.getShapePageBounds(id)
  e.deleteShape(id)
  return [texto, b.w]
})
window.limites = (ids) => ids.map((id) => { const b = window.editor.getShapePageBounds(id); return [b.x, b.y, b.x + b.w, b.y + b.h] })
window.mostrar = (passo) => {
  const e = window.editor
  e.run(() => e.updateShapes(pecas().map((s) => ({ id: s.id, type: s.type, opacity: s.meta.passo <= passo ? 1 : 0 }))), { history: 'ignore' })
  return passo
}
window.exportar = async (passo, caixa) => {
  const e = window.editor
  window.mostrar(passo)
  const r = await e.toImageDataUrl([...e.getCurrentPageShapeIds()], { format: 'png', background: false, darkMode: true, padding: 0, scale: 1, pixelRatio: 1, bounds: new Box(0, 0, caixa[0], caixa[1]) })
  return [r.url, r.width, r.height]
}
createRoot(document.getElementById('raiz')).render(
  <div style={{ position: 'fixed', inset: 0 }}>
    <Tldraw assetUrls={getAssetUrlsByImport()} hideUi colorScheme="dark" onMount={(e) => { window.editor = e; window.__ok(true) }} />
  </div>
)
