import { $, S, limpo, prender, respirar, soltar } from './nucleo.mjs';
import { V, atual, esquecer, escolha, escolher, item, ler, mandar, notas, pendentes, porNota, quando, relogio, titulo, trocarNotas, verPar } from './dados.mjs';
import { anota, barra, capaVista, faixa, fim, folhaDaNota, lista, mando, mexe, pagina, pares, textos } from './pecas.mjs';

const { document } = globalThis;
const DE_NOVO = 20e3;
const COM_DESFAZER = 60e3;
const SO_AVISO = 8e3;
let montado = '';
let relogioAviso, desfaz, ponto, rolou, ocupado;

const folha = $('#folha');
const video = () => $('video');
function avisar(texto, voltar) {
  clearTimeout(relogioAviso);
  desfaz = voltar;
  const a = $('#aviso');
  a.innerHTML = `<span>${limpo(texto)}</span>${voltar ? '<button data-a="desfazer">Desfazer</button>' : ''}`;
  a.hidden = false;
  relogioAviso = setTimeout(() => { a.hidden = true; }, voltar ? COM_DESFAZER : SO_AVISO);
}
function abrir(html) {
  video()?.pause();
  folha.innerHTML = html;
  if (!folha.open) folha.showModal();
}
const fechar = () => { if (folha.open) folha.close(); };

const duracao = p => p.duracao || video()?.duration || 0;
function andar() {
  const p = atual();
  const v = video();
  if (!p || !v) return;
  const total = duracao(p);
  const s = v.currentTime;
  $('.trilho s').style.width = `${total ? s / total * 100 : 0}%`;
  $('.trilho').ariaValueNow = Math.round(s);
  $('.onde b').textContent = relogio(s);
  $('.onde em').textContent = total ? relogio(total) : '';
  $('.onde span').textContent = p.capitulos.findLast(([c]) => c <= s)?.[1] ?? titulo(p);
  seguir(s, v);
}
function seguir(s, v) {
  const fala = [...document.querySelectorAll('.fala')].findLast(f => Number(f.dataset.s) <= s + 0.2);
  if (!fala || fala.classList.contains('ja')) return;
  $('.fala.ja')?.classList.remove('ja');
  fala.classList.add('ja');
  if (!v.paused && Date.now() - (rolou ?? 0) > 4000) $('.painel').scrollTo({ top: fala.offsetTop - 90, behavior: 'smooth' });
}
function medirTrilho(p) {
  const total = duracao(p);
  $('.trilho').ariaValueMax = Math.round(total);
  document.querySelectorAll('.trilho i').forEach((pedaco, n) => {
    pedaco.style.flex = Math.max(1, (p.capitulos[n + 1]?.[0] ?? total) - (p.capitulos[n]?.[0] ?? 0));
  });
}
function mostrarCapa(p) {
  const capa = $('.capa');
  if (!capa) return;
  video().pause();
  capa.src = capaVista(p);
  capa.alt = `Capa ${verPar(p) + 1}`;
  capa.hidden = false;
}
function ligarVideo(p) {
  const v = video();
  v.addEventListener('timeupdate', andar);
  v.addEventListener('loadedmetadata', () => { medirTrilho(p); andar(); });
  v.addEventListener('play', () => { $('.tela').classList.add('tocando'); if ($('.capa')) $('.capa').hidden = true; });
  v.addEventListener('pause', () => $('.tela').classList.remove('tocando'));
  medirTrilho(p);
}
function pintar() {
  const p = atual();
  if (!p) {
    montado = '';
    $('#app').innerHTML = `${barra()}${faixa()}${fim()}`;
    return;
  }
  const chave = `${p.id}|${p.visto}`;
  if (montado === chave) {
    $('.barra').outerHTML = barra();
    if ($('.faixa')) $('.faixa').remove();
    $('.barra').insertAdjacentHTML('afterend', faixa());
  } else {
    montado = chave;
    $('#app').innerHTML = pagina(p);
    ligarVideo(p);
  }
  const altura = $('.painel').scrollTop;
  $('.painel').innerHTML = `${pares(p)}${textos(p)}`;
  $('.painel').scrollTop = altura;
  $('.mando').innerHTML = mando(p);
  andar();
}

async function reler() {
  const dados = await ler();
  if (dados) S.dados = dados;
}
async function fazer(acao, p, corpo, pronto) {
  ocupado = true;
  prender();
  video()?.pause();
  $('#aviso').hidden = true;
  const r = await mandar(acao, { id: p.id, visto: p.visto, ...corpo });
  await reler();
  ocupado = false;
  soltar();
  if (r.erro) V.foco = p.id;
  else pronto();
  pintar();
  if (r.erro) avisar(r.erro);
}
function seguinte(id) {
  V.foco = null;
  V.adiados = V.adiados.filter(n => n !== id);
}
function voltarA(id, frase) {
  V.foco = id;
  avisar(frase);
}
const aqui = nome => fn => dados => { const p = atual(); if (p && nome(p)) fn(p, dados); };
const seMexe = aqui(mexe);
const sempre = aqui(() => true);

function desmarcar(id, frase) {
  const p = item(id);
  if (p) mandarIds('desfazer', p, () => voltarA(id, frase));
}
async function mandarIds(acao, p, pronto) {
  ocupado = true;
  prender();
  const r = await mandar(acao, p.id);
  await reler();
  ocupado = false;
  soltar();
  if (r.erro) avisar(r.erro);
  else pronto();
  pintar();
}
const deVolta = (id, frase) => { const p = item(id); if (p) fazer('trazer', p, {}, () => voltarA(id, frase)); };

const FRASES = { ja: () => 'Publicando: abre para todos em poucos minutos', marcado: p => `Marcado: abre ${quando(p)}`, desligada: () => 'Marcado, com o YouTube desligado' };
function marcar(p) {
  const { par, teste } = escolha(p);
  const comPar = p.pares.length > 0 ? { par, teste } : {};
  fazer('aprovar', p, { situacao: p.situacao, ...comPar }, () => {
    seguinte(p.id);
    const qual = p.pares.length > 1 ? `, com ${p.curto ? 'a capa' : 'o par'} ${par + 1}` : '';
    avisar(`${FRASES[p.situacao](p)}${qual}`, () => desmarcar(p.id, 'Desfeito. Não sai sem outro sim seu'));
  });
}

function alvoDe(p, alvo) {
  const [tipo, n] = alvo.split('-');
  return {
    par: () => ({ nome: p.curto ? `Capa ${Number(n) + 1}` : `Par ${Number(n) + 1}`, trecho: p.curto ? '' : p.pares[n] }),
    titulo: () => ({ nome: 'Título', trecho: p.titulo }),
    descricao: () => ({ nome: 'Descrição', trecho: p.partes[0].split('\n')[n] }),
    fala: () => ({ nome: `Em ${relogio(n)}`, trecho: p.falas.find(([s]) => String(s) === n)?.[1] ?? '' }),
  }[tipo]();
}
function anotar(p, alvo) {
  if (!anota(p)) return;
  ponto = { alvo, ...alvoDe(p, alvo) };
  abrir(folhaDaNota(p, ponto));
}
function guardarNota(texto) {
  const p = atual();
  porNota(p, { alvo: ponto.alvo, trecho: `${ponto.nome}: ${ponto.trecho}`, texto });
  fechar();
  pintar();
}
const guardarEscolha = (p, nova) => { escolher(p, nova); pintar(); };

const ACOES = {
  lista() { abrir(lista()); },
  fechar,
  focar({ id }) { V.foco = id; fechar(); pintar(); },
  segue() { V.foco = null; respirar(); pintar(); },
  depois() {
    const p = atual();
    V.adiados = [...V.adiados.filter(n => n !== p.id), p.id];
    V.foco = null;
    respirar();
    pintar();
    if (pendentes().length < 2) avisar('É o único que falta. Fica aqui para depois');
  },
  tocar() { const v = video(); if (v.paused) v.play(); else v.pause(); },
  ir({ s }) { video().currentTime = Number(s); if ($('.capa')) $('.capa').hidden = true; andar(); },
  aba({ nome }) { V.aba = nome; pintar(); },
  par: sempre((p, { n }) => {
    V.ver[p.id] = Number(n);
    mostrarCapa(p);
    if (p.curto && mexe(p)) escolher(p, { par: Number(n), teste: [Number(n)] });
    pintar();
  }),
  primeiro: seMexe((p, { n }) => {
    const par = Number(n);
    guardarEscolha(p, { par, teste: [...new Set([...escolha(p).teste, par])].sort() });
  }),
  teste: seMexe((p, { n }) => {
    const { teste } = escolha(p);
    const par = Number(n);
    guardarEscolha(p, { teste: teste.includes(par) ? teste.filter(t => t !== par) : [...teste, par].sort() });
  }),
  marcar: seMexe(marcar),
  tirar: sempre(p => desmarcar(p.id, 'Fora da agenda. Não sai mais')),
  recusar: seMexe(p => fazer('recusar', p, {}, () => {
    seguinte(p.id);
    avisar('Recusado. Não sai', () => deVolta(p.id, 'Desfeito. Espera o seu sim'));
  })),
  trazer: sempre(p => deVolta(p.id, 'De volta para decidir')),
  anotar: sempre((p, { alvo }) => anotar(p, alvo)),
  anotarAqui: sempre(p => {
    const s = video().currentTime;
    const fala = p.falas.findLast(([f]) => f <= s + 0.2) ?? p.falas[0];
    anotar(p, `fala-${fala ? fala[0] : Math.floor(s)}`);
  }),
  pronta({ texto }) { guardarNota(texto); },
  apagarNota() {
    const p = atual();
    trocarNotas(p, notas(p).filter(n => n.alvo !== ponto.alvo));
    fechar();
    pintar();
  },
  limparNotas: sempre(p => {
    const eram = notas(p);
    trocarNotas(p, []);
    respirar();
    pintar();
    avisar(eram.length > 1 ? 'Notas apagadas' : 'Nota apagada', () => { trocarNotas(p, eram); voltarA(p.id, 'Desfeito. As notas voltaram'); pintar(); });
  }),
  mandarNotas: sempre(p => {
    const minhas = notas(p);
    const perde = p.estado === 'marcado' ? `. Saiu da agenda, perdeu ${quando(p)}` : '';
    fazer('anotar', p, { notas: minhas }, () => {
      esquecer(p);
      seguinte(p.id);
      avisar(`${minhas.length > 1 ? 'Notas mandadas' : 'Nota mandada'} ao agente${perde}`, () => deVolta(p.id, 'Desfeito. Falta o seu sim'));
    });
  }),
  desfazer() { $('#aviso').hidden = true; desfaz?.(); },
};
document.addEventListener('click', e => {
  const b = e.target.closest('[data-a]');
  if (b && !b.disabled) ACOES[b.dataset.a](b.dataset);
  else if (e.target.closest('.tela')) ACOES.tocar();
  else if (e.target === folha) fechar();
});
document.addEventListener('submit', e => {
  e.preventDefault();
  const texto = $('textarea', e.target).value.trim();
  if (texto) guardarNota(texto);
});
document.addEventListener('input', e => {
  if (e.target.form?.id === 'escrever') $('.principal', e.target.form).disabled = !e.target.value.trim();
});
folha.addEventListener('close', respirar);

function irPara(x) {
  const { left, width } = $('.trilho').getBoundingClientRect();
  video().currentTime = Math.max(0, Math.min(1, (x - left) / width)) * duracao(atual());
  if ($('.capa')) $('.capa').hidden = true;
}
document.addEventListener('pointerdown', e => {
  if (e.target.closest('.painel')) rolou = Date.now();
  if (!e.target.closest('.trilho')) return;
  const mover = m => irPara(m.clientX);
  irPara(e.clientX);
  document.addEventListener('pointermove', mover);
  document.addEventListener('pointerup', () => document.removeEventListener('pointermove', mover), { once: true });
});
const PASSOS = { ArrowLeft: -5, ArrowRight: 5 };
document.addEventListener('keydown', e => {
  if (!PASSOS[e.key] || !e.target.closest('.trilho')) return;
  e.preventDefault();
  video().currentTime += PASSOS[e.key];
});

const semHora = d => JSON.stringify({ ...d, lido: '' });
const emUso = () => folha.open || ocupado;
const assistindo = () => Boolean(video()) && !video().paused;
const retrato = (semRede, dados) => JSON.stringify([semRede, dados && semHora(dados)]);
function trocarDados(dados) {
  const p = atual();
  S.dados = dados;
  const agora = p && item(p.id);
  if (!agora) return;
  V.foco = p.id;
  if (agora.visto !== p.visto && mexe(agora)) avisar('Este vídeo mudou. Veja o de agora');
}
async function atualizar() {
  if (document.hidden || emUso() || assistindo()) return;
  const antes = retrato(S.semRede, S.dados);
  const dados = await ler();
  if (!dados || emUso()) return;
  const mudou = antes !== retrato(S.semRede, dados);
  trocarDados(dados);
  if (mudou) pintar();
}
setInterval(atualizar, DE_NOVO);
document.addEventListener('visibilitychange', atualizar);
globalThis.addEventListener('online', atualizar);
globalThis.addEventListener('offline', atualizar);

await reler();
if (S.dados) pintar();
else $('#app').innerHTML = '<p class="carregando">Sem internet. Abra uma vez com internet.</p>';
