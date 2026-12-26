const { process } = globalThis;
const [casa, telas, roteiro] = process.argv.slice(2);
const RESPIRO = 450;
const espera = ms => new Promise(r => setTimeout(r, ms));

const guardado = {};
globalThis.localStorage = { getItem: k => guardado[k] ?? null, setItem: (k, v) => { guardado[k] = v; } };
const buscar = globalThis.fetch;
let indo = 0;
globalThis.fetch = async (caminho, opcoes) => {
  indo++;
  try { return await buscar(new URL(caminho, casa), opcoes); } finally { indo--; }
};
const teste = acao => buscar(new URL(`/teste/${acao}`, casa));

const ouvintes = {};
const ouvir = (nome, f) => { (ouvintes[nome] ??= []).push(f); };
const disparar = (nome, e) => { for (const f of ouvintes[nome] ?? []) f(e); };
function peca() {
  return {
    innerHTML: '', className: '', hidden: true, open: false, inert: false, dataset: {},
    addEventListener() {}, prepend() {}, contains: () => false,
    showModal() { this.open = true; }, close() { this.open = false; },
  };
}
const pecas = { '#app': peca(), '#folha': peca(), '#aviso': peca() };
globalThis.document = {
  hidden: false, body: peca(), addEventListener: ouvir, querySelector: s => pecas[s] ?? null, querySelectorAll: () => [],
};
Object.assign(globalThis, { addEventListener: ouvir, matchMedia: () => ({ matches: false }), location: { search: '' } });
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true } });

async function calmo() {
  await espera(RESPIRO);
  while (indo || pecas['#app'].inert) await espera(RESPIRO);
}
const visivel = () => [pecas['#folha'].open && pecas['#folha'], !pecas['#aviso'].hidden && pecas['#aviso'], pecas['#app']].filter(Boolean).map(x => x.innerHTML).join('');
const semMarca = html => html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
const texto = () => semMarca(visivel());
const ordem = () => semMarca(/<h1.*<\/h1>/s.exec(pecas['#app'].innerHTML)[0]);
const notas = () => Object.values(JSON.parse(guardado['um-por-vez:notas'] ?? '{}')).flat().map(n => n.texto);
const dizer = (...frases) => process.stdout.write(`${JSON.stringify(frases)}\n`);

function achar(acao, id) {
  const botoes = [...visivel().matchAll(/<button[^>]*>/g)].map(([b]) => b).filter(b => b.includes(`data-a="${acao}"`));
  const botao = botoes.find(b => !id || b.includes(`data-id="${id}"`));
  if (!botao) throw new Error(`sem o botão ${acao}: ${texto()}`);
  return Object.fromEntries([...botao.matchAll(/data-([a-z]+)="([^"]*)"/g)].map(([, nome, valor]) => [nome, valor]));
}
const toque = dataset => {
  const alvo = { dataset, disabled: false, classList: { contains: () => false } };
  return { target: { closest: s => (s === '[data-a]' ? alvo : null) }, timeStamp: performance.now(), stopImmediatePropagation() {}, preventDefault() {} };
};
async function tocar(acao, id) {
  await calmo();
  disparar('click', toque(achar(acao, id)));
  await calmo();
}
async function escrever(frase) {
  disparar('submit', { target: { id: 'escrever', dataset: { id: 'a' }, querySelector: () => ({ value: frase }) }, preventDefault() {} });
  await calmo();
}
async function anotar(frase) {
  await tocar('anotar');
  await escrever(frase);
}
async function reler() {
  disparar('visibilitychange');
  await calmo();
}
async function abrirO(id) {
  await tocar('lista');
  await tocar('focar', id);
}
function outraAba(id, frase) {
  const chave = 'um-por-vez:notas';
  const nota = { chave: 'geral', alvo: 'geral', trecho: '', texto: frase, versao: 1, uid: `outra-${id}` };
  guardado[chave] = JSON.stringify({ ...JSON.parse(guardado[chave] ?? '{}'), [id]: [nota] });
  disparar('storage', { key: chave });
}

const ROTEIROS = {
  async comVideo() {
    await calmo();
    dizer('mesa', visivel());
    guardado['um-por-vez:abertos'] = JSON.stringify({ a: 'https://x.com/intent/post' });
    for (const acao of ['caminhos', 'editar', 'passos']) {
      disparar('click', toque({ a: acao, id: 'a' }));
      await calmo();
      dizer(acao, pecas['#folha'].innerHTML);
    }
    pecas['#folha'].open = false;
    await tocar('lista');
    dizer('lista', texto());
  },
  async apagar() {
    await anotar('primeira');
    await teste('versao');
    await reler();
    await tocar('anotar');
    if (!pecas['#folha'].open) await tocar('anotar');
    await escrever('segunda');
    dizer('antes', notas());
    await tocar('anotar');
    await tocar('apagarNota');
    dizer('apagou', notas());
    await tocar('desfazer');
    dizer('desfez', notas().sort());
  },
  async duasAbas() {
    await anotar('desta aba');
    outraAba('b', 'da outra aba');
    await tocar('anotar');
    await escrever('mais uma daqui');
    dizer('guardou', notas().sort());
    await tocar('mandarNotas', 'a');
    dizer('mandou', notas());
  },
  async outraAbaMandou() {
    await anotar('desta aba');
    guardado['um-por-vez:notas'] = '{}';
    disparar('click', toque(achar('mandarNotas', 'a')));
    await espera(RESPIRO * 2);
    dizer('livre', pecas['#app'].inert, texto().includes('Mandar 1 nota'));
  },
  async marcadoComNota() {
    await tocar('marcar', 'a');
    await abrirO('a');
    await tocar('tirar', 'a');
    await abrirO('a');
    await anotar('não publica assim');
    dizer('fora', ordem());
    await tocar('desfazer');
    dizer('voltou', ordem());
    await tocar('lista');
    dizer('lista', texto());
  },
  async ultimaTela() {
    await tocar('marcar', 'a');
    dizer('ligada', texto());
    outraAba('a', 'nota esquecida');
    dizer('com nota', texto());
    await teste('para');
    await reler();
    dizer('parada', texto());
    await tocar('lista');
    dizer('lista', texto());
  },
};
await import(`${telas}/app.mjs`);
await ROTEIROS[roteiro]();
process.exit(0);
