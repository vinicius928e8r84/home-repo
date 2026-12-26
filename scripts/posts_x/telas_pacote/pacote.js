const { document, window } = globalThis;
const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const S = { itens: [], foco: null, lido: '', parado: false, semRede: false, ocupado: false, recebido: '', visto: '', desde: 0 };
const ESPERA_PARA_LER = 700;
const ICONES = {
  agora: '<path d="M21 3 10.5 13.5M21 3l-6.5 18-4-7.5L3 9.5 21 3Z"/>',
  antes: '<path d="M15 5l-7 7 7 7"/>',
  depois: '<path d="M9 5l7 7-7 7"/>',
  feito: '<path d="M5 12.5l4.5 4.5L19 7"/>',
};
const icone = nome => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONES[nome]}</svg>`;
const limpo = texto => String(texto).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const faltam = () => S.itens.filter(p => p.estado === 'falta');
const prontos = () => faltam().filter(p => !p.problema);
const atual = () => S.itens.find(p => p.id === S.foco) ?? faltam()[0] ?? S.itens[0];
const quando = p => `${p.dia}, ${p.hora}`;
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

function horario(p) {
  if (p.estado === 'aprovado' && p.passou) return p.situacao === 'ja' ? 'Já, em poucos minutos' : `Se a rede for ligada até ${p.limite}`;
  if (p.passou) return p.situacao === 'ja' ? 'Assim que você aprovar' : `Assim que a rede for ligada, em até ${p.prazo_h} h`;
  return quando(p);
}

function midia(p, m) {
  const endereco = `midia/${encodeURIComponent(p.id)}/${m.arquivo}?v=${p.visto.slice(0, 12)}`;
  if (!m.video) return `<img src="${endereco}" alt="Imagem do post" data-midia>`;
  const capa = p.capa ? ` poster="midia/${encodeURIComponent(p.id)}/miniatura?v=${p.visto.slice(0, 12)}"` : '';
  return `<video src="${endereco}"${capa} controls playsinline preload="metadata" data-midia></video>`;
}

function conteudo(p) {
  const blocos = p.partes.map((texto, parte) => {
    const midias = p.midias.filter(m => m.parte === parte).map(m => midia(p, m)).join('');
    const rotulo = p.partes.length > 1 ? `<p class="rotulo">Parte ${parte + 1} de ${p.partes.length}</p>` : '';
    return `${rotulo}${p.rede === 'x' ? '' : midias}${parte ? '' : titulo(p)}<p class="texto" data-parte="${parte}">${limpo(texto)}</p>${p.rede === 'x' ? midias : ''}`;
  });
  const legenda = p.legenda ? `<details><summary>Legenda do vídeo</summary><p class="texto">${limpo(p.legenda)}</p></details>` : '';
  return blocos.join('') + legenda;
}
const titulo = p => p.titulo ? `<p class="rotulo">Título</p><p class="texto titulo">${limpo(p.titulo)}</p><p class="rotulo">Descrição</p>` : '';

function recados(p) {
  if (p.problema) return `<p class="recado ruim">Não dá para aprovar: ${limpo(p.problema)}</p>`;
  if (p.aviso && p.estado === 'falta') return `<p class="recado">${limpo(p.aviso)}</p>`;
  return '';
}

function botaoDeAprovar(p) {
  const travado = p.problema || S.semRede || S.ocupado ? 'disabled' : '';
  const ja = p.situacao === 'ja';
  const frases = { ja: `Publicar no ${p.nome}`, marcado: 'Aprovar para', desligada: 'Aprovar, com a rede desligada' };
  const forte = ja ? 'sai em poucos minutos' : horario(p);
  const figura = ja || p.passou ? icone('agora') : `<b class="num">${p.numero}</b>`;
  return `<button class="aprovar ${ja ? 'ja' : ''}" data-a="aprovar" ${travado}>${figura}<span>${frases[p.situacao]}<b>${forte}</b></span></button>`;
}

function pes(p) {
  const n = prontos().length;
  const principal = p.estado === 'falta'
    ? botaoDeAprovar(p)
    : `<div class="sim">${icone('feito')}<span>${p.situacao === 'desligada' ? 'Aprovado, com a rede desligada' : 'Aprovado'}<b>${horario(p)}</b></span></div><button class="leve" data-a="desfazer" data-id="${limpo(p.id)}" ${S.semRede || S.ocupado ? 'disabled' : ''}>Desfazer</button>`;
  const todos = n > 1 ? `<button class="leve" data-a="tudo" ${S.semRede || S.ocupado ? 'disabled' : ''}>Aprovar tudo (${n})</button>` : '';
  return `<div class="pes">${principal}${todos}</div>`;
}

function faixas() {
  if (S.semRede) return `<p class="faixa"><b>Sem internet.</b> Cópia das ${S.lido}. Para aprovar, conecte.</p>`;
  if (S.parado) return '<p class="faixa parada"><b>Envio parado.</b> Nada sai até voltar a ligar.</p>';
  return S.copia ? '<p class="faixa">Exemplo: nada aqui é real nem sai.</p>' : '';
}

const primeiraLinha = p => (p.titulo || p.partes[0]).split('\n')[0];
function celula(p, aberto) {
  const marca = p.estado === 'aprovado' ? icone('feito') : p.situacao === 'ja' ? 'já' : p.hora;
  return `<button class="${p.estado}" data-a="focar" data-id="${limpo(p.id)}" aria-current="${p === aberto}" aria-label="${p.nome}, ${quando(p)}, ${p.estado === 'aprovado' ? 'aprovado' : 'falta aprovar'}"><small>${p.nome}</small><b>${marca}</b><em><span>${horario(p)}</span><span>${limpo(primeiraLinha(p))}</span></em></button>`;
}

function pintar() {
  const p = atual();
  const rolagem = $('.papel')?.dataset.id === p?.id ? $('.papel')?.scrollTop : 0;
  if (!p) {
    $('#app').innerHTML = `${faixas()}<section class="acabou"><h1>Nada para aprovar</h1><p>Quando houver um post pronto, ele aparece aqui.</p></section>`;
    return;
  }
  S.foco = p.id;
  if (S.visto !== p.id + p.visto) Object.assign(S, { visto: p.id + p.visto, desde: Date.now() });
  const n = faltam().length;
  const cabeca = n ? `Falta aprovar <span>${plural(n, 'item', 'itens')} de ${S.itens.length}</span>` : 'Tudo aprovado';
  $('#app').innerHTML = `${faixas()}<nav class="tira" aria-label="Itens">${S.itens.map(i => celula(i, p)).join('')}</nav>
    <section class="mesa"><div class="cabeca"><h1>${cabeca}</h1><button data-a="andar" data-passo="-1" aria-label="Anterior">${icone('antes')}</button><button data-a="andar" data-passo="1" aria-label="Próximo">${icone('depois')}</button></div>
    <div class="papel" data-id="${limpo(p.id)}">${recados(p)}<h2>${p.nome}</h2><dl class="fatos"><dt>Sai</dt><dd>${horario(p)}</dd><dt>Quem vê</dt><dd>${p.quem_ve}</dd></dl>${conteudo(p)}</div>${pes(p)}</section>`;
  $('.papel').scrollTop = rolagem;
  $('.tira [aria-current=true]').scrollIntoView({ block: 'nearest', inline: 'nearest' });
  document.querySelectorAll('[data-midia]').forEach(e => e.addEventListener('error', () => e.insertAdjacentHTML('afterend', '<p class="recado ruim">Não abriu neste aparelho. Não aprove sem ver.</p>'), { once: true }));
}

let relogioDoAviso;
function avisar(texto, desfaz) {
  clearTimeout(relogioDoAviso);
  const aviso = $('#aviso');
  aviso.innerHTML = `<span>${limpo(texto)}</span>${desfaz ? '<button data-a="desfazerUltimos">Desfazer</button>' : ''}`;
  const mesa = $('.mesa')?.getBoundingClientRect();
  if (mesa) Object.entries({ topo: mesa.top + 1, esquerda: mesa.left + 12, largura: mesa.width - 24 }).forEach(([nome, px]) => aviso.style.setProperty(`--${nome}`, `${px}px`));
  aviso.hidden = false;
  relogioDoAviso = setTimeout(() => { aviso.hidden = true; }, 12000);
}

async function buscar() {
  try {
    const resposta = await fetch('dados.json', { cache: 'no-store' });
    if (!resposta.ok) throw new Error('resposta ruim');
    return await resposta.text();
  } catch {
    return null;
  }
}

function receber(texto) {
  const recebido = texto.replace(/"lido": "[^"]*"/, '');
  const mudou = S.semRede || recebido !== S.recebido;
  Object.assign(S, JSON.parse(texto), { recebido, semRede: false });
  return mudou;
}

function ficarSemRede() {
  const mudou = !S.semRede;
  S.semRede = true;
  return mudou;
}

function mostrar(texto) {
  const emFoco = () => S.itens.find(p => p.id === S.foco);
  const antes = emFoco();
  if (texto === null ? ficarSemRede() : receber(texto)) pintar();
  const depois = emFoco();
  if (antes && depois?.estado === 'falta' && depois.visto !== antes.visto) avisar('Este item mudou. Veja o de agora');
}

async function mandar(acao, itens) {
  if (S.ocupado) return false;
  S.ocupado = true;
  pintar();
  let dados = {};
  let erro = 'Sem resposta. Veja abaixo o que ficou aprovado';
  try {
    const resposta = await fetch(acao, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Na-Mao': '1' }, body: JSON.stringify({ itens }) });
    dados = await resposta.json();
    erro = resposta.ok ? '' : dados.erro;
  } catch {}
  S.ocupado = false;
  mostrar(await buscar());
  if (erro) avisar(erro);
  return erro ? null : dados;
}

async function desfazer(itens, tudoCerto) {
  const feito = await mandar('desfazer', itens);
  if (feito) {
    S.foco = feito.mexidos[0];
    avisar(feito.ficaram.length ? `Desfeito, menos: ${feito.ficaram.join(', ')}` : tudoCerto);
  }
  pintar();
}

const tocado = p => ({ id: p.id, visto: p.visto, situacao: p.situacao });
async function aprovar(itens) {
  S.ultimos = itens.map(p => p.id);
  const deu = await mandar('aprovar', itens.map(tocado));
  if (deu) {
    S.foco = faltam()[0]?.id ?? S.foco;
    avisar(itens.length > 1 ? `${itens.length} aprovados` : `${itens[0].nome} aprovado`, true);
  }
  pintar();
}

function grupo(classe, nome, frase, itens) {
  if (!itens.length) return '';
  const linhas = itens.map(p => `<li><b>${p.nome}<time>${classe === 'ja' ? 'já' : p.passou ? 'ao ligar' : quando(p)}</time></b><span>${limpo(primeiraLinha(p))}</span><span>${p.quem_ve}</span></li>`);
  return `<section class="grupo ${classe}"><h3>${nome}</h3><p>${frase}</p><ul>${linhas.join('')}</ul></section>`;
}

const ACOES = {
  focar({ id }) { S.foco = id; pintar(); $('.papel').scrollTop = 0; },
  andar({ passo }) {
    const i = S.itens.indexOf(atual()) + Number(passo);
    ACOES.focar({ id: S.itens[(i + S.itens.length) % S.itens.length].id });
  },
  aprovar() { return Date.now() - S.desde < ESPERA_PARA_LER ? null : aprovar([atual()]); },
  desfazer({ id }) { return desfazer([id], 'Desfeito. Este item não sai'); },
  desfazerUltimos() { return desfazer(S.ultimos, 'Desfeito. Nada disso sai'); },
  tudo() {
    const itens = prontos();
    const de = nome => itens.filter(p => p.situacao === nome);
    const ja = de('ja').length;
    const fora = faltam().length - itens.length;
    S.lista = itens;
    $('#folha').innerHTML = `<div class="topo"><h2 id="folha-titulo">Aprovar ${itens.length} itens</h2><button class="fechar" data-a="fechar">Voltar</button></div><div class="miolo">
      ${grupo('ja', `${ja === 1 ? 'Sai' : 'Saem'} em público já`, 'Em poucos minutos. Na mesma rede, um a cada 30 min.', de('ja'))}
      ${ja ? '' : '<section class="grupo"><h3>Nada sai em público agora</h3></section>'}
      ${grupo('marcado', 'Saem em público na hora marcada', 'Sozinhos, sem outro toque seu.', de('marcado'))}
      ${grupo('desligada', 'Rede desligada', 'Só saem se a rede for ligada até 2 h depois da hora. No X, até 24 h.', de('desligada'))}
      ${fora ? `<section class="grupo"><h3>${plural(fora, 'item fica de fora', 'itens ficam de fora')}</h3><p>Tem problema. Abra para ver.</p></section>` : ''}</div>
      <button class="aprovar ${ja ? 'ja' : ''}" data-a="confirmar">${icone(ja ? 'agora' : 'feito')}<span>${ja ? `${plural(ja, 'sai', 'saem')} já em público` : 'Nada sai agora'}<b>Aprovar os ${itens.length}</b></span></button>`;
    S.aberta = Date.now();
    $('#folha').showModal();
  },
  confirmar() {
    if (Date.now() - S.aberta < ESPERA_PARA_LER) return null;
    $('#folha').close();
    return aprovar(S.lista);
  },
  fechar() { $('#folha').close(); },
};
document.addEventListener('click', evento => {
  const botao = evento.target.closest('[data-a]');
  if (botao && !botao.disabled) ACOES[botao.dataset.a](botao.dataset);
});

document.addEventListener('play', evento => evento.target.classList.add('grande'), true);

const vendo = () => $('#folha').open || S.ocupado || [...document.querySelectorAll('video')].some(v => !v.paused);
async function atualizar() {
  if (vendo()) return;
  const texto = await buscar();
  if (!vendo()) mostrar(texto);
}
setInterval(atualizar, 20000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) atualizar(); });
window.addEventListener('online', atualizar);
window.addEventListener('offline', atualizar);
buscar().then(texto => { mostrar(texto); pintar(); });
