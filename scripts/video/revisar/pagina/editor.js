var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var rascunho = null;

function editorAberto() {
  return rascunho !== null;
}

function tipoEscolhido() {
  const marcado = R.el('editor').querySelector('input[name=tipo]:checked');
  return marcado ? marcado.value : 'fix';
}

function marcarTipo(tipo) {
  R.el('editor').querySelectorAll('input[name=tipo]').forEach((radio) => {
    radio.checked = radio.value === tipo;
  });
}

function textoDaCaixa(caixa) {
  if (!caixa) return 'none · drag on the video';
  const pct = (v) => Math.round(v * 100) + '%';
  return 'box at ' + pct(caixa[0]) + ', ' + pct(caixa[1]) + ' · ' + pct(caixa[2]) + ' × ' + pct(caixa[3]);
}

function textoDasPalavras(palavras) {
  if (!palavras) return 'none · click or select words below';
  return '“' + palavras.text + '” ' + R.hora(palavras.start);
}

function mostrarAnexo(id, texto, vazio) {
  const valor = R.el('anexo-' + id);
  valor.textContent = texto;
  valor.title = texto;
  valor.classList.toggle('vazio', vazio);
  R.el('limpar-' + id).hidden = vazio;
}

function mostrarRascunho() {
  const titulo = rascunho.t == null ? 'Note for the whole video' : 'Note at ' + R.hora(rascunho.t) + ' · frame ' + R.quadroDe(rascunho.t);
  R.el('editor-titulo').textContent = titulo + (rascunho.video === 'old' ? ' · old' : '');
  mostrarAnexo('caixa', textoDaCaixa(rascunho.box), !rascunho.box);
  mostrarAnexo('palavras', textoDasPalavras(rascunho.words), !rascunho.words);
  R.fala.marcarNotas(R.notas.todas(), rascunho);
  R.avisar('rascunho', rascunho);
}

function abrirEditor(nota, t) {
  R.player.pausar();
  const agora = t == null ? R.player.agora() : t;
  rascunho = nota ? R.copia(nota) : { id: '', t: Math.round(agora * 1000) / 1000, end: null, kind: 'fix', text: '', box: null, words: null, video: R.player.versao() };
  marcarTipo(rascunho.kind);
  R.el('editor-texto').value = rascunho.text;
  R.el('editor-texto').classList.remove('falta');
  R.el('apagar').hidden = !nota;
  R.el('mover').hidden = !nota;
  R.el('editor').hidden = false;
  mostrarRascunho();
  globalThis.setTimeout(() => R.el('editor-texto').focus(), 0);
}

function levarRascunho() {
  return rascunho ? { ...rascunho, kind: tipoEscolhido(), text: R.el('editor-texto').value.trim() } : null;
}

function fecharEditor() {
  rascunho = null;
  R.el('editor').hidden = true;
  R.fala.marcarNotas(R.notas.todas(), null);
  R.avisar('rascunho', null);
  if (doc.activeElement && doc.activeElement.blur) doc.activeElement.blur();
}

function salvarRascunho() {
  const texto = R.el('editor-texto').value.trim();
  if (!texto) {
    R.el('editor-texto').classList.add('falta');
    R.el('editor-texto').focus();
    return;
  }
  R.notas.por({ ...rascunho, kind: tipoEscolhido(), text: texto });
  fecharEditor();
}

function autoguardar() {
  if (!rascunho) return;
  const texto = R.el('editor-texto').value.trim();
  if (!texto) return;
  rascunho.id = R.notas.por({ ...rascunho, kind: tipoEscolhido(), text: texto }).id;
  R.el('apagar').hidden = false;
  R.el('mover').hidden = false;
}

function apagarRascunho() {
  if (!rascunho || !rascunho.id) return;
  R.notas.tirar(rascunho.id);
  fecharEditor();
  R.avisar('apagada', true);
}

function moverParaAgora() {
  rascunho.t = Math.round(R.player.agora() * 1000) / 1000;
  if (rascunho.end != null && rascunho.end < rascunho.t) rascunho.end = null;
  rascunho.video = R.player.versao();
  mostrarRascunho();
  autoguardar();
}

function porCaixa(caixa) {
  rascunho.box = caixa;
  mostrarRascunho();
  autoguardar();
  R.el('editor-texto').focus();
}

function porPalavras(palavras) {
  rascunho.words = palavras;
  mostrarRascunho();
  autoguardar();
  R.el('editor-texto').focus();
}

function teclaNoTexto(evento) {
  if (evento.key === 'Enter' && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    salvarRascunho();
  } else if (evento.key === 'Escape') {
    evento.preventDefault();
    fecharEditor();
  }
}

function ligarEditor() {
  const editor = R.el('editor');
  editor.addEventListener('submit', (evento) => {
    evento.preventDefault();
    salvarRascunho();
  });
  R.el('editor-texto').addEventListener('keydown', teclaNoTexto);
  R.el('editor-texto').addEventListener('input', () => {
    R.el('editor-texto').classList.remove('falta');
    autoguardar();
  });
  editor.addEventListener('change', (evento) => {
    if (evento.target.name === 'tipo') autoguardar();
  });
  R.el('cancelar').addEventListener('click', fecharEditor);
  R.el('editor-fechar').addEventListener('click', fecharEditor);
  R.el('apagar').addEventListener('click', apagarRascunho);
  R.el('mover').addEventListener('click', moverParaAgora);
  R.el('limpar-caixa').addEventListener('click', () => porCaixa(null));
  R.el('limpar-palavras').addEventListener('click', () => porPalavras(null));
  R.el('nova').addEventListener('click', () => abrirEditor(null));
}

R.editor = {
  ligar: ligarEditor,
  abrir: abrirEditor,
  fechar: fecharEditor,
  aberto: editorAberto,
  rascunho: () => rascunho,
  levar: levarRascunho,
  porCaixa,
  porPalavras,
};
