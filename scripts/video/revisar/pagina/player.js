var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var VELOCIDADES = [1, 1.25, 1.5, 1.75, 2];
var versaoAtual = 'new';
var velocidade = 1;

function videoDe(versao) {
  return R.el(versao === 'old' ? 'video-old' : 'video-new');
}

function videoAtivo() {
  return videoDe(versaoAtual);
}

function tempoAgora() {
  return videoAtivo().currentTime || 0;
}

function duracaoDoVideo() {
  return R.dados.video.duracao;
}

function cenaEm(t) {
  const cenas = R.dados.cenas;
  let achada = cenas[0] || null;
  cenas.forEach((cena) => {
    if (cena.t <= t + 0.001) achada = cena;
  });
  return achada;
}

function mostrarTempo() {
  const t = tempoAgora();
  R.el('tempo').textContent = R.hora(t);
  R.el('quadro').textContent = 'frame ' + R.quadroDe(t) + ' / ' + R.dados.video.quadros;
  const cena = cenaEm(t);
  R.el('cena').textContent = cena ? [cena.n, cena.nome].filter(Boolean).join(' · ') : '';
  R.el('tocar').textContent = videoAtivo().paused ? '▶' : '❚❚';
  R.avisar('tempo', t);
}

function aCadaQuadro() {
  mostrarTempo();
  if (!videoAtivo().paused) globalThis.requestAnimationFrame(aCadaQuadro);
}

function irPara(t) {
  videoAtivo().currentTime = R.limitar(t, 0, duracaoDoVideo());
  mostrarTempo();
}

function pausar() {
  if (!videoAtivo().paused) videoAtivo().pause();
}

function tocarOuPausar() {
  const video = videoAtivo();
  if (video.paused) video.play().catch(() => mostrarAviso('The browser did not start the video. Click the video once, then press Space.'));
  else video.pause();
}

function andarQuadros(n) {
  pausar();
  const fps = R.dados.video.fps;
  irPara((R.quadroDe(tempoAgora()) + n + 0.5) / fps);
}

function mostrarAviso(texto) {
  const aviso = R.el('aviso');
  aviso.textContent = texto;
  aviso.hidden = !texto;
}

function marcarVersao() {
  R.el('selo-versao').hidden = versaoAtual !== 'old';
  R.el('video-new').hidden = versaoAtual === 'old';
  R.el('video-old').hidden = versaoAtual !== 'old';
  R.el('video-new').muted = versaoAtual === 'old';
  R.el('video-old').muted = versaoAtual !== 'old';
  doc.querySelectorAll('[data-versao]').forEach((botao) => {
    botao.classList.toggle('ativa', botao.dataset.versao === versaoAtual);
  });
}

function trocarVersao(pedida) {
  if (!R.dados.antes) return;
  const nova = pedida || (versaoAtual === 'new' ? 'old' : 'new');
  if (nova === versaoAtual) return;
  const t = tempoAgora();
  const tocando = !videoAtivo().paused;
  pausar();
  versaoAtual = nova;
  marcarVersao();
  videoAtivo().currentTime = t;
  if (tocando) tocarOuPausar();
  mostrarTempo();
  R.avisar('versao', versaoAtual);
}

function porVelocidade(valor) {
  velocidade = VELOCIDADES.includes(valor) ? valor : 1;
  ['video-new', 'video-old'].forEach((id) => {
    const video = R.el(id);
    video.preservesPitch = true;
    video.defaultPlaybackRate = velocidade;
    video.playbackRate = velocidade;
  });
  R.el('velocidade').textContent = velocidade + 'x';
  R.el('velocidades').querySelectorAll('button').forEach((botao) => {
    botao.classList.toggle('ativa', Number(botao.dataset.velocidade) === velocidade);
  });
}

function escolherVelocidade(valor) {
  porVelocidade(valor);
  R.guarda.guardarVelocidade(velocidade);
}

function mudarVelocidade(passo) {
  escolherVelocidade(VELOCIDADES[R.limitar(VELOCIDADES.indexOf(velocidade) + passo, 0, VELOCIDADES.length - 1)]);
}

function ligarVelocidade() {
  const opcoes = R.el('velocidades');
  VELOCIDADES.forEach((valor) => {
    const botao = R.criar('button', 'btn btn-sm btn-ghost', valor + 'x');
    botao.type = 'button';
    botao.dataset.velocidade = String(valor);
    botao.addEventListener('click', () => {
      escolherVelocidade(valor);
      opcoes.hidden = true;
      botao.blur();
    });
    opcoes.appendChild(botao);
  });
  R.el('velocidade').addEventListener('click', () => {
    opcoes.hidden = !opcoes.hidden;
    R.el('velocidade').blur();
  });
  porVelocidade(1);
}

function ligarVideo(video) {
  video.addEventListener('play', () => {
    mostrarAviso('');
    globalThis.requestAnimationFrame(aCadaQuadro);
  });
  ['pause', 'seeked', 'loadedmetadata', 'timeupdate', 'ended'].forEach((nome) => video.addEventListener(nome, mostrarTempo));
  video.addEventListener('error', () => mostrarAviso('The video did not load (' + video.getAttribute('src') + '). Run the revisar command again.'));
}

function ligarPlayer() {
  R.el('tela').style.setProperty('--proporcao', String(R.dados.video.largura / R.dados.video.altura));
  R.el('video-new').src = R.dados.video.src;
  ligarVideo(R.el('video-new'));
  if (R.dados.antes) {
    R.el('video-old').src = R.dados.antes.src;
    ligarVideo(R.el('video-old'));
    R.el('versoes').hidden = false;
    R.el('versoes').title = 'Old: ' + R.dados.antes.arquivo + ' · same time';
    doc.querySelectorAll('[data-versao]').forEach((botao) => {
      botao.addEventListener('click', () => {
        trocarVersao(botao.dataset.versao);
        botao.blur();
      });
    });
  }
  R.el('tocar').addEventListener('click', () => {
    tocarOuPausar();
    R.el('tocar').blur();
  });
  ligarVelocidade();
  marcarVersao();
  mostrarTempo();
}

R.player = {
  ligar: ligarPlayer,
  agora: tempoAgora,
  ir: irPara,
  pausar,
  tocarOuPausar,
  andarQuadros,
  trocar: trocarVersao,
  avisar: mostrarAviso,
  tocando: () => !videoAtivo().paused,
  velocidade: () => velocidade,
  porVelocidade,
  escolherVelocidade,
  mudarVelocidade,
  versao: () => versaoAtual,
  duracao: duracaoDoVideo,
  cenaEm,
};
