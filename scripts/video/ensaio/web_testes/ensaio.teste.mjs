import test, { mock } from 'node:test';
import assert from 'node:assert/strict';

class AudioFalso {
  constructor() {
    this.endereco = '';
    this.partida = 0;
    this.base = 0;
    this.tocando = false;
    this.playbackRate = 1;
    this.ended = false;
    this.maximo = 0;
    this.ouvintes = {};
  }

  set src(valor) {
    this.endereco = valor;
    queueMicrotask(() => this.ouvintes.loadedmetadata && this.ouvintes.loadedmetadata());
  }

  getAttribute() {
    return this.endereco;
  }

  addEventListener(nome, funcao) {
    this.ouvintes[nome] = funcao;
  }

  set currentTime(valor) {
    this.base = valor;
    this.partida = Date.now();
  }

  get currentTime() {
    if (!this.tocando) return this.base;
    const atual = this.base + ((Date.now() - this.partida) / 1000) * this.playbackRate;
    this.maximo = Math.max(this.maximo, atual);
    return atual;
  }

  async play() {
    this.base = this.currentTime;
    this.partida = Date.now();
    this.tocando = true;
  }

  pause() {
    this.base = this.currentTime;
    this.tocando = false;
  }
}

mock.timers.enable({ apis: ['setTimeout', 'Date'] });
globalThis.Audio = AudioFalso;
const { Player } = await import('../web/player.mjs');
const { segmentos, contextoDoRegistro } = await import('../web/fatias.mjs');
const { EXERCICIOS } = await import('../web/exercicios.mjs');

const folga = () => new Promise(resolver => setImmediate(resolver));

async function passar(ms) {
  for (let gasto = 0; gasto < ms; gasto += 5) {
    mock.timers.tick(5);
    await folga();
  }
}
const fatia = (t, a, b) => ({ t, a, b, ligada: false });

function dadosDeTresFalas() {
  const frases = [fatia('um', 0.1, 1.0), fatia('dois', 1.2, 2.4), fatia('tres', 2.6, 3.5)];
  const jeito = nome => ({
    audio: `c1-p1-${nome}.mp3`,
    frases: frases.map((f, i) => ({
      texto: f.t, mapa: { forte: [f.t] }, frase: f, palavras: [fatia(f.t, f.a, f.a + 0.4)], tres: [], blocos: [], fortes: [fatia(f.t, f.a, f.a + 0.4)],
      indice: i,
    })),
  });
  return { jeitos: ['neutra', 'enfatica', 'emotiva'], trechos: [{ id: 'c1-p1', cena: 1, jeitos: { neutra: jeito('neutra'), enfatica: jeito('enfatica'), emotiva: jeito('emotiva') } }] };
}

test('numa cena de três falas toca só a do meio', async () => {
  const dados = dadosDeTresFalas();
  const sel = { trecho: 'c1-p1', frase: 1, unidade: 'frase', indice: 0, jeito: 'neutra' };
  const sequencia = segmentos(dados, sel);
  assert.equal(sequencia.length, 1);
  assert.deepEqual([sequencia[0].a, sequencia[0].b, sequencia[0].rotulo], [1.2, 2.4, 'dois']);
  const player = new Player();
  await player.iniciar(sequencia, { laco: false, velocidade: 2 });
  await passar(1000);
  assert.equal(player.estado.tocando, false);
  assert.ok(player.audio.maximo >= 2.4 - 0.02 && player.audio.maximo <= 2.4 + 0.06, `parou em ${player.audio.maximo}`);
  assert.deepEqual(player.estado.toques.map(t => t.rotulo), ['dois', 'dois']);
  assert.ok(player.estado.toques.every(t => (t.inicio === undefined || t.inicio === 1.2)));
});

test('uma palavra repete em laço até parar', async () => {
  const dados = dadosDeTresFalas();
  const sequencia = segmentos(dados, { trecho: 'c1-p1', frase: 0, unidade: 'palavra', indice: 0, jeito: 'neutra' });
  const player = new Player();
  await player.iniciar(sequencia, { laco: true, velocidade: 4 });
  await passar(1500);
  assert.ok(player.estado.voltas >= 3, `voltas ${player.estado.voltas}`);
  assert.ok(player.audio.maximo <= 0.5 + 0.06);
  player.parar();
  const voltas = player.estado.voltas;
  await passar(300);
  assert.equal(player.estado.voltas, voltas);
});

test('a velocidade muda o tempo de cada volta', async () => {
  const dados = dadosDeTresFalas();
  const sequencia = segmentos(dados, { trecho: 'c1-p1', frase: 1, unidade: 'frase', indice: 0, jeito: 'neutra' });
  const medir = async velocidade => {
    const player = new Player();
    const inicio = Date.now();
    await player.iniciar(sequencia, { laco: false, velocidade });
    while (player.estado.tocando && Date.now() - inicio < 10000) await passar(5);
    return Date.now() - inicio;
  };
  const lento = await medir(2);
  const rapido = await medir(4);
  assert.ok(lento > rapido * 1.5, `${lento} vs ${rapido}`);
});

test('a mesma frase em três jeitos toca três áudios diferentes', () => {
  const sequencia = segmentos(dadosDeTresFalas(), { trecho: 'c1-p1', frase: 1, unidade: 'tres jeitos', indice: 0, jeito: 'neutra' });
  assert.deepEqual(sequencia.map(s => s.url), ['audio/c1-p1-neutra.mp3', 'audio/c1-p1-enfatica.mp3', 'audio/c1-p1-emotiva.mp3']);
  assert.deepEqual(sequencia.map(s => s.rotulo.split(':')[0]), ['neutra', 'enfatica', 'emotiva']);
});

test('palavras fortes tocam só as fatias fortes da frase', () => {
  const sequencia = segmentos(dadosDeTresFalas(), { trecho: 'c1-p1', frase: 2, unidade: 'palavras fortes', indice: 0, jeito: 'enfatica' });
  assert.equal(sequencia.length, 1);
  assert.equal(sequencia[0].url, 'audio/c1-p1-enfatica.mp3');
});

test('a tentativa vira contexto de registro com unidade, padrão e jeito', () => {
  const sel = { exercicio: 'B', padrao: 'sentence stress', trecho: 'c1-p1', frase: 1, unidade: 'tres jeitos', indice: 0, jeito: 'emotiva' };
  const contexto = contextoDoRegistro(sel, {});
  assert.equal(contexto.unidade, 'frase');
  assert.equal(contexto.padrao, 'sentence stress');
  assert.equal(contexto.jeito, 'emotiva');
  assert.equal(contexto.frase, 2);
});

test('os exercícios A a F existem e o D avisa que a frase modelo toca no fone', () => {
  assert.deepEqual(EXERCICIOS.map(e => e.id), ['A', 'B', 'C', 'D', 'E', 'F']);
  assert.match(EXERCICIOS.find(e => e.id === 'D').texto, /fone/);
});
