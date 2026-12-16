export const PADROES = ['sentence stress', 'final consonants', 'vowel precision', 'grammatical endings', 'pitch variation'];

export const EXERCICIOS = [
  { id: 'A', nome: 'Termos do dia', padrao: 'final consonants', unidade: 'palavra', modelo: true,
    texto: 'Os termos difíceis, devagar e depois na frase. Toque num termo, ouça em laço e grave: a página mostra o que entendeu.' },
  { id: 'B', nome: 'Shadowing das âncoras', padrao: 'sentence stress', unidade: 'palavras fortes', modelo: true,
    texto: 'Palavra forte, bloco, frase. Fale junto 2 vezes e sozinho 1 vez; grave a vez sozinho.' },
  { id: 'C', nome: 'Primeiro em português', padrao: 'pitch variation', unidade: 'paragrafo', modelo: false,
    texto: 'Conte a cena em 30 s em português, depois em inglês, sem ler. Grave a vez em inglês.' },
  { id: 'D', nome: 'Cena inteira sem parar', padrao: 'pitch variation', unidade: 'cena', modelo: false,
    texto: 'Cada cena uma vez, do começo ao fim. Errou, segue. No lado ponto a ponto do teste, a frase modelo toca no fone antes de cada ponto.' },
  { id: 'E', nome: 'Gancho de pé', padrao: 'sentence stress', unidade: 'frase', modelo: false,
    texto: 'A primeira frase do vídeo, de pé, um tom acima, 3 vezes.' },
  { id: 'F', nome: 'Um minuto por dia', padrao: 'pitch variation', unidade: 'paragrafo', modelo: false,
    texto: 'Em dia sem vídeo: 60 a 90 s em inglês, sem roteiro, uma tomada.' },
];

export const POR_ID = Object.fromEntries(EXERCICIOS.map(e => [e.id, e]));

export function cenasEmOrdem(dados) {
  return [...new Set(dados.ordem.trechos.map(id => dados.trechos.find(t => t.id === id).cena))];
}
