const PUBLICADOS = [
  {
    tipo: 'video', titulo: 'Do episódio ao cartão', legenda: 'We should reach the harbor before dark.',
    texto: 'Uma cena de série vira um cartão, do começo ao fim.',
  },
  {
    tipo: 'post', titulo: 'Uma frase com uma palavra nova já rende um cartão. Com três, eu escolho uma.',
    texto: 'Aqui entra o resto do post, com a imagem ou o vídeo curto que saiu junto.',
  },
  {
    tipo: 'video', titulo: 'Qual palavra escolher', legenda: 'He barely noticed the crooked sign.',
    texto: 'A frase tem três palavras novas. Qual delas vai para o cartão?',
  },
  {
    tipo: 'post', titulo: 'Hoje mexi na tela em que você escolhe a palavra.',
    texto: 'Aqui entra o antes e o depois da tela, em duas imagens.',
  },
  {
    tipo: 'video', titulo: 'Frases de um livro de papel', legenda: 'The letter was hidden under the floor.',
    texto: 'Marque a página, tire uma foto e guarde as frases.',
  },
];

const CHEGADAS = {
  youtube: { tipo: 'video', titulo: 'O vídeo mais novo', acao: 'Ver o vídeo', destino: 'o vídeo no YouTube' },
  x: { tipo: 'post', titulo: 'O post mais novo', acao: 'Ler o post no X', destino: 'o post no X' },
};
const ETIQUETAS = { video: 'Vídeo de exemplo', post: 'Post de exemplo' };
const DESTINOS = { video: ['Assistir no YouTube', 'este vídeo no YouTube'], post: ['Abrir no X', 'este post no X'] };

const um = seletor => document.querySelector(seletor);
const todos = seletor => [...document.querySelectorAll(seletor)];

function criar(tag, texto, classe) {
  const elemento = document.createElement(tag);
  elemento.textContent = texto;
  if (classe) elemento.className = classe;
  return elemento;
}

function botaoParaFora(texto, destino, classe) {
  const botao = criar('button', texto, classe);
  botao.type = 'button';
  botao.dataset.fora = destino;
  return botao;
}

function quadro(legenda) {
  const tela = criar('div', '', 'quadro');
  const fala = criar('p', legenda);
  fala.lang = 'en';
  tela.append(fala);
  return tela;
}

function mostrarChegada(origem) {
  const { tipo, titulo, acao, destino } = CHEGADAS[origem];
  const item = PUBLICADOS.find(publicado => publicado.tipo === tipo);
  const cabeca = criar('h2', titulo);
  cabeca.id = 't-chegada';
  const corpo = tipo === 'video'
    ? [quadro(item.legenda), criar('p', item.titulo, 'titulo')]
    : [criar('blockquote', item.titulo)];
  um('#chegada').replaceChildren(cabeca, ...corpo, criar('p', ETIQUETAS[tipo], 'etiqueta'), botaoParaFora(acao, destino, 'forte'));
  for (const botao of todos('[data-origem]')) {
    botao.setAttribute('aria-pressed', String(botao.dataset.origem === origem));
  }
}

function montarItem({ tipo, titulo, texto }) {
  const item = document.createElement('details');
  item.dataset.tipo = tipo;
  item.dataset.inventado = '';
  const resumo = document.createElement('summary');
  resumo.append(criar('span', ETIQUETAS[tipo], 'etiqueta'), criar('strong', titulo));
  item.append(resumo, criar('p', texto), botaoParaFora(...DESTINOS[tipo]));
  return item;
}

function filtrar(filtro) {
  for (const item of todos('[data-tipo]')) item.hidden = filtro !== 'tudo' && item.dataset.tipo !== filtro;
  for (const botao of todos('[data-filtro]')) {
    botao.setAttribute('aria-pressed', String(botao.dataset.filtro === filtro));
  }
}

function avisar(destino) {
  const aviso = um('#aviso');
  aviso.textContent = `Protótipo: no site de verdade, este botão abre ${destino}.`;
  aviso.hidden = false;
  clearTimeout(avisar.relogio);
  avisar.relogio = setTimeout(() => { aviso.hidden = true; }, 5000);
}

document.addEventListener('click', evento => {
  const { origem, filtro, fora } = evento.target.closest('button')?.dataset ?? {};
  if (origem) mostrarChegada(origem);
  if (filtro) filtrar(filtro);
  if (fora) avisar(fora);
});

um('#lista').append(...PUBLICADOS.map(montarItem));
mostrarChegada(new URLSearchParams(location.search).get('de') === 'x' ? 'x' : 'youtube');
