const $ = id => document.getElementById(id)
let posts = [], alvo = null, pagina = '', mostrada = 0
const guardado = c => { try { return localStorage.getItem(c) || '' } catch { return '' } }
const guardar = (c, v) => { try { v ? localStorage.setItem(c, v) : localStorage.removeItem(c) } catch {} }
const dizer = f => { $('estado').textContent = f }
function el(t, classe, filhos) {
  const e = document.createElement(t)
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
  document.querySelectorAll('main .falha, dialog .falha').forEach(e => e.remove())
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
async function pedir(acao, corpo, perto, denovo = () => perto.click()) {
  document.querySelectorAll('.falha:not(.espera)').forEach(e => e.remove())
  confirmar(''); dizer('Enviando…')
  const pedido = {...corpo, uid: corpo.uid || Date.now().toString(36) + Math.random().toString(36).slice(2, 8)}
  const r = await mandar(acao, pedido)
  dizer('')
  if (r.d) return r.d
  if (r.recusa && r.recusa.includes('versão nova') && acao === 'salvar') {
    await carregar().catch(() => {})
    falhou(document.querySelector('[data-salvar]') || perto, 'Chegou uma versão nova enquanto você editava. Seu rascunho está guardado', 'Enviar mesmo assim', async () => {
      const d = await pedir(acao, {...pedido, mesmo_assim: true}, document.querySelector('[data-salvar]') || $('tela').lastElementChild)
      if (d && d !== 'fila') trocado(pedido.id, d.n)
    })
    return null
  }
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
      if (item.acao === 'salvar') guardar(item.corpo.id + ':texto', '')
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
  if (avisos.pagina) t.push(faixaDe('espera', 'Tem versão nova da página. Seu rascunho fica', [botao('Recarregar', () => location.reload())]))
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
const aberto = () => posts.find(x => x.id === location.hash.slice(1).split('/')[0])
async function espiar() {
  if (document.hidden) return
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
  return c.length ? 'Recebi ' + c.length + ' comentário(s) seu(s), o último às ' + c.at(-1).quando.slice(11, 16) : 'Nenhum comentário seu chegou neste post ainda'
}
function trocado(id, n) {
  guardar(id + ':texto', '')
  carregar().catch(() => {}).then(() => { location.hash = id; confirmar('Trocado: versão ' + n) })
}
function cartaoX(v, texto, imagem, toque) {
  const txt = el('div', 'txt' + (toque ? ' toca' : ''))
  for (const bloco of texto.split('\n\n')) {
    const p = el('p')
    bloco.split('\n').forEach((linha, i) => {
      if (i) p.append('\n')
      const s = el('span', '', linha)
      if (toque) s.onclick = () => comentar({versao: v, alvo: 'texto', trecho: linha}, 'Sobre a frase: ' + linha)
      p.append(s)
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
function linhasLongas(raiz) {
  return [...raiz.querySelectorAll('.txt p')].filter(p => p.offsetHeight > 45).length
}
function comentar(dados, sobre) {
  alvo = {id: aberto().id, ...dados}; $('sobre').textContent = sobre; $('nota').value = guardado('nota:' + alvo.id + alvo.alvo + (alvo.trecho || ''))
  document.querySelectorAll('dialog .falha').forEach(e => e.remove()); $('d').showModal()
}
const chaveDaNota = () => 'nota:' + alvo.id + alvo.alvo + (alvo.trecho || '')
$('nota').oninput = () => guardar(chaveDaNota(), $('nota').value)
$('fechar').onclick = () => { document.querySelectorAll('dialog .falha').forEach(e => e.remove()); $('d').close() }
$('enviar').onclick = async () => {
  const chave = chaveDaNota(), versao = alvo.versao
  $('enviar').disabled = true
  const d = await pedir('comentar', {...alvo, comentario: $('nota').value}, $('enviar').parentElement, () => $('enviar').click())
  $('enviar').disabled = false
  if (!d) return
  guardar(chave, ''); $('nota').value = ''; $('d').close()
  if (d === 'fila') return
  await carregar().catch(() => {}); confirmar('Comentário guardado na versão ' + versao)
}
function lista() {
  const t = [el('h1', '', 'Revisar posts')]
  for (const p of posts) t.push(el('div', 'p', botao([el('span', '', p.titulo), el('span', 'selo ' + p.estado.split(' ')[0], p.estado)], () => { location.hash = p.id }, 'item')))
  return t
}
function topo(p, titulo) {
  return [el('div', 'p', botao('← Voltar', () => { location.hash = titulo ? p.id : '' })), el('h1', 'p', titulo || p.titulo)]
}
function verPost(p) {
  const v = p.versoes.at(-1), antes = p.versoes.at(-2)
  const atual = cartaoX(v.n, v.texto, v.imagem, true)
  const figura = atual.querySelector('.img')
  if (figura) {
    figura.onclick = e => {
      const r = figura.getBoundingClientRect(), x = Math.round((e.clientX - r.left) / r.width * 100), y = Math.round((e.clientY - r.top) / r.height * 100)
      comentar({id: p.id, versao: v.n, alvo: 'imagem', x, y}, 'Sobre este ponto da imagem')
    }
    p.comentarios.forEach((c, i) => {
      if (c.alvo !== 'imagem' || c.versao !== v.n) return
      const pino = el('span', 'pino', String(i + 1)); pino.style.left = c.x + '%'; pino.style.top = c.y + '%'; figura.append(pino)
    })
  }
  atual.querySelectorAll('.txt span').forEach(s => { const linha = s.textContent; s.onclick = () => comentar({id: p.id, versao: v.n, alvo: 'texto', trecho: linha}, 'Sobre a frase: ' + linha) })
  atual.dataset.barraVersao = p.id + '@' + v.n
  const faixa = el('div', 'faixa', el('div', 'carta', [el('div', 'rotulo', 'Versão ' + v.n + ' (atual)'), atual]))
  if (antes) faixa.append(el('div', 'carta', [el('div', 'rotulo', 'Versão ' + antes.n + ' (anterior)'), cartaoX(antes.n, antes.texto, antes.imagem, false)]))
  if (antes) faixa.lastChild.dataset.barraVersao = p.id + '@' + antes.n
  mostrada = v.n
  const contagem = el('p', 'p fraco', recebi(p)); contagem.id = 'recebi'
  const t = [...topo(p), contagem, faixa]
  t.push(el('p', 'p fraco', 'Toque numa frase ou num ponto da imagem para comentar.' + (antes ? ' Deslize para ver a anterior.' : '')))
  if (p.marca) t.push(el('p', 'p alerta', p.marca))
  if (v.mudou) t.push(el('p', 'p nota', 'O que mudou: ' + v.mudou))
  t.push(el('div', 'p linha', [botao('Trocar texto', () => { location.hash = p.id + '/texto' }), botao('Trocar imagem', () => { location.hash = p.id + '/imagem' })]))
  const usar = botao('Usar este', async () => {
    usar.disabled = true
    const d = await pedir('aprovar', {id: p.id, versao: v.n}, usar.parentElement, () => usar.click())
    if (!d) return void (usar.disabled = false)
    await carregar().catch(() => {}); pronto(d.na_fila)
  }, 'forte')
  if (p.estado !== 'postado') t.push(el('div', 'p', usar))
  for (const q of p.perguntas || []) t.push(el('p', 'p', q), comentarioLivre(p, v.n, 'pergunta', 'Opcional', q))
  t.push(comentarioLivre(p, v.n, 'post', 'Comentário sobre este post'))
  if (p.resposta_pronta) t.push(el('p', 'p fraco', 'Resposta pronta, se disserem que o teste é pequeno:'), el('p', 'p nota', p.resposta_pronta))
  p.comentarios.forEach((c, i) => t.push(el('div', 'p', el('div', 'nota', [el('small', '', (i + 1) + ' · versão ' + c.versao + ' · ' + (c.trecho || {imagem: 'imagem'}[c.alvo] || 'post inteiro')), el('div', '', c.comentario)]))))
  return t
}
function comentarioLivre(p, versao, tipo, dica, trecho) {
  const chave = p.id + ':' + tipo + (trecho || ''), c = campo(chave, dica)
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
function verTexto(p) {
  const v = p.versoes.at(-1), chave = p.id + ':texto'
  const c = campo(chave, 'Escreva como você quer'); c.value = guardado(chave) || v.texto; c.rows = 9
  const previa = el('div', 'carta'), conta = el('p', 'p fraco')
  const ver = () => {
    previa.replaceChildren(cartaoX(v.n, c.value.trim(), null, false))
    requestAnimationFrame(() => {
      const n = [...c.value.trim()].length, longos = linhasLongas(previa)
      conta.textContent = n + ' de 280 caracteres' + (n > 280 ? ' (o X não aceita)' : '') + (longos ? ' · ' + longos + ' bloco(s) com mais de 2 linhas' : '')
      conta.className = 'p ' + (n > 280 || longos ? 'alerta' : 'fraco')
    })
  }
  c.oninput = () => { guardar(chave, c.value); ver() }
  const faixa = el('div', 'faixa')
  const carta = (rotulo, texto) => el('div', 'carta', [el('div', 'rotulo', rotulo), cartaoX(v.n, texto, null, false), botao('Quero assim', () => { c.value = texto; c.oninput(); c.scrollIntoView({behavior: 'smooth', block: 'center'}) })])
  p.opcoes.textos.forEach((o, i) => faixa.append(carta('Opção ' + (i + 1) + ' · ' + o.sentido, o.text)))
  faixa.append(carta('A atual (versão ' + v.n + ')', v.texto))
  const salvar = botao('Salvar este texto', async () => {
    if (c.value.trim() === v.texto) return confirmar('Esse texto já está salvo: versão ' + v.n)
    salvar.disabled = true
    const d = await pedir('salvar', {id: p.id, versao: v.n, texto: c.value}, salvar)
    salvar.disabled = false
    if (d && d !== 'fila') trocado(p.id, d.n)
  }, 'forte')
  salvar.dataset.salvar = '1'
  mostrada = v.n
  ver()
  return [...topo(p, 'Texto'), faixa, el('p', 'p', 'Quero assim (escreva por cima):'), el('div', 'p', c), el('div', 'p', salvar), conta, el('div', 'faixa', previa)]
}
async function enviarImagem(p, v, arquivo, perto) {
  const bruta = await createImageBitmap(arquivo), k = Math.min(1, 1600 / Math.max(bruta.width, bruta.height))
  const tela = el('canvas'); tela.width = Math.round(bruta.width * k); tela.height = Math.round(bruta.height * k)
  tela.getContext('2d').drawImage(bruta, 0, 0, tela.width, tela.height)
  const d = await pedir('salvar', {id: p.id, versao: v.n, imagem_nova: tela.toDataURL('image/png').split(',')[1]}, perto, () => enviarImagem(p, v, arquivo, perto))
  if (d && d !== 'fila') trocado(p.id, d.n)
}
function verImagem(p) {
  const v = p.versoes.at(-1), faixa = el('div', 'faixa')
  const carta = (rotulo, nome, usar) => {
    const m = el('img'); m.src = 'img/' + nome; m.alt = rotulo
    const d = el('div', 'carta', [el('div', 'rotulo', rotulo), el('div', 'img', m)])
    if (usar) {
      const b = botao('Usar esta imagem', async () => {
        const r = await pedir('salvar', {id: p.id, versao: v.n, imagem: nome}, b)
        if (r && r !== 'fila') trocado(p.id, r.n)
      }, 'forte')
      d.append(b)
    }
    return d
  }
  p.opcoes.imagens.forEach((nome, i) => faixa.append(carta('Opção ' + (i + 1), nome, nome !== v.imagem)))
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
  t.push(el('div', 'p', botao('Voltar à lista', () => { location.hash = ''; desenhar() })))
  $('tela').replaceChildren(...t); scrollTo(0, 0)
}
function desenhar() {
  const [id, parte] = location.hash.slice(1).split('/'), p = posts.find(x => x.id === id)
  const ver = parte === 'texto' ? verTexto : parte === 'imagem' ? verImagem : verPost
  $('tela').replaceChildren(...(p ? ver(p) : lista()))
}
addEventListener('hashchange', () => { dizer(''); avisos.post = false; desenhar(); avisos(); scrollTo(0, 0) })
addEventListener('online', esvaziar)
addEventListener('visibilitychange', espiar)
addEventListener('error', e => anotar('pagina ' + e.message))
addEventListener('unhandledrejection', e => anotar('pagina ' + (e.reason && e.reason.name + ': ' + e.reason.message)))
setInterval(espiar, 6000)
addEventListener('paste', e => {
  const [id, parte] = location.hash.slice(1).split('/'), arquivo = e.clipboardData.files[0], p = posts.find(x => x.id === id)
  if (parte === 'imagem' && arquivo && p) enviarImagem(p, p.versoes.at(-1), arquivo, $('tela').firstElementChild)
})
carregar().then(esvaziar).catch(() => dizer('Não consegui carregar os posts. Confira o Tailscale'))
