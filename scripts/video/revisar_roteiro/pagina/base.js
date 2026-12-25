var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

R.dados = JSON.parse(doc.getElementById('dados').textContent);
R.el = (id) => doc.getElementById(id);
R.TIPOS = [
  { id: 'ia', nome: 'Soa a IA' },
  { id: 'diria', nome: 'Eu diria assim', escreve: true },
  { id: 'cortar', nome: 'Cortar' },
  { id: 'nao-entendi', nome: 'Não entendi' },
  { id: 'nota', nome: 'Nota', escreve: true },
];

R.criar = function criar(tag, classe, texto) {
  const no = doc.createElement(tag);
  if (classe) no.className = classe;
  if (texto != null) no.textContent = texto;
  return no;
};

R.botao = function botao(classe, texto, aoClicar) {
  const no = R.criar('button', classe, texto);
  no.type = 'button';
  no.addEventListener('click', aoClicar);
  return no;
};

R.avisar = (nome, dado) => doc.dispatchEvent(new globalThis.CustomEvent('roteiro:' + nome, { detail: dado }));
R.ouvir = (nome, funcao) => doc.addEventListener('roteiro:' + nome, (evento) => funcao(evento.detail));
R.tipo = (id) => R.TIPOS.find((t) => t.id === id) || R.TIPOS[R.TIPOS.length - 1];
R.cena = (id) => R.dados.cenas.find((c) => c.id === id) || null;
R.estreita = () => globalThis.matchMedia('(max-width: 859px)').matches;
R.temLavish = () => Boolean(globalThis.lavish && typeof globalThis.lavish.queuePrompt === 'function');

R.tempo = function tempo(segundos) {
  return Math.floor(segundos / 60) + ':' + String(segundos % 60).padStart(2, '0');
};
