"use strict";

(() => {
  const doc = globalThis.document;
  const { envio, notas, recibo } = globalThis;
  const alvo = (id) => doc.getElementById(id);
  const LIGADO = "decisoes-anotando";
  const RASCUNHO = "decisoes-nota-aberta";
  const ARRASTO_PX = 10;
  const MARGEM_PX = 8;
  const LIVRES = "[data-livre], .cv-casa, #folha, #nota, .ferramentas, .abas";
  const gancho = { decisao: () => "", mudou: () => {}, dizer: () => {}, falhar: () => {} };
  const dedo = { x: 0, y: 0, juntos: 0, arrastou: false };
  let ligado = false;
  let aberta = null;
  let fotos = null;

  function pintar(quantas) {
    const botao = alvo("anotar");
    botao.setAttribute("aria-pressed", String(ligado));
    botao.textContent = ligado ? "Anotando" + (quantas ? " · " + quantas : "") : "Anotar";
    doc.documentElement.classList.toggle("anotando", ligado);
  }

  function ligar(sim) {
    if (!sim) fechar();
    ligado = sim;
    envio.guardado(LIGADO, sim ? "1" : "");
    gancho.mudou();
  }

  function posicionar() {
    if (!aberta) return;
    const caixa = alvo("nota");
    const vista = globalThis.visualViewport;
    const [largo, alto] = [caixa.offsetWidth, caixa.offsetHeight];
    const direita = Math.min(vista.width, doc.body.getBoundingClientRect().right - parseFloat(globalThis.getComputedStyle(doc.body).paddingRight) + MARGEM_PX);
    const { x, y } = aberta.lugar || { x: direita / 2, y: vista.height / 3 };
    const abaixo = y + 24;
    const cabe = abaixo + alto + MARGEM_PX <= vista.offsetTop + vista.height;
    const topo = cabe ? abaixo : y - 24 - alto;
    const limite = vista.offsetTop + vista.height - alto - MARGEM_PX;
    caixa.style.left = Math.max(MARGEM_PX, Math.min(direita - largo - MARGEM_PX, x - largo / 2)) + "px";
    caixa.style.top = Math.max(vista.offsetTop + MARGEM_PX, Math.min(limite, topo)) + "px";
  }

  const quantas = () => (fotos ? fotos.ids().length + fotos.pendentes() : 0);

  function mudouFoto() {
    if (!aberta?.pronta) return;
    posicionar();
    if (quantas() || envio.guardado(RASCUNHO)) guardarRascunho();
  }

  async function montarFotos(nota) {
    nota.chave = nota.pendente?.chave || "nota-" + (nota.evento || envio.novoEvento());
    if (!globalThis.Anexo) return;
    const minha = aberta;
    fotos = globalThis.Anexo.montar({ campo: alvo("nota-texto"), onde: alvo("nota-imagens"), solta: alvo("nota"), chave: nota.chave, mudou: mudouFoto });
    if (!nota.pendente) await fotos.carregar(nota.imagens || []);
    minha.pronta = true;
    if (aberta === minha) posicionar();
  }

  function mexeuNasFotos({ nota, pronta }) {
    if (!pronta) return false;
    if (nota.pendente) return Boolean(quantas() || nota.quantas);
    return fotos.pendentes() > 0 || fotos.ids().join() !== (nota.imagens || []).join();
  }

  function abrir(nota, numero, lugar) {
    const anterior = largar();
    aberta = { nota, lugar, antes: nota.pendente?.recusada ? "" : nota.texto || "" };
    const campo = alvo("nota-texto");
    campo.value = nota.texto || "";
    alvo("nota-onde").textContent = (numero ? "Nota " + numero + ": " : "Nota em: ") + [nota.elemento, nota.opcao].filter(Boolean).join(" ");
    alvo("nota-recibo").replaceChildren(...(nota.pendente ? [recibo.naoSaiu(nota.pendente)] : nota.passos ? [recibo.passos(nota.passos, true)] : []));
    alvo("nota-apagar").hidden = !nota.evento;
    alvo("nota").hidden = false;
    montarFotos(nota);
    posicionar();
    campo.focus({ preventScroll: true });
    guardar(anterior);
  }

  function guardarRascunho() {
    envio.guardado(RASCUNHO, JSON.stringify({ ...corpoDa(aberta.nota), texto: alvo("nota-texto").value, chave: aberta.nota.chave, quantas: quantas() }));
  }

  function corpoDa(nota) {
    const { id, elemento, opcao, trecho, x, y } = nota;
    const perdida = nota.pendente?.recusada && !nota.passos && !nota.velho;
    if (perdida || !nota.evento) Object.assign(nota, { velho: nota.evento, evento: envio.novoEvento() });
    return { id, evento: nota.evento, elemento, opcao, trecho, x, y };
  }

  function esconder() {
    fotos?.soltar();
    fotos = null;
    aberta = null;
    alvo("nota").hidden = true;
  }

  function largar() {
    if (!aberta) return null;
    const { nota, antes } = aberta;
    const mexeu = mexeuNasFotos(aberta);
    const tem = aberta.pronta ? quantas() : nota.quantas || 0;
    const texto = alvo("nota-texto").value.trim();
    esconder();
    alvo("nota-texto").blur();
    return (texto || tem) && (texto !== antes || mexeu) ? [{ ...corpoDa(nota), texto }, nota.velho, { chave: nota.chave, quantas: tem }] : null;
  }

  function guardar(anterior) {
    if (anterior) salvar(...anterior);
  }

  function fechar() {
    if (!aberta) return;
    const anterior = largar();
    guardar(anterior);
    if (!anterior) gancho.mudou();
    envio.guardado(RASCUNHO, "");
  }

  async function salvar(corpo, velho, comFotos) {
    if (velho) envio.tirar(velho);
    const indo = envio.enviar({ ...comFotos, tipo: "nota", caminho: "/api/anotar", corpo });
    gancho.mudou();
    const volta = await indo;
    if (volta.ok) gancho.dizer("Nota salva ✓");
    else if (volta.guardou) gancho.dizer("Nota NÃO enviada");
    else gancho.falhar("Nota NÃO enviada: " + volta.motivo + ". Copie daqui: " + corpo.texto);
    await gancho.mudou(true);
  }

  async function apagar() {
    const { nota } = aberta;
    esconder();
    envio.guardado(RASCUNHO, "");
    if (nota.velho) envio.tirar(nota.velho);
    const indo = envio.enviar({ tipo: "apagar", caminho: "/api/apagar-nota", corpo: { id: nota.id, evento: nota.evento } });
    gancho.mudou();
    const volta = await indo;
    gancho.dizer(volta.ok ? "Nota apagada ✓" : "Ainda NÃO apaguei a nota");
    await gancho.mudou(true);
  }

  function medirDedo(evento) {
    if (evento.type === "pointerdown") {
      dedo.juntos = evento.isPrimary ? 1 : dedo.juntos + 1;
      if (evento.isPrimary) Object.assign(dedo, { x: evento.clientX, y: evento.clientY, arrastou: false });
    }
    if (dedo.juntos > 1 || Math.hypot(evento.clientX - dedo.x, evento.clientY - dedo.y) > ARRASTO_PX) dedo.arrastou = true;
  }

  function capturar(evento) {
    if (!(ligado || aberta) || evento.target.closest(LIVRES)) return;
    evento.preventDefault();
    if (evento.type !== "click") return;
    evento.stopPropagation();
    if (!evento.detail || !dedo.arrastou) anotarEm(evento);
  }

  function anotarEm(evento) {
    const id = ligado && gancho.decisao(evento.target);
    if (id) abrir({ id, ...notas.ondeTocou(evento) }, 0, { x: evento.clientX, y: evento.clientY });
    else fechar();
  }

  function recuperar() {
    const solta = JSON.parse(envio.guardado(RASCUNHO) || "null");
    envio.guardado(RASCUNHO, "");
    if (!solta) return;
    const { chave, quantas: tem, texto, ...corpo } = solta;
    if (texto.trim() || tem) salvar({ ...corpo, texto: texto.trim() }, "", { chave, quantas: tem });
  }

  function comecar(ganchos) {
    Object.assign(gancho, ganchos);
    ligado = envio.guardado(LIGADO) === "1";
    recuperar();
  }

  function teclarNaNota(evento) {
    if (evento.key === "Escape") ligar(false);
    else if (evento.key === "Enter" && (evento.ctrlKey || evento.metaKey)) fechar();
    else return;
    evento.preventDefault();
    evento.stopPropagation();
  }

  for (const tipo of ["pointerdown", "pointermove"]) doc.addEventListener(tipo, medirDedo, true);
  for (const tipo of ["pointerdown", "mousedown", "click"]) doc.addEventListener(tipo, capturar, true);
  alvo("anotar").addEventListener("click", () => ligar(!ligado));
  alvo("nota-texto").addEventListener("input", guardarRascunho);
  alvo("nota-texto").addEventListener("keydown", teclarNaNota);
  alvo("nota-pronto").addEventListener("click", fechar);
  alvo("nota-apagar").addEventListener("click", apagar);
  for (const tipo of ["resize", "scroll"]) globalThis.visualViewport.addEventListener(tipo, posicionar);
  globalThis.anotador = { comecar, ligar, pintar, abrir, fechar, ligado: () => ligado, aberta: () => Boolean(aberta) };
})();
