import {
  $, S, limpo, lembrar, lembrado, aparelho, nomeDaImagem, nomeDia, situacao, post, posts, parado, pendentes, pedeCiencia, prender,
  pelo, quando, respirar, soltar,
} from './nucleo.mjs';
import {
  F, abrir, contagem, enviando, fecharFolha, folhaAberta, folhaAnotar, folhaAntes, folhaCaminhos, folhaCiente, folhaComecos,
  folhaEditar, folhaOutraHora, folhaPassos, folhaQuando, noAr, pintarConta, refolha, voltarFolha,
} from './folhas.mjs';
import { folhaLista, levarAoAberto } from './lista.mjs';
import { atual, pintar, vizinho } from './mesa.mjs';
import { devolverNotas, guardarRascunho, notasDe, porNota, tirarNotas } from './notas.mjs';
import { pontoDe } from './post.mjs';
import { desistir, fila, montar, pedir, sincronizar } from './envio.mjs';

const { document, navigator } = globalThis;
const SEGUNDOS = 5;
const DE_NOVO = 20e3;
const baixadas = new Set();
let conta, relogioAviso, desfazer, depois, esperando;

const COM_DESFAZER = 60e3;
const SO_AVISO = 8e3;
function avisar(texto, desfaz) {
  clearTimeout(relogioAviso);
  desfazer = desfaz;
  const a = $('#aviso');
  a.innerHTML = `<span>${limpo(texto)}</span>${desfaz ? '<button data-a="desfazer">Desfazer</button>' : ''}`;
  a.hidden = false;
  (folhaAberta() ? $('#folha') : document.body).prepend(a);
  relogioAviso = setTimeout(() => { a.hidden = true; }, desfaz ? COM_DESFAZER : SO_AVISO);
}

const textos = p => p.partes.flatMap(t => t.texto.split('\n'));
function receber(dados) {
  const lia = S.dados && atual();
  S.dados = dados;
  const agora = lia && post(lia.id);
  if (!agora || agora.selo === lia.selo || !['decidir', 'marcado', 'falhou'].includes(situacao(lia))) return;
  S.trocou = { id: lia.id, antes: textos(lia) };
}
const semHora = d => JSON.stringify({ ...d, agora: '' });
const FOI = { agendar: 'Confirmado pelo servidor: hora guardada', tirar: 'Cancelado. Confirmado: fora da agenda, não sai' };
const NAO_CANCELOU = 'Ainda não cancelou. O post pode sair.';
function contarEnvio({ recusas, foram, erro }) {
  if (recusas.length) avisar(recusas.join(' '));
  else if (foram.length) avisar(FOI[foram.at(-1)] ?? (foram.length > 1 ? `Foram as ${foram.length} mudanças guardadas` : 'Foi a mudança guardada'));
  if (erro) avisar(erro);
}
function guardarParaDepois() {
  if (!navigator.serviceWorker?.controller || S.semRede) return;
  posts().filter(p => situacao(p) !== 'saiu').flatMap(p => p.partes).map(t => t.capa ?? t.imagem).filter(url => url && !baixadas.has(url)).forEach(url => {
    baixadas.add(url);
    fetch(url).then(r => r.ok || baixadas.delete(url), () => baixadas.delete(url));
  });
}
async function atualizar() {
  const antes = S.semRede;
  const r = await sincronizar();
  contarEnvio(r);
  if (folhaAberta()) { esperando = r.dados ?? esperando; return; }
  const mudou = antes !== S.semRede || (r.dados && semHora(r.dados) !== semHora(S.dados));
  if (r.dados) receber(r.dados);
  if (mudou) pintar();
  guardarParaDepois();
}

async function reler() {
  const { dados } = await sincronizar();
  if (dados) S.dados = dados;
}
const FICA = ['caminho', 'mao', 'conferir'];
async function fazer(acao, corpo, fim) {
  fecharFolha();
  $('#aviso').hidden = true;
  prender();
  const r = await pedir(acao, corpo);
  S.trocou = null;
  if (!r.guardado) await reler();
  soltar();
  if (S.foco === corpo.id && !FICA.includes(acao)) S.foco = null;
  pintar();
  if (r.erro) avisar(r.erro);
  else fim?.(r);
  if (r.guardado && navigator.onLine) atualizar();
  return r;
}
const base = p => ({ id: p.id, versao: p.versao, selo: p.selo });
const como = r => (r.guardado ? 'Guardado aqui, só vale com internet: ' : '');
const NA_DUVIDA = 'Na dúvida, ficou fora da agenda. Falta o servidor confirmar';
const JA_FOI = 'O pedido já tinha ido, não deu para desfazer';
const DESISTIU = {
  largou: () => 'Desfeito. O pedido nem saiu deste aparelho',
  falhou: () => 'Não consegui desfazer, este aparelho está sem espaço. Toque em Parar',
  duvida: acao => (['agendar', 'tirar'].includes(acao) ? NA_DUVIDA : 'O pedido pode já ter ido. Falta o servidor responder'),
};
async function desfazerGuardado(n, acao, desfeito) {
  const deu = desistir(n);
  if (deu === 'foi') { desfeito(); return; }
  pintar();
  avisar(DESISTIU[deu](acao));
  await atualizar();
  if (fila().length && !S.semRede) await atualizar();
}
const voltarAtras = (r, acao, desfeito) => (r.guardado ? () => desfazerGuardado(r.n, acao, desfeito) : desfeito);

function lido(id) {
  if (S.trocou?.id !== id) return true;
  S.trocou = null;
  S.foco = id;
  fecharFolha();
  pintar();
  avisar('O texto tinha mudado. Não marquei nem postei. Leia e toque de novo');
  return false;
}
function pronto(p, acao, dados) {
  if (!lido(p.id)) return false;
  if (!p.caminho) {
    depois = { acao, dados };
    F.sempre = false;
    abrir(() => folhaCaminhos(p.id));
    return false;
  }
  if (!pedeCiencia(p) || dados.ciente) return true;
  abrir(folhaCiente(p.id, acao, dados));
  return false;
}

function semReserva(p, r, antes) {
  if (!r.guardado || p.caminho !== 'site') return false;
  avisar(`Ainda não ${antes ? 'mudou a hora' : 'reservou'}: sem resposta do servidor`);
  return true;
}

function pararConta() { clearInterval(conta); conta = null; }
function contar(p, ciente) {
  pararConta();
  let s = SEGUNDOS;
  fecharFolha();
  abrir(() => contagem(p, s));
  pintarConta(contagem(p, s));
  conta = setInterval(() => {
    s--;
    if (s > 0) { $('#segundos').textContent = s; return; }
    pararConta();
    postarJa(p, ciente);
  }, 1000);
}
async function postarJa(p, ciente) {
  pintarConta(enviando(p));
  S.enviando = true;
  const r = await pedir('agora', { ...base(p), caminho: p.caminho, ciente });
  S.enviando = false;
  await reler();
  S.foco = null;
  pintar();
  if (r.dados?.publicado) { pintarConta(noAr(p, r.dados.links)); return; }
  fecharFolha();
  avisar(r.erro ?? r.dados.aviso);
}

function desfeito(id, frase) {
  S.foco = id;
  pintar();
  avisar(frase);
}
function remarcar(p, { dia, hora }) {
  return fazer('agendar', { ...base(p), dia, hora, caminho: p.caminho, ciente: true }, r => {
    desfeito(p.id, r.guardado ? 'Falta o servidor confirmar. Guardado aqui' : `Desfeito. Continua marcado para ${nomeDia(dia)}, ${hora}`);
  });
}
function escolher(id, hora) {
  S.escolhas[id] = hora;
  S.foco = id;
  fecharFolha();
  pintar();
}
function salvarTexto(id, corpo, frase) {
  fazer('editar', { id, ...corpo, uid: crypto.randomUUID() }, () => desfeito(id, frase));
}

function guardarNota(id, texto) {
  const p = post(id);
  guardarRascunho(`${id}|${F.ponto.chave}`, '');
  porNota(p, { ...F.ponto, texto });
  fecharFolha();
  S.foco = id;
  pintar();
  if (situacao(p) === 'marcado') mandarNotas(id);
}
async function mandarUmaAUma(p, notas) {
  let ultimo;
  for (const nota of notas) {
    const { alvo, trecho, x = null, y = null, texto, uid, versao } = nota;
    ultimo = await pedir('comentar', { id: p.id, versao, alvo, trecho: trecho || null, x, y, comentario: texto, uid });
    if (ultimo.erro) return ultimo;
    tirarNotas(p, [nota]);
  }
  return ultimo;
}
function contarNotas(r, quantas, perde) {
  if (r.erro) return avisar(r.erro);
  if (!r.guardado) return avisar(`${quantas > 1 ? `${quantas} notas mandadas` : 'Nota mandada'} ao agente${perde}`);
  const voltar = () => desfazerGuardado(r.n, 'comentar', () => avisar(JA_FOI));
  return avisar('Guardado aqui, vai quando a internet voltar', quantas === 1 && voltar);
}
function apagarNotas(id, notas) {
  const p = post(id);
  tirarNotas(p, notas);
  respirar();
  pintar();
  avisar(notas.length > 1 ? 'Notas apagadas' : 'Nota apagada', () => {
    devolverNotas(p, notas);
    desfeito(id, notas.length > 1 ? 'Desfeito. As notas voltaram' : 'Desfeito. A nota voltou');
  });
}
async function mandarNotas(id) {
  const p = post(id);
  if (!lido(id)) return;
  const perde = situacao(p) === 'marcado' ? `. Saiu da agenda, perdeu ${quando(p)}` : '';
  const notas = notasDe(p);
  if (!notas.length) { pintar(); return; }
  prender();
  const r = await mandarUmaAUma(p, notas);
  if (!r.guardado) await reler();
  soltar();
  S.foco = r.erro ? id : null;
  pintar();
  contarNotas(r, notas.length, perde);
}

const ACOES = {
  focar({ id }) { fecharFolha(); S.foco = id; S.trocou = null; pintar(); },
  andar({ passo }) {
    const outro = vizinho(atual(), Number(passo));
    if (outro) ACOES.focar({ id: outro.id });
  },
  depois() { respirar(); ACOES.andar({ passo: 1 }); },
  segue() {
    respirar();
    const [primeiro] = pendentes();
    S.foco = primeiro?.id ?? null;
    S.trocou = null;
    pintar();
  },
  lista() { abrir(folhaLista); levarAoAberto(); },
  marcar({ id, dia, hora, ciente }) {
    const p = post(id);
    if (!pronto(p, 'marcar', { dia, hora, ciente })) return;
    const antes = situacao(p) === 'marcado' && p.agenda;
    const voltar = antes
      ? () => remarcar(p, antes)
      : () => fazer('tirar', { id }, r => desfeito(id, r.guardado ? NA_DUVIDA : 'Desfeito. Fora da agenda, não sai'));
    fazer('agendar', { ...base(p), dia, hora, caminho: p.caminho, ciente: Boolean(ciente) }, r => {
      if (semReserva(p, r, antes)) return;
      const [feito, saida] = p.caminho === 'site' ? ['Reservado: ', `${nomeDia(dia)}, ${hora}, pelo Robô. ${r.dados?.aviso ?? ''}`] : ['Marcado: ', `sai ${nomeDia(dia)}, ${hora}, ${pelo(p)}`];
      const frase = parado() ? 'dia guardado, não sai enquanto estiver parado' : saida;
      avisar(`${como(r) || feito}${frase}`, voltarAtras(r, 'agendar', voltar));
    });
  },
  agora({ id, ciente }) { if (pronto(post(id), 'agora', { ciente })) contar(post(id), Boolean(ciente)); },
  ciente({ id, acao, dia, hora }) { fecharFolha(); ACOES[acao]({ id, dia, hora, ciente: true }); },
  tirar({ id }) {
    const p = post(id);
    if (!p.agenda) { fazer('tirar', { id }, r => avisar(r.guardado ? NAO_CANCELOU : 'Cancelado. Não sai')); return; }
    const { dia, hora } = p.agenda;
    const voltar = () => remarcar(p, { dia, hora });
    fazer('tirar', { id }, r => avisar(r.guardado ? NAO_CANCELOU : 'Fora da agenda. Não sai mais',
      r.guardado && p.caminho === 'site' ? undefined : voltarAtras(r, 'tirar', voltar)));
  },
  recusar({ id }) {
    fazer('recusar', { id, versao: post(id).versao }, r => avisar(`${como(r)}Recusado`, voltarAtras(r, 'recusar', () => fazer('recuperar', { id }, () => desfeito(id, 'Desfeito. Espera o seu sim')))));
  },
  trazer({ id }) { fazer('recuperar', { id }, () => desfeito(id, 'De volta para decidir')); },
  desfazer() { $('#aviso').hidden = true; desfazer?.(); },
  async tentar() {
    await atualizar();
    if (fila().length) avisar('Ainda sem resposta do servidor');
  },
  caminhos({ id }) { depois = null; F.sempre = false; abrir(() => folhaCaminhos(id)); },
  async escolherCaminho({ id, caminho }) {
    const p = post(id);
    const segue = depois;
    depois = null;
    if (situacao(p) === 'marcado') await fazer('agendar', { ...base(p), dia: p.agenda.dia, hora: p.agenda.hora, caminho, ciente: true });
    const r = await fazer('caminho', { id, caminho, lembrar: F.sempre });
    S.foco = id;
    pintar();
    if (r.erro || !segue) return;
    if (caminho !== 'mao') ACOES[segue.acao]({ id, ...segue.dados });
    else if (!r.guardado) ACOES.mao({ id });
  },
  mao({ id, ciente }) {
    const p = post(id);
    if (!lido(id)) return;
    if (pedeCiencia(p) && !ciente) { abrir(folhaCiente(id, 'mao', {})); return; }
    fazer('mao', { ...base(p), aparelho: aparelho(), ciente: Boolean(ciente) }, r => {
      lembrar('abertos', { ...lembrado('abertos'), [id]: r.dados.abrir });
      ACOES.passos({ id });
    });
  },
  passos({ id }) { S.foco = id; abrir(() => folhaPassos(id)); prepararImagens(post(id)); },
  postei({ id }) { fazer('postei', { id }, () => avisar('Certo. Falta conferir no X')); },
  liberar({ id }) { fazer('liberar', { id }, () => avisar('Certo, voltou para decidir')); },
  conferir({ id }) {
    fazer('conferir', { id }, r => avisar(`${r.dados.frase}${r.dados.falhas.length ? `: ${r.dados.falhas.join(', ')}` : ''}`));
    avisar('Lendo o X…');
  },
  parar() { fazer('parar', {}, () => avisar('Parado. Nada sai sozinho', () => fazer('soltar', {}))); },
  soltar() { fazer('soltar', {}, () => avisar('Voltou. Os marcados saem na hora', () => fazer('parar', {}))); },
  verTodos() {
    S.so = null;
    globalThis.history.replaceState(null, '', globalThis.location.pathname);
    pintar();
  },
  novos() { fazer('novos', {}, () => avisar('Pedido feito ao agente')); },
  quando({ id }) { if (lido(id)) abrir(() => folhaQuando(id)); },
  outraHora({ id, dia }) { F.hora = null; abrir(() => folhaOutraHora(id, dia)); },
  usarHora({ id, dia, hora }) {
    if (situacao(post(id)) === 'marcado') { ACOES.marcar({ id, dia, hora }); return; }
    escolher(id, { dia, hora });
  },
  usarAgora({ id }) {
    if (situacao(post(id)) === 'marcado') { fecharFolha(); ACOES.agora({ id }); return; }
    escolher(id, { agora: true });
  },
  anotar({ id, chave, x, y }) {
    const p = post(id);
    if (!lido(id)) return;
    F.ponto = pontoDe(p, chave, { x, y });
    abrir(() => folhaAnotar(id));
  },
  notaPronta({ id, texto }) {
    if (situacao(post(id)) !== 'marcado') { guardarNota(id, texto); return; }
    const campo = $('#escrever textarea');
    campo.value = texto;
    campo.dispatchEvent(new Event('input', { bubbles: true }));
  },
  apagarNota({ id, chave, uid }) {
    guardarRascunho(`${id}|${chave}`, '');
    fecharFolha();
    apagarNotas(id, notasDe(post(id)).filter(n => n.uid === uid));
  },
  limparNotas({ id }) { apagarNotas(id, notasDe(post(id))); },
  mandarNotas({ id }) { mandarNotas(id); },
  comecos({ id }) { if (lido(id)) abrir(() => folhaComecos(id)); },
  usarComeco({ id, n }) {
    const p = post(id);
    const o = p.opcoes.textos[n];
    const [texto, texto2 = null] = p.partes.map((t, i) => [o.texto, o.texto2][i] ?? t.texto);
    salvarTexto(id, { versao: p.versao, texto, texto2, imagem: nomeDaImagem(p.partes[0].imagem) }, `Ficou o começo ${Number(n) + 1}. Falta o seu sim`);
  },
  editar({ id }) { F.edicao = null; abrir(() => folhaEditar(id)); },
  usarImagem({ nome }) { F.edicao.imagem = nome; refolha(); },
  salvar({ id }) {
    const { textos: [texto, texto2 = null], imagem, versao } = F.edicao;
    salvarTexto(id, { versao, texto, texto2, imagem }, 'Versão nova guardada. Falta o seu sim');
  },
  async copiar({ id, parte }) {
    await navigator.clipboard.writeText(post(id).partes[parte].texto);
    avisar('Texto copiado');
  },
  guardarImagem({ id, parte }) { guardarImagem(post(id).partes[parte].imagem); },
  antes({ id }) { abrir(() => folhaAntes(id)); },
  fechar() { fecharFolha(); },
  voltar() { voltarFolha(); },
};

const prontas = new Map();
function prepararImagens(p) {
  p.partes.filter(t => t.imagem && !prontas.has(t.imagem)).forEach(async t => {
    const resposta = await fetch(t.imagem).catch(() => null);
    if (!resposta?.ok) return;
    const dados = await resposta.blob();
    prontas.set(t.imagem, new File([dados], nomeDaImagem(t.imagem), { type: dados.type }));
  });
}
async function guardarImagem(endereco) {
  const arquivo = prontas.get(endereco);
  if (arquivo && navigator.canShare?.({ files: [arquivo] }) && globalThis.matchMedia('(pointer: coarse)').matches) {
    try { await navigator.share({ files: [arquivo] }); return; } catch (erro) { if (erro.name === 'AbortError') return; }
  }
  const a = document.createElement('a');
  Object.assign(a, { href: endereco, download: nomeDaImagem(endereco) });
  a.click();
  avisar(`${nomeDaImagem(endereco).endsWith('.mp4') ? 'Vídeo guardado' : 'Imagem guardada'} nos downloads`);
}

const POR_CENTO = 100;
function lugarNaFoto(b, e) {
  const r = b.getBoundingClientRect();
  const ponto = (v, inicio, tamanho) => Math.min(POR_CENTO, Math.max(0, Math.round((v - inicio) / tamanho * POR_CENTO)));
  return { x: ponto(e.clientX, r.left, r.width), y: ponto(e.clientY, r.top, r.height) };
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-a]');
  if (!b || b.disabled) return;
  const naFoto = b.classList.contains('foto') && e.detail ? lugarNaFoto(b, e) : {};
  ACOES[b.dataset.a]({ ...b.dataset, ...naFoto });
});
document.addEventListener('submit', e => {
  if (e.target.id !== 'escrever') return;
  e.preventDefault();
  const pedido = $('textarea', e.target).value.trim();
  if (pedido) guardarNota(e.target.dataset.id, pedido);
});
const MUDANCAS = {
  sempre(campo) { F.sempre = campo.checked; },
  'outra-hora'(campo) { if (campo.value) { F.hora = campo.value; refolha(); } },
};
document.addEventListener('change', e => MUDANCAS[e.target.id]?.(e.target));
document.addEventListener('input', e => {
  if (e.target.form?.id === 'escrever') {
    guardarRascunho(`${e.target.form.dataset.id}|${F.ponto.chave}`, e.target.value);
    $('.principal', e.target.form).disabled = !e.target.value.trim();
    return;
  }
  const { parte } = e.target.dataset;
  if (parte === undefined || !F.edicao) return;
  F.edicao.textos[parte] = e.target.value;
  const letras = [...e.target.value].length;
  $(`#conta-${parte}`).textContent = `${letras} de 280`;
  $(`#conta-${parte}`).className = letras > 280 ? 'demais' : '';
});

$('#folha').addEventListener('close', () => {
  if (folhaAberta()) return;
  document.body.prepend($('#aviso'));
  respirar();
  pararConta();
  fecharFolha();
  if (!esperando) return;
  receber(montar(lembrado('copia').dados));
  esperando = null;
  pintar();
});
$('#folha').addEventListener('cancel', e => { if (S.enviando) e.preventDefault(); });
$('#folha').addEventListener('click', e => { if (e.target.id === 'folha' && !$('#folha').classList.contains('conta')) fecharFolha(); });

let toque;
document.addEventListener('touchstart', e => { toque = e.target.closest('.papel') && { x: e.touches[0].clientX, y: e.touches[0].clientY }; }, { passive: true });
document.addEventListener('touchend', e => {
  if (!toque || pendentes().length < 2) return;
  const { clientX, clientY } = e.changedTouches[0];
  const x = clientX - toque.x;
  if (Math.abs(x) > 60 && Math.abs(x) > 2 * Math.abs(clientY - toque.y)) ACOES.andar({ passo: x < 0 ? 1 : -1 });
}, { passive: true });

const LADOS = { ArrowLeft: -1, ArrowRight: 1 };
const ocupado = e => folhaAberta() || $('#app').inert || e.target.closest('input, textarea, select');
const comTecla = e => e.altKey || e.ctrlKey || e.metaKey;
document.addEventListener('keydown', e => {
  if (!LADOS[e.key] || comTecla(e) || ocupado(e) || !pendentes().length) return;
  e.preventDefault();
  ACOES.andar({ passo: LADOS[e.key] });
});

document.addEventListener('visibilitychange', () => {
  if (!document.hidden) { atualizar(); return; }
  if (!conta) return;
  fecharFolha();
  avisar('Não postei: você saiu da tela antes dos 5 segundos');
});
globalThis.addEventListener('online', async () => { await atualizar(); if (fila().length) atualizar(); });
globalThis.addEventListener('offline', () => { S.semRede = true; if (!folhaAberta()) pintar(); });
globalThis.addEventListener('storage', e => { if (e.key?.endsWith(':notas')) pintar(); });
setInterval(() => { if (!document.hidden && !S.enviando) atualizar(); }, DE_NOVO);

const soEstes = new URLSearchParams(globalThis.location.search).get('so');
if (soEstes) S.so = soEstes.split(',');
const copia = lembrado('copia');
if (copia) { S.dados = montar(copia.dados); S.semRede = !navigator.onLine; pintar(); }
await atualizar();
if (!S.dados) $('#app').innerHTML = '<p class="carregando">Sem internet. Abra uma vez com internet para guardar os posts aqui.</p>';
navigator.serviceWorker?.register('sw.js');
