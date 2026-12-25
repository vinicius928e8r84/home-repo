const ITENS = [
  {
    id: 'voz', tipo: 'pergunta', curto: 'Rotina da sua voz',
    pergunta: 'Ligo a rotina que aprende a sua voz todo dia?',
    porque: 'Ela lê só o que você escreve. Hoje está desligada.',
    seguir: 'Ligar a rotina que aprende a sua voz',
    sim: 'Sim, ligar', nao: 'Não ligar', outro: 'Escrever',
  },
  {
    id: 'versao', tipo: 'versao', sai: true, curto: 'Versão 0.4.60',
    pergunta: 'Publico a versão 0.4.60 do PerpetualMiner?',
    porque: 'O som volta nos Cartões que ficaram mudos. Os testes passaram.',
    sim: 'Publicar', nao: 'Segurar', outro: 'Escrever', feito: 'Publicada',
  },
  {
    id: 'pagina', tipo: 'pagina', curto: 'Instalação em três passos',
    titulo: 'Instalação em três passos, não em sete',
    frase: 'Quatro passos podem sair sem perder nada.',
    texto: [
      ['Fica', ['Instalar a extensão', 'Abrir o Anki', 'Tocar numa legenda e ver o primeiro Cartão']],
      ['Sai', ['Criar conta antes de testar', 'Escolher o baralho', 'Escolher a voz', 'Ler o tutorial']],
      ['O que muda para quem chega', 'A pessoa vê o primeiro Cartão antes de decidir qualquer coisa. O baralho e a voz já vêm escolhidos e podem ser trocados depois, nos ajustes.'],
      ['O risco', 'Quem não tem o Anki aberto vai parar no segundo passo. Para esse caso, a tela mostra um botão que abre o Anki.'],
    ],
    pergunta: 'Seguimos com três passos?',
    porque: 'Hoje são sete. Quatro podem sair sem perder nada.',
    seguir: 'Fazer a instalação em três passos',
    sim: 'Sim, três passos', nao: 'Manter sete', outro: 'Escrever',
  },
  {
    id: 'video', tipo: 'video', curto: 'Vídeo Slop cannon',
    pergunta: 'Este vídeo entra na fila?',
    porque: 'Slop cannon, 38 segundos. Só entra na fila, não publica.',
    sim: 'Pôr na fila', nao: 'Não usar', outro: 'Mudar',
  },
  {
    id: 'post', tipo: 'post', sai: true, curto: 'Post no X',
    pergunta: 'Posto isto no X?',
    porque: '',
    post: 'Assistir série não ensina inglês.\n\nO que ensina é rever amanhã a frase que você não entendeu hoje, na voz do ator.\n\nFoi por isso que fiz o PerpetualMiner.',
    sim: 'Postar no X', nao: 'Não postar', outro: 'Mudar', feito: 'Postado',
  },
];
