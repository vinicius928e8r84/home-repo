import { Player } from './player.mjs';
import { Gravador, MINIMO_S, enviar, pintarResultado } from './gravador.mjs';
import { segmentos, contextoDoRegistro, termosDoDia, acharTermo, trechoDe } from './fatias.mjs';
import { EXERCICIOS, POR_ID, PADROES } from './exercicios.mjs';
import { el, botao, cartaoDaFrase } from './painel.mjs';

const { document, fetch } = globalThis;
const $ = id => document.getElementById(id);
const player = new Player();
const app = { dados: null, sel: null, gravador: null, tentativas: 0 };

globalThis.ensaio = { player, app };

function tocar() {
  const laco = $('laco').checked;
  return player.iniciar(segmentos(app.dados, app.sel), { laco, velocidade: Number($('velocidade').value) });
}

function escolher(unidade, indice, frase) {
  Object.assign(app.sel, { unidade, indice, frase });
  desenhar();
  return tocar();
}

function mudarExercicio(id) {
  const e = POR_ID[id];
  Object.assign(app.sel, { exercicio: id, padrao: e.padrao, unidade: e.unidade, indice: 0, frase: 0, variante: id === 'D' ? 'cena-inteira' : '' });
  if (id === 'E') app.sel.trecho = app.dados.trechos[0].id;
  player.parar();
  desenhar();
}

function desenharAbertura() {
  const { ordem } = app.dados;
  const texto = ordem.sem_historico
    ? 'Ainda não há erros no registro: a ordem é a do roteiro.'
    : `Comece por: ${ordem.padroes.slice(0, 2).map(p => `${p.padrao} (${p.erros})`).join(', ')}. Palavras mais erradas: ${ordem.palavras.slice(0, 5).map(p => p.palavra).join(', ') || 'nenhuma'}.`;
  $('abertura').textContent = texto;
}

function desenharTrechos() {
  const caixa = $('trechos');
  caixa.textContent = '';
  for (const id of app.dados.ordem.trechos) {
    const pontos = app.dados.ordem.pontos[id];
    const rotulo = pontos ? `${id} · ${pontos} erro(s)` : id;
    caixa.append(botao(rotulo, () => { app.sel.trecho = id; app.sel.frase = 0; desenhar(); }, id === app.sel.trecho ? 'ativa' : ''));
  }
}

function palcoDosTermos() {
  const caixa = el('div', { className: 'linha' });
  for (const termo of termosDoDia(app.dados)) {
    const lugar = acharTermo(app.dados, termo);
    if (lugar) caixa.append(botao(termo, () => { Object.assign(app.sel, lugar); desenhar(); tocar(); }));
  }
  return caixa;
}

function cartoes() {
  const trecho = trechoDe(app.dados, app.sel.trecho);
  const frases = trecho.jeitos[app.sel.jeito].frases;
  const contexto = { sel: app.sel, escolher };
  const lista = app.sel.exercicio === 'E' ? frases.slice(0, 1) : frases;
  return lista.map((f, i) => cartaoDaFrase(f, i, contexto));
}

function palcoDaCena() {
  const atual = trechoDe(app.dados, app.sel.trecho);
  const pontos = app.dados.trechos.filter(t => t.cena === atual.cena);
  const alvo = el('div');
  const marcado = el('input', { type: 'checkbox', checked: app.sel.variante === 'ponto-a-ponto', onchange: e => { app.sel.variante = e.target.checked ? 'ponto-a-ponto' : 'cena-inteira'; desenhar(); } });
  alvo.append(el('label', {}, [marcado, ' Ponto a ponto (frase modelo no fone)']));
  for (const p of pontos) {
    const texto = p.jeitos.neutra.frases.map(f => f.texto).join(' ');
    const ouvir = botao('Ouvir no fone', () => { Object.assign(app.sel, { trecho: p.id, unidade: 'paragrafo', frase: 0 }); player.iniciar(segmentos(app.dados, app.sel), { laco: false, velocidade: Number($('velocidade').value) }); });
    alvo.append(el('p', { textContent: `${p.id}: ${texto}` }, app.sel.variante === 'ponto-a-ponto' ? [ouvir] : []));
  }
  return alvo;
}

function palco() {
  const id = app.sel.exercicio;
  const cabeca = el('p', { textContent: POR_ID[id].texto });
  if (id === 'F') return [cabeca];
  if (id === 'C') return [cabeca, el('p', { textContent: trechoDe(app.dados, app.sel.trecho).ideia || '' })];
  if (id === 'D') return [cabeca, palcoDaCena()];
  return [cabeca, ...(id === 'A' ? [palcoDosTermos()] : []), ...cartoes()];
}

function desenhar() {
  $('exercicios').replaceChildren(...EXERCICIOS.map(e => botao(`${e.id} ${e.nome}`, () => mudarExercicio(e.id), e.id === app.sel.exercicio ? 'ativa' : '')));
  desenharAbertura();
  desenharTrechos();
  $('palco').replaceChildren(...palco());
  desenharGravador();
}

function alvoDaGravacao() {
  const { sel } = app;
  if (sel.exercicio === 'F') return contextoDoRegistro({ ...sel, unidade: 'paragrafo' }, { trecho: '', frase: '' });
  if (sel.exercicio === 'D' && sel.variante === 'cena-inteira') {
    const cena = trechoDe(app.dados, sel.trecho).cena;
    const ids = app.dados.trechos.filter(t => t.cena === cena).map(t => t.id).join(',');
    return contextoDoRegistro({ ...sel, unidade: 'paragrafo' }, { trecho: ids, frase: '', cena });
  }
  if (['C', 'D'].includes(sel.exercicio)) return contextoDoRegistro({ ...sel, unidade: 'paragrafo' }, { frase: '' });
  return contextoDoRegistro(sel, {});
}

async function alternarGravacao() {
  const estado = $('estado-gravacao');
  if (!app.gravador.gravando) {
    player.parar();
    await app.gravador.comecar();
    estado.textContent = 'gravando…';
    return;
  }
  const { blob, segundos } = await app.gravador.terminar();
  if (segundos < MINIMO_S) {
    estado.textContent = `curto demais (${segundos.toFixed(1)} s): mínimo ${MINIMO_S} s`;
    return;
  }
  estado.textContent = 'ouvindo…';
  try {
    pintarResultado($('resultado'), await enviar(blob, alvoDaGravacao()));
    app.tentativas += 1;
    estado.textContent = `tentativa ${app.tentativas} registrada`;
  } catch (erro) {
    estado.textContent = `não registrou: ${erro.message}`;
  }
}

function desenharGravador() {
  const seletor = el('select', { id: 'padrao', onchange: e => { app.sel.padrao = e.target.value; } }, PADROES.map(p => el('option', { value: p, textContent: p, selected: p === app.sel.padrao })));
  const gravar = botao('Gravar / parar', alternarGravacao);
  const caixa = el('div', { className: 'linha' }, [el('span', { textContent: 'Padrão treinado' }), seletor, gravar, el('span', { id: 'estado-gravacao' })]);
  $('gravador').replaceChildren(caixa, el('div', { id: 'resultado' }));
}

function ligarControles() {
  $('jeito').replaceChildren(...app.dados.jeitos.map(j => el('option', { value: j, textContent: j })));
  $('jeito').onchange = e => { app.sel.jeito = e.target.value; desenhar(); };
  $('velocidade').oninput = e => {
    $('velocidade-valor').textContent = `${Number(e.target.value).toFixed(2).replace('.', ',')}x`;
    player.ajustar({ velocidade: Number(e.target.value) });
  };
  $('laco').onchange = e => player.ajustar({ laco: e.target.checked });
  $('parar').onclick = () => player.parar();
}

async function iniciar() {
  const resposta = await fetch('api/ensaio');
  if (!resposta.ok) {
    document.body.innerHTML = await resposta.text();
    return;
  }
  app.dados = await resposta.json();
  app.gravador = new Gravador(segundos => { $('estado-gravacao').textContent = `gravando… ${segundos.toFixed(0)} s`; });
  app.sel = { trecho: app.dados.ordem.trechos[0], frase: 0, unidade: 'frase', indice: 0, jeito: 'neutra', exercicio: 'B', padrao: 'sentence stress', variante: '' };
  ligarControles();
  mudarExercicio('B');
  
}

iniciar();
