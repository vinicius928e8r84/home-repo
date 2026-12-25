const CENAS = ['oi', 'como', 'videos', 'seguir'];
const SEGUNDOS_POR_CENA = 7;

const PALAVRAS = {
  reach: { traducao: 'chegar a', frase: 'A gente deve chegar ao porto antes de escurecer.' },
  harbor: { traducao: 'porto', frase: 'A gente deve chegar ao porto antes de escurecer.' },
  before: { traducao: 'antes de', frase: 'A gente deve chegar ao porto antes de escurecer.' },
  dark: { traducao: 'escuro, o anoitecer', frase: 'A gente deve chegar ao porto antes de escurecer.' },
};
const FRASE = ['We should ', 'reach', ' the ', 'harbor', ' ', 'before', ' ', 'dark', '.'];

const VIDEOS = [
  { titulo: 'Do episódio ao cartão', resumo: 'Uma cena de série vira um cartão, do começo ao fim.' },
  { titulo: 'Qual palavra escolher', resumo: 'A frase tem três palavras novas. Qual delas vai para o cartão?' },
  { titulo: 'Frases de um livro de papel', resumo: 'Marque a página, tire uma foto e guarde as frases.' },
];

const um = seletor => document.querySelector(seletor);
const todos = seletor => [...document.querySelectorAll(seletor)];
const estado = { cena: 'oi', palavra: null, verso: false, relogio: null };

function criar(tag, texto, classe) {
  const elemento = document.createElement(tag);
  elemento.textContent = texto;
  if (classe) elemento.className = classe;
  return elemento;
}

function mostrarCena(cena) {
  estado.cena = cena;
  document.body.dataset.cena = cena;
  um('#aviso').hidden = true;
  for (const nome of CENAS) um(`#cena-${nome}`).hidden = nome !== cena;
  for (const botao of todos('.tempo [data-ir]')) {
    const posicao = CENAS.indexOf(botao.dataset.ir) - CENAS.indexOf(cena);
    botao.classList.toggle('passou', posicao < 0);
    if (posicao === 0) botao.setAttribute('aria-current', 'step');
    else botao.removeAttribute('aria-current');
  }
}

function irPara(cena) {
  history.replaceState(null, '', `#${cena}`);
  mostrarCena(cena);
}

function parar() {
  clearInterval(estado.relogio);
  estado.relogio = null;
  document.body.classList.remove('tocando');
  um('#tocar').setAttribute('aria-label', 'Tocar');
  um('#tocar path').setAttribute('d', 'M7 4 L20 12 L7 20 Z');
}

function avancar() {
  const proxima = CENAS[CENAS.indexOf(estado.cena) + 1];
  if (!proxima) return parar();
  return irPara(proxima);
}

function tocar() {
  if (estado.cena === CENAS.at(-1)) irPara(CENAS[0]);
  estado.relogio = setInterval(avancar, SEGUNDOS_POR_CENA * 1000);
  document.body.classList.add('tocando');
  um('#tocar').setAttribute('aria-label', 'Pausar');
  um('#tocar path').setAttribute('d', 'M6 4 H10 V20 H6 Z M14 4 H18 V20 H14 Z');
}

function ladoDaFrente() {
  const frase = criar('span', '', 'frase');
  frase.lang = 'en';
  frase.append(...FRASE.map(parte => (parte === estado.palavra ? criar('mark', parte) : parte)));
  return [criar('span', 'Frente', 'lado'), frase, criar('span', 'Virar o cartão', 'virar')];
}

function ladoDoVerso() {
  const { traducao, frase } = PALAVRAS[estado.palavra];
  const par = criar('span', '', 'frase');
  const palavra = criar('mark', estado.palavra);
  palavra.lang = 'en';
  par.append(palavra, ` ${traducao}`);
  return [criar('span', 'Verso', 'lado'), par, criar('span', frase, 'natural'), criar('span', 'Ver a frente', 'virar')];
}

function desenharCartao() {
  const cartao = um('#cartao');
  cartao.hidden = false;
  cartao.replaceChildren(...(estado.verso ? ladoDoVerso() : ladoDaFrente()));
  cartao.classList.remove('entra');
  void cartao.offsetWidth;
  cartao.classList.add('entra');
  um('#dica').hidden = true;
}

function escolherPalavra(palavra) {
  estado.palavra = palavra;
  estado.verso = false;
  for (const botao of todos('[data-palavra]')) {
    botao.setAttribute('aria-pressed', String(botao.dataset.palavra === palavra));
  }
  desenharCartao();
}

function escolherVideo(indice) {
  todos('#fitas button').forEach((botao, i) => botao.setAttribute('aria-pressed', String(i === indice)));
  um('#resumo').textContent = VIDEOS[indice].resumo;
}

function montarVideos() {
  um('#fitas').append(...VIDEOS.map(({ titulo }, indice) => {
    const item = document.createElement('li');
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.dataset.inventado = '';
    botao.append(criar('span', 'Vídeo de exemplo', 'etiqueta'), criar('strong', titulo));
    botao.addEventListener('click', () => escolherVideo(indice));
    item.append(botao);
    return item;
  }));
  escolherVideo(0);
}

function avisar(destino) {
  const aviso = um('#aviso');
  aviso.textContent = `Protótipo: no site de verdade, este botão abre ${destino}.`;
  aviso.hidden = false;
  clearTimeout(avisar.relogio);
  avisar.relogio = setTimeout(() => { aviso.hidden = true; }, 5000);
}

function aoClicar(evento) {
  const botao = evento.target.closest('button');
  if (!botao) return;
  if (botao.id !== 'tocar') parar();
  if (botao.dataset.ir) irPara(botao.dataset.ir);
  if (botao.dataset.fora) avisar(botao.dataset.fora);
  if (botao.dataset.palavra) escolherPalavra(botao.dataset.palavra);
}

function lerEndereco() {
  const cena = location.hash.slice(1);
  mostrarCena(CENAS.includes(cena) ? cena : 'oi');
}

montarVideos();
lerEndereco();
addEventListener('hashchange', lerEndereco);
document.addEventListener('click', aoClicar);
um('#tocar').addEventListener('click', () => (estado.relogio ? parar() : tocar()));
um('#cartao').addEventListener('click', () => {
  estado.verso = !estado.verso;
  desenharCartao();
});
