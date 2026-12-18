var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

function el(id) {
  return doc.getElementById(id);
}

function criar(tag, classe, texto) {
  const no = doc.createElement(tag);
  if (classe) no.className = classe;
  if (texto != null) no.textContent = texto;
  return no;
}

function hora(t) {
  if (t == null) return 'whole video';
  const minutos = Math.floor(t / 60);
  const resto = t - minutos * 60;
  return minutos + ':' + resto.toFixed(2).padStart(5, '0');
}

function horaCurta(t) {
  if (t == null) return 'all';
  const minutos = Math.floor(t / 60);
  return minutos + ':' + String(Math.floor(t - minutos * 60)).padStart(2, '0');
}

function quadroDe(t) {
  return Math.floor(t * R.dados.video.fps + 0.001);
}

function avisar(nome, dado) {
  doc.dispatchEvent(new globalThis.CustomEvent('revisar:' + nome, { detail: dado }));
}

function ouvir(nome, funcao) {
  doc.addEventListener('revisar:' + nome, (evento) => funcao(evento.detail));
}

function limitar(valor, menor, maior) {
  return Math.min(maior, Math.max(menor, valor));
}

function copia(valor) {
  return JSON.parse(JSON.stringify(valor));
}

R.dados = JSON.parse(el('dados').textContent);
R.el = el;
R.criar = criar;
R.hora = hora;
R.horaCurta = horaCurta;
R.quadroDe = quadroDe;
R.avisar = avisar;
R.ouvir = ouvir;
R.limitar = limitar;
R.copia = copia;
R.temLavish = () => Boolean(globalThis.lavish && typeof globalThis.lavish.queuePrompt === 'function');
