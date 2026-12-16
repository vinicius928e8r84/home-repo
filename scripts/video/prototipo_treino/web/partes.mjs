export const SETA = { sobe: '↗', desce: '↘', plano: '→' };
export const NOTA = ['bom', 'perto', 'longe'];
const ENTIDADES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };

export const classes = mapa => Object.keys(mapa).filter(nome => mapa[nome]).join(' ');
export const esc = texto => String(texto ?? '').replace(/[&<>"]/g, c => ENTIDADES[c]);
export const virgula = (valor, casas = 1) => valor.toFixed(casas).replace('.', ',');
export const sinal = valor => (valor > 0 ? '+' : valor < 0 ? '−' : '') + virgula(Math.abs(valor));

export function relogio(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function suave(pontos) {
  if (pontos.length < 2) return '';
  const p = i => pontos[Math.min(Math.max(i, 0), pontos.length - 1)];
  let d = `M${p(0)[0].toFixed(1)} ${p(0)[1].toFixed(1)}`;
  for (let i = 0; i < pontos.length - 1; i += 1) {
    const [a, b, c, e] = [p(i - 1), p(i), p(i + 1), p(i + 2)];
    const c1 = [b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6];
    const c2 = [c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6];
    d += ` C${c1[0].toFixed(1)} ${c1[1].toFixed(1)} ${c2[0].toFixed(1)} ${c2[1].toFixed(1)} ${c[0].toFixed(1)} ${c[1].toFixed(1)}`;
  }
  return d;
}

export function movimento(palavra) {
  if (!palavra || !palavra.tom_ini_hz || !palavra.tom_fim_hz) return null;
  return 12 * Math.log2(palavra.tom_fim_hz / palavra.tom_ini_hz);
}

export function limites(curvas, folga = 2, minimo = 10) {
  const valores = curvas.flat().filter(v => v != null);
  if (!valores.length) return [-minimo / 2, minimo / 2];
  let [baixo, alto] = [Math.min(...valores) - folga, Math.max(...valores) + folga];
  const falta = minimo - (alto - baixo);
  if (falta > 0) [baixo, alto] = [baixo - falta / 2, alto + falta / 2];
  return [baixo, alto];
}

const SALTO_S = 0.12;
const BORDA_S = 0.15;

export function trilho(palavras, caixas) {
  const ancoras = [];
  palavras.forEach(({ i, inicio, fim }) => {
    if (inicio == null || !caixas[i] || (ancoras.length && inicio < ancoras.at(-1)[0])) return;
    ancoras.push([inicio, caixas[i].x], [Math.max(fim, inicio + 0.01), caixas[i].x + caixas[i].w]);
  });
  return t => {
    if (ancoras.length < 2 || t < ancoras[0][0] - BORDA_S || t > ancoras.at(-1)[0] + BORDA_S) return null;
    const achado = ancoras.findIndex(a => a[0] >= t);
    const k = achado < 0 ? ancoras.length - 1 : Math.max(1, achado);
    const [a, b] = [ancoras[k - 1], ancoras[k]];
    const x = a[1] + ((t - a[0]) / (b[0] - a[0] || 1)) * (b[1] - a[1]);
    return Math.min(ancoras.at(-1)[1] + 12, Math.max(ancoras[0][1] - 12, x));
  };
}

export function melodia(pontos, x, y) {
  const linhas = [[]];
  let antes = null;
  for (const [t, st] of pontos) {
    const px = x(t);
    if (px === null) continue;
    if (antes !== null && t - antes > SALTO_S) linhas.push([]);
    linhas.at(-1).push([px, y(st)]);
    antes = t;
  }
  return linhas.filter(l => l.length > 2).map(l => suave(l.filter((_, i) => i % 2 === 0 || i === l.length - 1)));
}

export function ajustarLinha(linha, maximo, minimo) {
  linha.style.fontSize = `${maximo}px`;
  const sobra = linha.clientWidth / linha.scrollWidth;
  if (sobra < 1) linha.style.fontSize = `${Math.max(minimo, Math.floor(maximo * sobra * 10) / 10)}px`;
}

export function palavraNoTempo(tocando, frase, t) {
  if (t == null || !tocando) return null;
  if (tocando.quem === 'modelo') {
    for (let i = tocando.de; i < tocando.ate; i += 1) if (t < frase.cortes[i + 1]) return i;
    return tocando.ate - 1;
  }
  const ditas = tocando.tentativa.palavras;
  const k = ditas.findIndex(p => p.inicio != null && t >= p.inicio - 0.03 && t < p.fim + 0.03);
  return k < 0 ? null : tocando.de + k;
}

function pronuncia(tentativa) {
  const estados = tentativa.palavras.map(p => p.estado);
  const claras = estados.filter(e => e === 'clara').length;
  const erradas = estados.filter(e => e === 'trocada' || e === 'faltou').length;
  return { claras, total: estados.length, nota: erradas ? 2 : claras < estados.length ? 1 : 0 };
}

function valores(lado) {
  if (!lado) return {};
  const c = lado.contorno;
  return {
    contorno: c && `${c.dito} ${SETA[c.dito]}`,
    forte: lado.forte && `${lado.forte.ok} de ${lado.forte.de}`,
    pausas: lado.pausas && `${Math.round(lado.pausas.no_lugar)} de ${lado.pausas.n}`,
    ppm: lado.ppm != null && `${lado.ppm}`,
    tom_faixa_st: lado.tom_faixa_st != null && virgula(lado.tom_faixa_st),
  };
}

function como({ limiares, escuta }) {
  const { forte: f, pausas: p, contorno: c, faixa_de_tom: t, ritmo: r } = limiares;
  return {
    contorno: `Tom do começo ao fim da última palavra, medido no Praat. Conta como subida ou descida quando muda ${virgula(c.mudanca_do_fim_st)} semitom ou mais.`,
    forte: `Forte é a palavra com o tom ${virgula(f.altura_acima_da_linha_st)} semitom acima das vizinhas e, junto, mais energia (${virgula(f.energia_acima_db)} dB) ou mais duração (${virgula(f.duracao_acima_vezes)}×).`,
    pausas: `Silêncio de ${virgula(p.entre_blocos_s, 2)} s ou mais entre duas palavras, nos pontos em que a voz modelo respira.`,
    ppm: `Palavras por minuto, da primeira à última palavra ouvida. Faixa boa no repo: ${r.verde_ppm[0]} a ${r.verde_ppm[1]}.`,
    tom_faixa_st: `Do tom mais grave ao mais agudo entre as palavras, em semitons (Praat). Abaixo de ${virgula(t.amarela_st)} soa monótono; de ${virgula(t.verde_st)} para cima, vivo.`,
    pronuncia: `O Whisper ${escuta.modelo} ouve a gravação sem saber o texto. Clara é a palavra que ele ouviu igual, com certeza de ${Math.round(escuta.certeza_minima * 100)}% ou mais. Trocada ou faltando deixa vermelho; pouca certeza, amarelo.`,
    melodia: 'Correlação entre o tom médio de cada palavra, você e modelo. Vai de −1 (oposto) a 1 (mesmo desenho).',
  };
}

const NOMES = [
  ['contorno', 'Fim da frase', ''], ['forte', 'Palavras fortes', ''], ['pausas', 'Pausas', 'no lugar'],
  ['ppm', 'Velocidade', 'palavras/min'], ['tom_faixa_st', 'Variação do tom', 'semitons'],
];

function pontas(curvas) {
  const medidos = curvas.flat().filter(v => v != null);
  return medidos.length > 1 ? medidos.at(-1) - medidos[0] : null;
}

function duracao(palavras) {
  const comTempo = palavras.filter(p => p && p.inicio != null);
  return comTempo.length ? comTempo.at(-1).fim - comTempo[0].inicio : null;
}

function doTrecho(frase, tentativa, faixa) {
  const modelo = frase.palavras.slice(faixa.de, faixa.ate);
  const voce = tentativa ? tentativa.palavras : [];
  const [dm, dv] = [duracao(modelo), duracao(voce)];
  const [mm, mv] = [pontas(modelo.map(p => p.curva)), pontas(voce.map(p => p.curva ?? []))];
  return [
    {
      chave: 'duracao', nome: 'Duração do trecho', unidade: 'segundos', voce: dv && virgula(dv, 2), modelo: dm && virgula(dm, 2), nota: null,
      como: 'Do começo da primeira palavra ao fim da última. Em você, pelos tempos do Whisper; no modelo, pelas marcas da própria voz.',
    },
    {
      chave: 'movimento', nome: 'Movimento do tom', unidade: 'semitons', voce: mv != null && sinal(mv), modelo: mm != null && sinal(mm), nota: null,
      como: 'Diferença de tom entre o primeiro e o último ponto medido do trecho (Praat). Negativo desce, positivo sobe.',
    },
  ];
}

export function leitura(frase, tentativa, dados, faixa) {
  const textos = como(dados);
  const voce = valores(tentativa?.voce);
  const modelo = valores(tentativa ? tentativa.modelo : frase.medidas);
  const notas = tentativa?.voce?.pontos_por_medida ?? {};
  const linhas = NOMES.map(([chave, nome, unidade]) => ({
    chave, nome, unidade, voce: voce[chave] || null, modelo: modelo[chave] || null, nota: notas[chave] ?? null, como: textos[chave],
  }));
  const trecho = faixa.ate - faixa.de < frase.palavras.length;
  if (trecho) linhas.splice(linhas.findIndex(l => l.chave === 'ppm'), 1, ...doTrecho(frase, tentativa, faixa));
  if (tentativa) linhas.push(...daEscuta(tentativa, textos));
  return linhas.filter(l => l.voce || l.modelo);
}

function daEscuta(tentativa, textos) {
  const p = pronuncia(tentativa);
  const s = tentativa.semelhanca;
  return [
    { chave: 'pronuncia', nome: 'Pronúncia', unidade: 'claras', voce: `${p.claras} de ${p.total}`, modelo: null, nota: p.nota, como: textos.pronuncia },
    { chave: 'melodia', nome: 'Melodia', unidade: s ? `em ${s.n} palavras` : '', voce: s ? virgula(s.r, 2) : null, modelo: null, nota: null, como: textos.melodia },
  ];
}

export function palavrasParaVer(frase, tentativa, faixa) {
  return frase.palavras.map((modelo, i) => {
    const dentro = i >= faixa.de && i < faixa.ate;
    const voce = tentativa && dentro ? tentativa.palavras[i - tentativa.de] ?? null : null;
    return {
      i, t: modelo.t, modelo, voce, dentro, forte: frase.fortes.includes(i), pausa: frase.pausas.includes(i),
      pausaSua: Boolean(tentativa && tentativa.pausas.includes(i)), estado: voce ? voce.estado : '',
    };
  });
}

const ROTULOS = {
  faltou: () => 'faltou',
  fraca: p => `${Math.round(p.voce.certeza * 100)}%`,
  trocada: p => `“${p.voce.dito}”`,
};

export const rotulo = p => ROTULOS[p.estado]?.(p) ?? '';

export function situacao(ctx, textos) {
  if (ctx.estado.gravando) return textos.gravando;
  if (ctx.pendente) return textos.medindo(ctx.pendente.costuma ? Math.round(ctx.pendente.costuma) : null);
  const aviso = ctx.estado.aviso || ctx.tentativa?.aviso;
  if (aviso) return esc(aviso);
  return ctx.inteira ? textos.livre : textos.trecho;
}
