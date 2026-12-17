const { navigator, fetch, MediaRecorder, document, setInterval, clearInterval, Blob, URLSearchParams } = globalThis;

export const MINIMO_S = 1.5;

function tipoSuportado() {
  const candidatos = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg', 'audio/mp4'];
  return candidatos.find(t => MediaRecorder.isTypeSupported(t));
}

export class Gravador {
  constructor(aoMudar) {
    this.aoMudar = aoMudar;
    this.gravando = false;
    this.inicio = 0;
    this.fluxo = null;
    this.relogio = null;
  }

  duracao() {
    return this.gravando ? (Date.now() - this.inicio) / 1000 : 0;
  }

  async comecar() {
    this.fluxo = this.fluxo || await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false } });
    this.gravacao = new MediaRecorder(this.fluxo, { mimeType: tipoSuportado() });
    this.pedacos = [];
    this.gravacao.addEventListener('dataavailable', e => this.pedacos.push(e.data));
    this.gravacao.start();
    this.inicio = Date.now();
    this.gravando = true;
    this.relogio = setInterval(() => this.aoMudar(this.duracao()), 200);
  }

  terminar() {
    return new Promise(resolver => {
      this.gravacao.addEventListener('stop', () => {
        clearInterval(this.relogio);
        const segundos = (Date.now() - this.inicio) / 1000;
        resolver({ blob: new Blob(this.pedacos, { type: this.gravacao.mimeType }), segundos });
      }, { once: true });
      this.gravando = false;
      this.gravacao.stop();
    });
  }
}

export async function enviar(blob, contexto) {
  const consulta = new URLSearchParams(contexto).toString();
  const cabecalhos = { 'Content-Type': blob.type || 'audio/webm' };
  const resposta = await fetch(`api/tentativa?${consulta}`, { method: 'POST', headers: cabecalhos, body: blob });
  const corpo = await resposta.json();
  if (!resposta.ok) throw new Error(corpo.erro || 'o servidor recusou a tentativa');
  return corpo;
}

export function pintarResultado(alvo, resposta) {
  alvo.textContent = '';
  const cores = resposta.prosodia || {};
  for (const cor of ['verde', 'amarela', 'vermelha']) {
    const chip = document.createElement('span');
    chip.className = `cor ${cor}`;
    chip.textContent = `${cor} ${cores[cor] || 0}`;
    alvo.append(chip);
  }
  const ouvido = document.createElement('p');
  ouvido.textContent = `A máquina ouviu: ${resposta.ouvido || '(nada)'}`;
  alvo.append(ouvido);
}
