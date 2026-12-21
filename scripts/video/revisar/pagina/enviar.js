var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var TIPOS_DO_ENVIO = ['fix', 'taste', 'praise'];

function caixaDoEnvio(caixa) {
  return caixa ? { x: caixa[0], y: caixa[1], w: caixa[2], h: caixa[3] } : null;
}

function arquivoDoEnvio(nota) {
  return nota.video === 'old' && R.dados.antes ? R.dados.antes.arquivo : R.dados.arquivo;
}

function notaDoEnvio(nota, numero) {
  return {
    n: numero,
    time: nota.t,
    end: nota.end,
    frame: nota.t == null ? null : R.quadroDe(nota.t),
    kind: nota.kind,
    text: nota.text,
    box: caixaDoEnvio(nota.box),
    words: nota.words,
    video: arquivoDoEnvio(nota),
    from: nota.de || null,
    was: nota.antes == null ? null : nota.antes,
    source: nota.ia ? 'IA' : null,
    type: nota.tipo || null,
    origin: nota.origem || null,
  };
}

function horaDoEnvio(nota) {
  if (nota.time == null) return 'whole video';
  const fim = nota.end != null ? '–' + R.hora(nota.end) : '';
  return R.hora(nota.time) + fim + ' (frame ' + nota.frame + ')';
}

function linhaDoEnvio(nota) {
  const extras = [];
  if (nota.box) extras.push('spot x ' + nota.box.x + ', y ' + nota.box.y + ', w ' + nota.box.w + ', h ' + nota.box.h);
  if (nota.words) extras.push('words “' + nota.words.text + '” (' + R.hora(nota.words.start) + '–' + R.hora(nota.words.end) + ')');
  if (nota.video !== R.dados.arquivo) extras.push('on ' + nota.video);
  if (nota.from) extras.push('carried from ' + nota.from + (nota.was == null ? '' : ' (was ' + R.hora(nota.was) + ' there)') + ', kept as still wrong');
  if (nota.source) extras.push('IA note, confirmed by the owner');
  const topo = nota.n + '. ' + horaDoEnvio(nota) + ' · ' + nota.kind.toUpperCase() + ' · ' + nota.text;
  return extras.length ? topo + '\n   ' + extras.join(' · ') : topo;
}

function contagemDoEnvio(notas) {
  return TIPOS_DO_ENVIO.map((tipo) => notas.filter((n) => n.kind === tipo).length + ' ' + tipo).join(', ');
}

function montarEnvio() {
  const notas = R.notas.contam().map((nota, i) => notaDoEnvio(nota, i + 1));
  const pacote = { video: R.dados.arquivo, old: R.dados.antes ? R.dados.antes.arquivo : null, fps: R.dados.video.fps, notes: notas };
  const resumo = R.dados.item + ': sent (' + notas.length + ' notes: ' + contagemDoEnvio(notas) + ')';
  const markdown = ['# Review notes · ' + R.dados.arquivo, '', ...notas.map(linhaDoEnvio)].join('\n');
  const texto = resumo + '\n\n' + markdown + '\n\n```json\n' + JSON.stringify(pacote, null, 1) + '\n```\n';
  return { resumo, texto, pacote };
}

function pedidoDoEnvio(envio) {
  return 'The owner reviewed ' + R.dados.arquivo + ' and sent ' + envio.pacote.notes.length +
    ' notes. Each note has the time, frame, kind (fix, taste, praise), an optional spot on the frame (fractions of width and height) and optional words. ' +
    'First save them: python -m scripts.video revisar ' + R.dados.arquivo + ' --guardar. Then act on every note and account for every note number before reporting.\n\n' + envio.texto;
}

function mandarAoLavish(envio) {
  if (!R.temLavish()) return false;
  try {
    globalThis.lavish.queuePrompt(pedidoDoEnvio(envio), {
      tag: 'video-review',
      text: envio.resumo,
      queueKey: 'revisar-' + R.dados.nome,
      element: R.el('enviar'),
      data: { video: envio.pacote.video, notes: envio.pacote.notes.length },
    });
    globalThis.lavish.sendQueuedPrompts();
    return true;
  } catch {
    return false;
  }
}

function enviarNotas() {
  const envio = montarEnvio();
  const foi = mandarAoLavish(envio);
  R.el('texto-saida').value = envio.texto;
  R.el('saida').hidden = false;
  const estado = R.el('estado-envio');
  estado.textContent = foi ? 'Sent to the agent: ' + envio.pacote.notes.length + ' notes. The same text is below.' : 'Lavish is not connected here. Copy the text below and paste it to the agent.';
  estado.classList.toggle('ok', foi);
  R.avisar('enviado', foi);
}

async function copiarTexto() {
  const caixa = R.el('texto-saida');
  try {
    await globalThis.navigator.clipboard.writeText(caixa.value);
    R.el('copiar').textContent = 'Copied';
  } catch {
    caixa.focus();
    caixa.select();
    R.el('copiar').textContent = doc.execCommand('copy') ? 'Copied' : 'Select and copy';
  }
  globalThis.setTimeout(() => { R.el('copiar').textContent = 'Copy text'; }, 2000);
}

function ligarEnvio() {
  R.el('enviar').addEventListener('click', enviarNotas);
  R.el('copiar').addEventListener('click', copiarTexto);
}

R.envio = { ligar: ligarEnvio, montar: montarEnvio };
