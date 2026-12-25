const { process } = globalThis;
const [casa, telas, roteiro] = process.argv.slice(2);
const guardado = {};
globalThis.localStorage = { getItem: k => guardado[k] ?? null, setItem: (k, v) => { guardado[k] = v; } };
Object.defineProperty(globalThis.navigator, 'onLine', { value: true });
const buscar = globalThis.fetch;
let semRede = false;
globalThis.fetch = (caminho, opcoes) => (semRede ? Promise.reject(new TypeError('sem rede')) : buscar(new URL(caminho, casa), opcoes));
const teste = acao => buscar(new URL(`/teste/${acao}`, casa));

const { S } = await import(`${telas}/nucleo.mjs`);
const envio = await import(`${telas}/envio.mjs`);
const dizer = (...frases) => process.stdout.write(`${JSON.stringify(frases)}\n`);

async function marcar() {
  const { dados } = await envio.sincronizar();
  S.dados = dados;
  const [p] = dados.posts;
  return envio.pedir('agendar', { id: p.id, versao: p.versao, selo: p.selo, dia: '2099-01-01', hora: '12:00', caminho: 'api', ciente: true });
}
const ROTEIROS = {
  async perdida() {
    const r = await marcar();
    dizer('desfez', envio.desistir(r.n), S.dados.posts[0].agenda, Boolean(S.dados.posts[0].tirando));
  },
  async emVoo() {
    const r = await marcar();
    const indo = envio.sincronizar();
    await teste('chegou');
    dizer('desfez', envio.desistir(r.n), S.dados.posts[0].agenda, Boolean(S.dados.posts[0].tirando));
    await teste('solta');
    return indo;
  },
  async semRede() {
    const r = await marcar();
    semRede = true;
    dizer('desfez', envio.desistir(r.n), S.dados.posts[0].agenda, Boolean(S.dados.posts[0].tirando));
    dizer('sem rede', (await envio.sincronizar()).foram);
    semRede = false;
  },
  async jaConfirmado() {
    const r = await marcar();
    await envio.sincronizar();
    dizer('desfez', envio.desistir(r.n));
    await envio.pedir('tirar', { id: S.dados.posts[0].id });
  },
};
const { foram, recusas, dados } = await ROTEIROS[roteiro]() ?? await envio.sincronizar();
dizer('fim', foram, recusas, dados.posts[0].agenda, envio.fila().length);
