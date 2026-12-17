const { Audio, setTimeout, clearTimeout } = globalThis;

const PASSO_MS = 15;
const FOLGA_S = 0.005;
const PAUSA_ENTRE_MS = 250;

export class Player {
  constructor() {
    this.audio = new Audio();
    this.audio.preservesPitch = true;
    this.estado = { sequencia: [], indice: 0, voltas: 0, laco: false, velocidade: 1, tocando: false, toques: [] };
    this.relogio = null;
    this.espera = null;
  }

  limpar() {
    clearTimeout(this.relogio);
    clearTimeout(this.espera);
    this.relogio = null;
    this.espera = null;
  }

  parar() {
    this.limpar();
    this.audio.pause();
    this.estado.tocando = false;
  }

  carregar(url) {
    if (this.audio.getAttribute('src') === url) return Promise.resolve();
    return new Promise(resolver => {
      this.audio.addEventListener('loadedmetadata', () => resolver(), { once: true });
      this.audio.src = url;
    });
  }

  esperar(indice) {
    this.limpar();
    this.espera = setTimeout(() => this.tocar(indice), PAUSA_ENTRE_MS / this.estado.velocidade);
  }

  avancar() {
    const { estado } = this;
    estado.toques.push({ rotulo: estado.sequencia[estado.indice].rotulo, fim: this.audio.currentTime, volta: estado.voltas });
    this.audio.pause();
    const proximo = estado.indice + 1;
    if (proximo < estado.sequencia.length) return this.esperar(proximo);
    estado.voltas += 1;
    return estado.laco ? this.esperar(0) : this.parar();
  }

  vigiar() {
    const segmento = this.estado.sequencia[this.estado.indice];
    const faltam = segmento.b - this.audio.currentTime;
    if (faltam <= FOLGA_S || this.audio.ended) {
      this.limpar();
      this.avancar();
      return;
    }
    const espera = Math.min(PASSO_MS, Math.max(1, (faltam / this.estado.velocidade) * 1000));
    this.relogio = setTimeout(() => this.vigiar(), espera);
  }

  async tocar(indice) {
    const { estado, audio } = this;
    const segmento = estado.sequencia[indice];
    estado.indice = indice;
    await this.carregar(segmento.url);
    audio.currentTime = segmento.a;
    audio.playbackRate = estado.velocidade;
    estado.toques.push({ rotulo: segmento.rotulo, inicio: segmento.a, volta: estado.voltas });
    await audio.play();
    this.limpar();
    this.vigiar();
  }

  iniciar(sequencia, opcoes) {
    this.parar();
    Object.assign(this.estado, { sequencia, indice: 0, voltas: 0, toques: [], tocando: true }, opcoes);
    return this.tocar(0);
  }

  ajustar(opcoes) {
    Object.assign(this.estado, opcoes);
    this.audio.playbackRate = this.estado.velocidade;
  }
}
