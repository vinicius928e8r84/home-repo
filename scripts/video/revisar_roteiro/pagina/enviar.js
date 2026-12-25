var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var ALVO = '#enviar';
var CONFIRMAR_MS = 15000;
var indo = false;
var naFila = false;
var aoConfirmar = null;

function frasesDe(ancora) {
  return ancora.map((p) => R.unidade(p.u).textContent);
}

function notaDoEnvio(nota, i) {
  const ancora = R.notas.ancora(nota);
  const cena = R.cena(R.notas.cenaDaNota(nota));
  return {
    n: i + 1,
    id: nota.id,
    em: nota.em,
    tipo: nota.tipo,
    cena: cena ? cena.id : nota.cena,
    titulo: cena ? cena.en : nota.titulo,
    lingua: nota.pedacos.length ? nota.pedacos[0].u.slice(-2) : null,
    trecho: R.escolha.trecho(nota.pedacos),
    frases: ancora ? frasesDe(ancora) : nota.pedacos.map((p) => p.frase).filter(Boolean),
    texto: nota.texto.trim(),
    pedacos: ancora || nota.pedacos,
    trecho_mudou: !ancora,
  };
}

function linhaDoEnvio(nota) {
  const alvo = nota.trecho ? '"' + nota.trecho + '"' : 'a cena inteira';
  const linhas = [nota.n + '. ' + alvo, '   ' + R.tipo(nota.tipo).nome + (nota.texto ? ': ' + nota.texto : '')];
  const inteira = nota.frases.join(' ');
  if (nota.trecho && inteira && inteira !== nota.trecho) linhas.push('   Na frase: "' + inteira + '"');
  if (nota.trecho_mudou) linhas.push('   A frase mudou no roteiro: ache o que ficou no lugar dela.');
  return linhas.join('\n');
}

function porCena(notas) {
  const grupos = new Map();
  notas.forEach((nota) => grupos.set(nota.titulo, [...(grupos.get(nota.titulo) || []), nota]));
  return [...grupos].map(([titulo, delas]) => '## ' + titulo + '\n\n' + delas.map(linhaDoEnvio).join('\n')).join('\n\n');
}

function montar() {
  const notas = R.notas.todas().map(notaDoEnvio);
  const aprovadas = R.dados.cenas.filter(R.notas.aprovada);
  const pacote = { roteiro: R.dados.arquivo, total: notas.length, aprovadas: aprovadas.map((c) => c.id), notas };
  const resumo = R.dados.item + ': enviado, ' + notas.length + ' notas, ' + aprovadas.length + ' de ' + R.dados.cenas.length + ' cenas aprovadas';
  const aprovou = aprovadas.length ? 'Cenas aprovadas, não mexa nelas: ' + aprovadas.map((c) => c.en).join('; ') + '.' : 'Nenhuma cena aprovada ainda.';
  const texto = ['# Notas do dono · ' + R.dados.arquivo, resumo, aprovou, porCena(notas), '```json\n' + JSON.stringify(pacote) + '\n```'].filter(Boolean).join('\n\n') + '\n';
  return { resumo, texto, pacote };
}

function instrucoes(envio) {
  return 'O dono revisou o roteiro ' + R.dados.arquivo + '. Primeiro guarde: python -m scripts.video revisar-roteiro <caminho de ' + R.dados.arquivo +
    '> --pasta <pasta desta página> --guardar. Depois mande o notas-' + R.dados.nome + '.md ao escritor, que responde a cada número de nota num JSON {"1": "o que fiz"} para o --feitos da rodada seguinte.\n\n' + envio.texto;
}

function aoOuvirOLavish(evento) {
  const recado = evento.data || {};
  if (evento.source !== globalThis.parent || recado.type !== 'lavish:queuedAnchors') return;
  const estava = naFila;
  naFila = (recado.selectors || []).includes(ALVO);
  if (estava && !naFila && aoConfirmar) aoConfirmar(true);
}

function confirmacao() {
  return new Promise((pronto) => {
    aoConfirmar = pronto;
    globalThis.setTimeout(() => pronto(false), CONFIRMAR_MS);
  });
}

async function mandarAoLavish(envio) {
  if (!R.temLavish()) return false;
  const chegou = confirmacao();
  try {
    globalThis.lavish.queuePrompt(instrucoes(envio), {
      tag: 'script-review',
      text: envio.resumo,
      queueKey: 'roteiro-' + R.dados.chave,
      element: R.el('enviar'),
      selector: ALVO,
      data: { roteiro: R.dados.arquivo, notas: envio.pacote.total },
    });
    globalThis.lavish.sendQueuedPrompts();
    return await chegou;
  } catch {
    return false;
  } finally {
    aoConfirmar = null;
  }
}

function marcarIndo(sim) {
  indo = sim;
  R.avisar('pendencia');
}

async function enviar() {
  if (indo) return;
  R.escolha.fechar();
  marcarIndo(true);
  const juntou = await R.guarda.juntar();
  const envio = montar();
  const foto = R.notas.oQueVai();
  const foi = await mandarAoLavish(envio);
  marcarIndo(false);
  R.el('texto-saida').value = envio.texto;
  R.el('saida').hidden = foi;
  if (!foi) return;
  R.notas.marcarEnviado(foto);
  R.lista.recado('Enviado: ' + envio.pacote.total + (envio.pacote.total === 1 ? ' nota.' : ' notas.') + (juntou ? '' : ' Não deu para juntar as de outro aparelho.'));
}

async function copiar() {
  const caixa = R.el('texto-saida');
  try {
    await globalThis.navigator.clipboard.writeText(caixa.value);
  } catch {
    caixa.focus();
    caixa.select();
    if (!doc.execCommand('copy')) return;
  }
  R.el('copiar').textContent = 'Copiado';
}

R.envio = {
  montar,
  indo: () => indo,
  comecar() {
    globalThis.addEventListener('message', aoOuvirOLavish);
    R.el('enviar').addEventListener('click', enviar);
    R.el('copiar').addEventListener('click', copiar);
  },
};
