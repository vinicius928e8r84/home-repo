const $ = id => globalThis.document.getElementById(id)
let posts = [], pagina = '', mostrada = 0
const guardado = c => { try { return localStorage.getItem(c) || '' } catch { return '' } }
const guardar = (c, v) => { try { v ? localStorage.setItem(c, v) : localStorage.removeItem(c) } catch {} }
const dizer = f => { $('estado').textContent = f }
function el(t, classe, filhos) {
  const e = globalThis.document.createElement(t)
  if (classe) e.className = classe
  for (const f of [].concat(filhos ?? [])) e.append(f)
  return e
}
function botao(rotulo, acao, classe) { const b = el('button', classe, rotulo); b.type = 'button'; b.onclick = acao; return b }
function campo(chave, dica) {
  const c = el('textarea'); c.placeholder = dica; c.value = guardado(chave); c.oninput = () => guardar(chave, c.value); return c
}
function faixaDe(classe, frase, botoes) {
  const faixa = el('div', 'falha ' + classe, [el('span', '', frase), ...botoes])
  faixa.setAttribute('role', 'alert')
  return faixa
}
function falhou(perto, frase, rotulo, denovo) {
  globalThis.document.querySelectorAll('main .falha').forEach(e => e.remove())
  const faixa = faixaDe('', frase, denovo ? [botao(rotulo, () => { faixa.remove(); denovo() })] : [])
  perto.after(faixa)
  faixa.scrollIntoView({block: 'nearest'})
}
const confirmar = frase => { $('ok').textContent = frase; clearTimeout(confirmar.t); confirmar.t = setTimeout(() => { $('ok').textContent = '' }, 8000) }
const anotar = motivo => fetch('erro', {method: 'POST', headers: {'X-Na-Mao': '1'}, body: JSON.stringify({motivo})}).catch(() => {})
let reserva = []
const fila = () => { try { return JSON.parse(localStorage.getItem('fila')) || reserva } catch { return reserva } }
function mudarFila(f) {
  reserva = f(fila())
  try { localStorage.setItem('fila', JSON.stringify(reserva)) } catch {}
  avisos()
}
async function mandar(acao, corpo) {
  const desistir = new AbortController(), prazo = setTimeout(() => desistir.abort(), 20000)
  try {
    const r = await fetch(acao, {method: 'POST', headers: {'X-Na-Mao': '1'}, body: JSON.stringify(corpo), signal: desistir.signal})
    const d = await r.json()
    if (r.ok) return {d}
    return r.status < 500 ? {recusa: d.erro || 'o servidor recusou'} : {falha: 'erro ' + r.status}
  } catch (e) {
    return {falha: e.name + ': ' + e.message}
  } finally { clearTimeout(prazo) }
}
const comUid = corpo => ({...corpo, uid: corpo.uid || Date.now().toString(36) + Math.random().toString(36).slice(2, 8)})
async function conflito(pedido, perto) {
  await carregar().catch(() => {})
  falhou(globalThis.document.querySelector('[data-salvar]') || perto, 'Chegou uma versão nova enquanto você editava. Seu rascunho está guardado', 'Enviar mesmo assim', async () => {
    const d = await pedir('salvar', {...pedido, mesmo_assim: true}, globalThis.document.querySelector('[data-salvar]') || $('tela').lastElementChild)
    if (d && d !== 'fila') trocado(pedido.id, d.n)
  })
  return null
}
async function pedir(acao, corpo, perto, denovo = () => perto.click()) {
  globalThis.document.querySelectorAll('.falha:not(.espera)').forEach(e => e.remove())
  confirmar(''); dizer('Enviando…')
  const pedido = comUid(corpo)
  const r = await mandar(acao, pedido)
  dizer('')
  if (r.d) return r.d
  if (acao === 'salvar' && r.recusa?.includes('versão nova')) return conflito(pedido, perto)
  if (r.recusa) { falhou(perto, 'NÃO chegou: ' + r.recusa, 'Tentar de novo', denovo); return null }
  anotar(acao + ' ' + r.falha)
  if (acao === 'aprovar') { falhou(perto, 'NÃO chegou: confira o Tailscale', 'Tentar de novo', denovo); return null }
  mudarFila(f => [...f, {acao, corpo: pedido}])
  return 'fila'
}
let esvaziando = false
async function esvaziar() {
  if (esvaziando) return
  esvaziando = true
  for (const item of fila().filter(i => !i.parado)) {
    const r = await mandar(item.acao, item.corpo)
    if (r.falha) break
    if (r.recusa) mudarFila(f => f.map(i => i.corpo.uid === item.corpo.uid ? {...i, parado: r.recusa} : i))
    else {
      mudarFila(f => f.filter(i => i.corpo.uid !== item.corpo.uid))
      if (item.acao === 'salvar') { guardar(item.corpo.id + ':texto', ''); guardar(item.corpo.id + ':texto2', '') }
      confirmar(item.acao === 'comentar' ? 'Chegou: comentário guardado' : 'Chegou: versão ' + r.d.n)
      await carregar().catch(() => {})
    }
  }
  esvaziando = false
}
function avisos() {
  const t = [], f = fila(), presos = f.filter(i => i.parado)
  if (f.length > presos.length) t.push(faixaDe('espera', (f.length - presos.length) + ' envio(s) NÃO chegaram ainda. Guardados no aparelho, reenvio sozinho', [botao('Tentar agora', esvaziar)]))
  for (const i of presos) t.push(faixaDe('espera', 'NÃO chegou: ' + i.parado + ' · ' + (i.corpo.comentario || i.corpo.texto || 'imagem').slice(0, 60), [
    botao('Enviar mesmo assim', () => { mudarFila(f => f.map(x => x.corpo.uid === i.corpo.uid ? {acao: x.acao, corpo: {...x.corpo, mesmo_assim: true}} : x)); esvaziar() })]))
  if (avisos.pagina) t.push(faixaDe('espera', 'Tem versão nova da página. Seu rascunho fica', [botao('Recarregar', () => globalThis.location.reload())]))
  if (avisos.post) t.push(faixaDe('espera', 'Chegou versão nova deste post. Seu rascunho fica', [botao('Ver', () => { avisos.post = false; desenhar(); avisos() })]))
  $('avisos').replaceChildren(...t)
}
async function buscar() {
  const d = await (await fetch('dados.json', {cache: 'no-store'})).json()
  pagina = pagina || d.pagina
  avisos.pagina = d.pagina !== pagina
  return d.posts
}
async function carregar() {
  posts = await buscar()
  avisos.post = false
  desenhar(); avisos()
}
const aberto = () => posts.find(x => x.id === globalThis.location.hash.slice(1).split('/')[0])
async function espiar() {
  if (globalThis.document.hidden) return
  await esvaziar()
  const novos = await buscar().catch(() => null)
  if (!novos) return
  posts = novos
  const p = aberto()
  avisos.post = Boolean(p) && p.versoes.at(-1).n !== mostrada
  if (p && $('recebi')) $('recebi').textContent = recebi(p)
  avisos()
}
function recebi(p) {
  const c = p.comentarios
  const ultimo = new Date(Math.max(...c.map(x => Date.parse(x.quando))))
  return c.length ? 'Recebi ' + c.length + ' comentário(s) seu(s), o último às ' + ultimo.toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'}) : 'Nenhum comentário seu chegou neste post ainda'
}
function trocado(id, n) {
  guardar(id + ':texto', ''); guardar(id + ':texto2', '')
  carregar().catch(() => {}).then(() => { globalThis.location.hash = id; confirmar('Trocado: versão ' + n) })
}
function cartaoX(texto, imagem) {
  const txt = el('div', 'txt')
  for (const bloco of texto.split('\n\n')) {
    const p = el('p')
    bloco.split('\n').forEach((linha, i) => {
      if (i) p.append('\n')
      p.append(el('span', '', linha))
    })
    txt.append(p)
  }
  const corpo = el('div', 'corpo', [el('b', '', 'Vinicius '), el('small', '', '@fromvinicius'), txt])
  if (imagem) {
    const m = el('img'); m.src = 'img/' + imagem; m.alt = 'imagem do post'
    corpo.append(el('div', 'img', m))
  }
  return el('div', 'x', [el('div', 'foto', 'V'), corpo])
}
function cartoes(p, v) {
  const t = [cartaoX(v.texto, v.imagem)]
  if (v.resposta) t.push(el('div', 'rotulo fio', '↳ 2 de 2: sua resposta ao post de cima'), cartaoX(v.resposta.texto, v.resposta.imagem))
  for (const e of t) e.dataset.barraVersao = p.id + '@' + v.n
  return t
}
function linhasLongas(raiz) {
  return [...raiz.querySelectorAll('.txt p')].filter(p => p.offsetHeight > 45).length
}
function marcado(p, item) {
  item.dataset.barraVersao = p.id + '@' + p.versoes.at(-1).n
  return item
}
function lista() {
  const t = [el('h1', '', 'Revisar posts')]
  for (const p of posts) t.push(marcado(p, el('div', 'p', botao([el('span', '', p.titulo), el('span', 'selo ' + p.estado.split(' ')[0], p.estado)], () => { globalThis.location.hash = p.id }, 'item'))))
  return t
}
function topo(p, titulo) {
  return [el('div', 'p', botao('← Voltar', () => { globalThis.location.hash = titulo ? p.id : '' })), el('h1', 'p', titulo || p.titulo)]
}
function pinos(p, v, figura) {
  if (!figura) return
  p.comentarios.forEach((c, i) => {
    if (c.alvo !== 'imagem' || c.versao !== v.n) return
    const pino = el('span', 'pino', String(i + 1)); pino.style.left = c.x + '%'; pino.style.top = c.y + '%'; figura.append(pino)
  })
}
function faixaDeVersoes(p, atual, resto) {
  const v = p.versoes.at(-1), antes = p.versoes.at(-2)
  const faixa = el('div', 'faixa', el('div', 'carta', [el('div', 'rotulo', 'Versão ' + v.n + ' (atual)'), atual, ...resto]))
  if (!antes) return faixa
  faixa.append(el('div', 'carta', [el('div', 'rotulo', 'Versão ' + antes.n + ' (anterior)'), ...cartoes(p, antes)]))
  faixa.lastChild.dataset.barraVersao = p.id + '@' + antes.n
  return faixa
}
function verPost(p) {
  const v = p.versoes.at(-1), antes = p.versoes.at(-2)
  const [atual, ...resto] = cartoes(p, v)
  pinos(p, v, atual.querySelector('.img'))
  const faixa = faixaDeVersoes(p, atual, resto)
  mostrada = v.n
  const contagem = el('p', 'p fraco', recebi(p)); contagem.id = 'recebi'
  const t = [...topo(p), contagem, faixa]
  t.push(el('p', 'p fraco', 'Para comentar uma frase ou um ponto da imagem, use Anotar na barra.' + (antes ? ' Deslize para ver a anterior.' : '')))
  if (p.marca) t.push(el('p', 'p alerta', p.marca))
  if (v.mudou) t.push(el('p', 'p nota', 'O que mudou: ' + v.mudou))
  t.push(el('div', 'p linha', [botao('Trocar texto', () => { globalThis.location.hash = p.id + '/texto' }), botao('Trocar imagem', () => { globalThis.location.hash = p.id + '/imagem' })]))
  const usar = botao('Usar este', async () => {
    usar.disabled = true
    const d = await pedir('aprovar', {id: p.id, versao: v.n}, usar.parentElement, () => usar.click())
    if (!d) return void (usar.disabled = false)
    await carregar().catch(() => {}); pronto(d.na_fila)
  }, 'forte')
  if (p.estado !== 'postado') t.push(el('div', 'p', usar))
  for (const q of p.perguntas || []) t.push(el('p', 'p', q), comentarioLivre(p, v.n, 'pergunta', q))
  if (p.resposta_pronta) t.push(el('p', 'p fraco', 'Resposta pronta, se disserem que o teste é pequeno:'), el('p', 'p nota', p.resposta_pronta))
  p.comentarios.forEach((c, i) => t.push(el('div', 'p', el('div', 'nota', [el('small', '', (i + 1) + ' · versão ' + c.versao + ' · ' + (c.trecho || {imagem: 'imagem'}[c.alvo] || 'post inteiro')), el('div', '', c.comentario)]))))
  return t
}
function comentarioLivre(p, versao, tipo, trecho) {
  const chave = p.id + ':' + tipo + (trecho || ''), c = campo(chave, 'Opcional')
  const enviar = botao('Enviar', async () => {
    enviar.disabled = true
    const d = await pedir('comentar', {id: p.id, versao, alvo: tipo, trecho, comentario: c.value}, enviar)
    enviar.disabled = false
    if (!d) return
    guardar(chave, ''); c.value = ''
    if (d === 'fila') return
    await carregar().catch(() => {}); confirmar('Comentário guardado na versão ' + versao)
  })
  return el('div', 'p', [c, enviar])
}
function medir(campoTexto, previa) {
  const n = [...campoTexto.value.trim()].length, longos = linhasLongas(previa)
  return {frase: n + ' de 280 caracteres' + (n > 280 ? ' (o X não aceita)' : '') + (longos ? ' · ' + longos + ' bloco(s) com mais de 2 linhas' : ''), ruim: n > 280 || longos}
}
function verTexto(p) {
  const v = p.versoes.at(-1), chave = p.id + ':texto'
  const c = campo(chave, 'Escreva como você quer'); c.value = guardado(chave) || v.texto; c.rows = 9
  const fio = v.resposta, chave2 = p.id + ':texto2'
  const c2 = campo(chave2, 'A sua resposta ao post'); c2.value = guardado(chave2) || (fio ? fio.texto : ''); c2.rows = 9
  const campos = fio ? [c, c2] : [c]
  const previas = campos.map(() => el('div', 'carta')), contas = campos.map(() => el('p', 'p fraco'))
  const ver = () => {
    campos.forEach((x, i) => previas[i].replaceChildren(cartaoX(x.value.trim())))
    globalThis.requestAnimationFrame(() => campos.forEach((x, i) => {
      const m = medir(x, previas[i])
      contas[i].textContent = (fio ? 'Post ' + (i + 1) + ': ' : '') + m.frase
      contas[i].className = 'p ' + (m.ruim ? 'alerta' : 'fraco')
    }))
  }
  for (const [k, x] of [[chave, c], [chave2, c2]]) x.oninput = () => { guardar(k, x.value); ver() }
  const faixa = el('div', 'faixa')
  const carta = (rotulo, texto, texto2) => el('div', 'carta', [el('div', 'rotulo', rotulo), cartaoX(texto), ...(texto2 ? [el('div', 'rotulo fio', '↳ 2 de 2'), cartaoX(texto2)] : []),
    botao('Quero assim', () => { c.value = texto; c.oninput(); if (texto2) { c2.value = texto2; c2.oninput() } c.scrollIntoView({behavior: 'smooth', block: 'center'}) })])
  p.opcoes.textos.forEach((o, i) => faixa.append(carta('Opção ' + (i + 1) + ' · ' + o.sentido, o.text, fio && o.text2)))
  faixa.append(carta('A atual (versão ' + v.n + ')', v.texto, fio && fio.texto))
  const salvar = botao('Salvar este texto', async () => {
    if (c.value.trim() === v.texto && (!fio || c2.value.trim() === fio.texto)) return confirmar('Esse texto já está salvo: versão ' + v.n)
    salvar.disabled = true
    const d = await pedir('salvar', {id: p.id, versao: v.n, texto: c.value, ...(fio ? {texto2: c2.value} : {})}, salvar)
    salvar.disabled = false
    if (d && d !== 'fila') trocado(p.id, d.n)
  }, 'forte')
  salvar.dataset.salvar = '1'
  mostrada = v.n
  ver()
  const escrita = campos.flatMap((x, i) => [el('p', 'p', fio ? 'Post ' + (i + 1) + ' (escreva por cima):' : 'Quero assim (escreva por cima):'), el('div', 'p', x), contas[i], el('div', 'faixa', previas[i])])
  return [...topo(p, 'Texto'), faixa, ...escrita, el('div', 'p', salvar)]
}
async function enviarImagem(p, v, arquivo, perto) {
  const bruta = await globalThis.createImageBitmap(arquivo), k = Math.min(1, 1600 / Math.max(bruta.width, bruta.height))
  const tela = el('canvas'); tela.width = Math.round(bruta.width * k); tela.height = Math.round(bruta.height * k)
  tela.getContext('2d').drawImage(bruta, 0, 0, tela.width, tela.height)
  const d = await pedir('salvar', {id: p.id, versao: v.n, imagem_nova: tela.toDataURL('image/png').split(',')[1]}, perto, () => enviarImagem(p, v, arquivo, perto))
  if (d && d !== 'fila') trocado(p.id, d.n)
}
function verImagem(p) {
  const v = p.versoes.at(-1), faixa = el('div', 'faixa')
  const carta = (rotulo, nome, usar) => {
    const m = el('img'); m.src = 'img/' + nome; m.alt = rotulo
    const d = el('div', 'carta', [el('div', 'rotulo', rotulo), nome ? el('div', 'img', m) : el('p', 'p', 'Sem imagem, só o texto')])
    if (usar) {
      const b = botao('Usar esta imagem', async () => {
        const r = await pedir('salvar', {id: p.id, versao: v.n, imagem: nome}, b)
        if (r && r !== 'fila') trocado(p.id, r.n)
      }, 'forte')
      d.append(b)
    }
    return d
  }
  const dele = p.opcoes.escolhidas || []
  const legenda = nome => (p.opcoes.legendas || {})[nome]
  const origem = nome => dele.includes(nome) ? 'Você escolheu · ' : dele.length && !legenda(nome) ? 'Ideia nova · ' : ''
  p.opcoes.imagens.forEach((nome, i) => faixa.append(carta(origem(nome) + 'Opção ' + (i + 1) + (legenda(nome) ? ': ' + legenda(nome) : ''), nome, nome !== v.imagem)))
  if (v.imagem) faixa.append(carta('Sem imagem', '', true))
  faixa.append(carta('A atual (versão ' + v.n + ')', v.imagem, false))
  const escolher = el('input'); escolher.type = 'file'; escolher.accept = 'image/*'
  escolher.onchange = () => escolher.files[0] && enviarImagem(p, v, escolher.files[0], escolher.parentElement || escolher).catch(() => falhou(escolher, 'não li essa imagem', 'Escolher outra', () => escolher.click()))
  const colar = botao('Colar imagem copiada', async () => {
    try {
      for (const item of await navigator.clipboard.read()) {
        const tipo = item.types.find(t => t.startsWith('image/'))
        if (tipo) return await enviarImagem(p, v, await item.getType(tipo), colar)
      }
      falhou(colar, 'não há imagem copiada', 'Colar de novo', () => colar.click())
    } catch { falhou(colar, 'não consegui colar, escolha o arquivo abaixo', 'Colar de novo', () => colar.click()) }
  })
  return [...topo(p, 'Imagem'), el('p', 'p fraco', 'Deslize para ver as opções.'), faixa, el('div', 'p', colar), el('div', 'p', escolher)]
}
function pronto(naFila) {
  const link = el('a', 'botao', 'Abrir a página de postar'); link.href = '../'
  const t = [el('h1', 'p', 'Pronto, chegou!'), el('p', 'p', naFila ? 'Aprovado. Fica na fila: a página de postar ainda tem outro post que você não marcou como postado.' : 'Este post já está na página de postar. Nada foi publicado: quem toca em Postar é você.')]
  if (!naFila) t.push(el('div', 'p', link))
  t.push(el('div', 'p', botao('Voltar à lista', () => { globalThis.location.hash = ''; desenhar() })))
  $('tela').replaceChildren(...t); globalThis.scrollTo(0, 0)
}
function desenhar() {
  const [id, parte] = globalThis.location.hash.slice(1).split('/'), p = posts.find(x => x.id === id)
  const ver = parte === 'texto' ? verTexto : parte === 'imagem' ? verImagem : verPost
  $('tela').replaceChildren(...(p ? ver(p) : lista()))
  if (p) $('tela').dataset.barraVersao = p.id + '@' + p.versoes.at(-1).n
}
globalThis.addEventListener('hashchange', () => { delete $('tela').dataset.barraVersao; dizer(''); avisos.post = false; desenhar(); avisos(); globalThis.scrollTo(0, 0) })
globalThis.addEventListener('online', esvaziar)
globalThis.addEventListener('visibilitychange', espiar)
globalThis.addEventListener('error', e => anotar('pagina ' + e.message))
globalThis.addEventListener('unhandledrejection', e => anotar('pagina ' + (e.reason && e.reason.name + ': ' + e.reason.message)))
setInterval(espiar, 6000)
globalThis.addEventListener('paste', e => {
  const [id, parte] = globalThis.location.hash.slice(1).split('/'), arquivo = e.clipboardData.files[0], p = posts.find(x => x.id === id)
  if (parte === 'imagem' && arquivo && p) enviarImagem(p, p.versoes.at(-1), arquivo, $('tela').firstElementChild)
})
carregar().then(esvaziar).catch(() => dizer('Não consegui carregar os posts. Confira o Tailscale'))
