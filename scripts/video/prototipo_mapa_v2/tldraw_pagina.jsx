import { createRoot } from 'react-dom/client'
import { Box, Tldraw, createShapeId, loadSnapshot, parseTldrawJsonFile } from 'tldraw'
import 'tldraw/tldraw.css'

window.pronto = new Promise((ok) => { window.__ok = ok })
window.abrir = (json) => {
  const r = parseTldrawJsonFile({ json, schema: window.editor.store.schema })
  if (!r.ok) throw new Error(JSON.stringify(r.error))
  loadSnapshot(window.editor.store, r.value.getStoreSnapshot())
  window.editor.user.updateUserPreferences({ colorScheme: 'dark' })
  return window.editor.getCurrentPageShapes().length
}
window.medir = (itens) => itens.map((item, i) => {
  const id = createShapeId(`medida-${i}`)
  window.editor.createShape({ id, type: 'text', x: 0, y: 3000 + i * 100, props: { size: 'm', font: 'draw', scale: item.px / 24, autoSize: true, richText: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: item.texto }] }] } } })
  const b = window.editor.getShapePageBounds(id)
  window.editor.deleteShape(id)
  return [item.chave, b.w]
})
window.limites = (ids) => ids.map((id) => { const b = window.editor.getShapePageBounds(id); return [b.x, b.y, b.w, b.h] })
window.exportar = (ids, caixa, fundo) => window.editor.toImageDataUrl(ids, { format: 'png', background: fundo, darkMode: true, padding: 0, scale: 1, pixelRatio: 1, bounds: new Box(...caixa) })
createRoot(document.getElementById('raiz')).render(
  <div style={{ position: 'fixed', inset: 0 }}>
    <Tldraw colorScheme="dark" onMount={(e) => { window.editor = e; window.__ok(true) }} />
  </div>
)
