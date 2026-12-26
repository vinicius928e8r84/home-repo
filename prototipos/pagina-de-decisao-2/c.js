let trava = 0;
let primeiro = null;
let recados = {};
let adiadas = [];
let naTela = '';

const atual = () => {
  const f = faltam().sort((x, y) => adiadas.indexOf(x.id) - adiadas.indexOf(y.id));
  return f.find((i) => i.id === primeiro) || f[0];
};
const respondidas = () => ITENS.filter((i) => Fila.dados.respostas[i.id]).sort((x, y) => Fila.dados.respostas[x.id].em - Fila.dados.respostas[y.id].em);

const balao = (html, extra = '') => `<div class="dele ${extra}">${html}</div>`;
const FALAS = {
  pergunta: (i) => balao(`<b>${i.pergunta}</b><small>${i.porque}</small>`),
  versao: (i) => FALAS.pergunta(i),
  pagina: (i) => `<button class="dele folha" data-acao="ler"><b>${i.titulo}</b><small>${i.frase}</small><span>Ler a página</span></button>`,
  video: (i) => htmlVideo().replace('class="filme"', 'class="filme dele"') + balao(`<b>${i.pergunta}</b>`),
  post: (i) => balao(`<p>${i.post}</p>`) + balao(`<b>${i.pergunta}</b>`),
};

function fala(i) {
  const recado = recados[i.id];
  const resto = recado ? `<div class="meu">${seguro(recado)}</div>` + balao(`Anotei. ${i.pergunta.split(' ')[0]} com esse recado?`) : '';
  return FALAS[i.tipo](i) + resto;
}
function resposta(i) {
  const r = Fila.dados.respostas[i.id];
  const s = situacao(i);
  const texto = r.valor === 'recado' ? r.recado : r.rotulo;
  return `<div class="meu">${seguro(texto)}</div><div class="marca ${s.fase}" role="status">${s.fase === 'guardado' ? '✓' : '✓✓'} <span>${s.texto}</span>${s.desfaz ? `<button data-acao="desfazer" data-item="${i.id}">Desfazer</button>` : ''}</div>${i.tipo === 'post' && r.valor === 'recado' ? balao('Não postei. Volto com o texto mudado.') : ''}`;
}
const antiga = (i) => (['video', 'post'].includes(i.tipo) ? balao(`<b>${i.pergunta}</b>`) : fala(i)) + resposta(i);

function desenhar() {
  const i = atual();
  const caixa = $('#papo > div');
  const passado = respondidas().map(antiga).join('');
  const chave = (i ? i.id + (recados[i.id] || '') : 'fim') + passado + (i ? '' : porChegar());
  if (chave === naTela) return;
  naTela = chave;
  const antes = caixa.dataset.item;
  const fim = porChegar() ? 'Deixe aberto até chegar tudo.' : 'Era só isso. Pode fechar.';
  const mudou = antes !== (i ? i.id : 'fim');
  if (!mudou && $('video', caixa)) return atualizarMarcas();
  caixa.innerHTML = `${passado ? `<div class="passado">${passado}</div>` : ''}<p class="conta">${i ? (faltam().length === 1 ? 'Última' : 'Faltam ' + faltam().length) : ''}</p><div class="${mudou ? 'nova' : ''}" style="display:grid;gap:4px;justify-items:start">${i ? fala(i) : balao(`<b>${fim}</b>`)}</div>`;
  caixa.dataset.item = i ? i.id : 'fim';
  if (mudou) { trava = Date.now() + 350; $('#papo').scrollTop = 1e6; }
  desenharPe(i);
}
function atualizarMarcas() {
  const marcas = document.querySelectorAll('.marca');
  respondidas().forEach((i, n) => {
    const novo = document.createElement('div');
    novo.innerHTML = resposta(i);
    marcas[n].replaceWith($('.marca', novo));
  });
}
function desenharPe(i) {
  $('#pe').style.visibility = i ? '' : 'hidden';
  if (!i) return;
  $('#rapidas').innerHTML = `<button class="forte ${i.sai ? 'sai' : ''}" data-acao="sim">${i.sim}</button><button class="fraco" data-acao="nao">${i.nao}</button>`;
}

function responder(i, valor, rotulo, recado) {
  primeiro = null;
  Fila.responder(i.id, valor, rotulo, recado);
}
function crescer(campo) {
  campo.style.height = '';
  campo.style.height = Math.min(120, campo.scrollHeight + 3) + 'px';
}
function mandarTexto() {
  const texto = $('#campo').value.trim();
  const i = atual();
  if (!texto || !i) return;
  $('#campo').value = '';
  crescer($('#campo'));
  $('form').className = '';
  if (i.tipo !== 'versao') return responder(i, 'recado', 'Recado', texto);
  recados[i.id] = texto;
  Fila.por({ id: novoId(), acao: 'recado', item: i.id, recado: texto });
  $('#papo').scrollTop = 1e6;
}
function ler(i) {
  const d = document.createElement('dialog');
  d.className = 'sala';
  d.innerHTML = `<section><h1>${i.titulo}</h1><p>${i.frase}</p>${htmlPagina(i)}</section><button class="forte">Voltar e responder</button>`;
  document.body.append(d);
  d.showModal();
  $('.forte', d).onclick = () => d.close();
  d.addEventListener('close', () => d.remove());
}

const ACOES = {
  sim: (i) => responder(i, 'sim', i.sim, recados[i.id]),
  nao: (i) => responder(i, 'nao', i.nao, recados[i.id]),
  ler: () => ler(ITENS.find((i) => i.tipo === 'pagina')),
  tocar: (i, b) => tocar(b),
  desfazer: (i, b) => { primeiro = b.dataset.item; delete recados[primeiro]; Fila.desfazer(primeiro); },
};
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-acao]');
  if (!b || Date.now() < trava) return;
  ACOES[b.dataset.acao](atual(), b);
});
$('form').addEventListener('submit', (e) => { e.preventDefault(); mandarTexto(); });
$('#campo').addEventListener('input', (e) => { $('form').className = e.target.value.trim() ? 'cheio' : ''; crescer(e.target); });
$('#campo').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); mandarTexto(); } });
window.visualViewport?.addEventListener('resize', () => {
  document.body.style.setProperty('--alto', visualViewport.height + 'px');
  $('#papo').scrollTop = 1e6;
});

Fila.ouvintes.push(desenhar);
Fila.abrir();
faixa();
desenhar();
trazerVideo();
