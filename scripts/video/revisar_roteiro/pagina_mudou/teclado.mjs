const FOLGA_MS = 400;
const CAMPO = "textarea";
const raiz = globalThis.document.documentElement;
let relogio = 0;

const estreito = () => globalThis.innerWidth < 1000;

function subir() {
  const grupo = globalThis.document.activeElement?.closest?.("[data-escrever]");
  if (!grupo || !estreito()) return;
  const v = globalThis.visualViewport;
  globalThis.scrollBy(0, grupo.getBoundingClientRect().top - (v?.offsetTop || 0) - 12);
}

export function soltar() {
  clearTimeout(relogio);
  raiz.classList.remove("escrevendo");
}

export function vigiar() {
  globalThis.document.addEventListener("focusin", (e) => {
    if (!e.target.matches(CAMPO) || !estreito()) return;
    clearTimeout(relogio);
    raiz.classList.add("escrevendo");
    subir();
  });
  globalThis.document.addEventListener("focusout", (e) => {
    if (!e.target.matches(CAMPO)) return;
    clearTimeout(relogio);
    relogio = setTimeout(soltar, FOLGA_MS);
  });
  globalThis.visualViewport?.addEventListener("resize", subir);
}
