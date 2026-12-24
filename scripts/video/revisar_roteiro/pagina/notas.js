var R = globalThis.R || (globalThis.R = {});

var estado = { notas: {}, cenas: {}, enviado: 0 };
var ancoras = new Map();
var ultimoEm = 0;

function agora() {
  ultimoEm = Math.max(Date.now(), ultimoEm + 1);
  return ultimoEm;
}

function lembrarDoTempo() {
  const tempos = [...Object.values(estado.notas), ...Object.values(estado.cenas)].map((v) => v.em);
  ultimoEm = Math.max(ultimoEm, estado.enviado, ...tempos);
}

function porEnviar(quemEnviou) {
  for (const grupo of ['notas', 'cenas']) {
    for (const [id, valor] of Object.entries(estado[grupo])) {
      const enviada = (quemEnviou[grupo] || {})[id];
      if (valor.em <= estado.enviado && !(enviada && enviada.em >= valor.em)) estado[grupo][id] = { ...valor, em: agora() };
    }
  }
}

function fotografia() {
  return { notas: { ...estado.notas }, cenas: { ...estado.cenas }, enviado: estado.enviado };
}

function juntarGrupo(meu, outro) {
  let mudou = false;
  for (const [id, valor] of Object.entries(outro || {})) {
    if (meu[id] && meu[id].em >= valor.em) continue;
    meu[id] = valor;
    mudou = true;
  }
  return mudou;
}

function ancoraDe(nota) {
  if (!ancoras.has(nota.id)) ancoras.set(nota.id, R.ancorar(nota));
  return ancoras.get(nota.id);
}

function ordem(nota) {
  const ancora = ancoraDe(nota);
  if (!ancora) return -1;
  if (!ancora.length) return R.dados.cenas.findIndex((c) => c.id === nota.cena) * 1e6;
  const [cena, resto] = [R.cenaDe(ancora[0].u), ancora[0].u.split('/').pop()];
  return R.dados.cenas.findIndex((c) => c.id === cena) * 1e6 + parseInt(resto, 10) * 1e4 + ancora[0].de + 1;
}

function todas() {
  return Object.values(estado.notas).filter((n) => !n.apagada).sort((a, b) => ordem(a) - ordem(b) || a.em - b.em);
}

function mexer(calado) {
  R.guarda.salvar(estado);
  if (!calado) R.avisar('mudou');
}

R.notas = {
  estado: () => estado,
  todas,
  ancora: ancoraDe,
  cenaDaNota(nota) {
    const ancora = ancoraDe(nota);
    return ancora && ancora.length ? R.cenaDe(ancora[0].u) : nota.cena;
  },
  juntar(outro) {
    if (!outro) return false;
    const [meu, dele] = [estado.enviado, outro.enviado || 0];
    const quemEnviou = dele > meu ? outro : fotografia();
    const notas = juntarGrupo(estado.notas, outro.notas);
    const cenas = juntarGrupo(estado.cenas, outro.cenas);
    estado.enviado = Math.max(meu, dele);
    lembrarDoTempo();
    porEnviar(quemEnviou);
    return notas || cenas || dele > meu;
  },
  criar(tipo, pedacos, cena, texto) {
    const em = agora();
    const nota = { id: 'n' + em.toString(36) + Math.random().toString(36).slice(2, 6), tipo, texto: texto || '', pedacos, cena, titulo: R.cena(cena).en, em };
    estado.notas[nota.id] = nota;
    mexer();
    return nota;
  },
  escrever(id, texto) {
    const nota = estado.notas[id];
    if (!nota || nota.texto === texto) return;
    estado.notas[id] = { ...nota, texto, em: agora() };
    mexer(true);
    R.avisar('pendencia');
  },
  apagar(id) {
    estado.notas[id] = { ...estado.notas[id], apagada: true, em: agora() };
    mexer();
  },
  voltar(id) {
    const { apagada, ...nota } = estado.notas[id];
    estado.notas[id] = { ...nota, em: agora() };
    mexer();
  },
  aprovada(cena) {
    const marca = estado.cenas[cena.id];
    return marca ? marca.ok && marca.sha === cena.sha : R.dados.aprovadas.includes(cena.id);
  },
  mudouAprovada(cena) {
    const marca = estado.cenas[cena.id];
    return Boolean(marca && marca.ok && marca.sha !== cena.sha);
  },
  aprovar(cena, ok) {
    estado.cenas[cena.id] = { ok, sha: cena.sha, em: agora() };
    mexer();
  },
  pendente() {
    const mexidas = [...Object.values(estado.notas), ...Object.values(estado.cenas)];
    return mexidas.some((v) => v.em > estado.enviado && !(v.apagada && !estado.enviado));
  },
  oQueVai: () => ({ ...fotografia(), enviado: agora() }),
  marcarEnviado(foto) {
    R.notas.juntar(foto);
    mexer();
  },
};
