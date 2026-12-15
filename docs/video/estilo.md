# Guia de estilo do vídeo

As regras que fazem o vídeo ter a cara do dono. A referência é o corte 3 da parte 1 (na VPS, `/home/factory/gravacoes/parte-1-ref/corte-3.mp4`). Os valores exatos (cores, letras, tamanhos, tempos) vivem em `estilo.json`, lido por `montar`; aqui fica a regra e como `conferir` a confere.

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 1 Revelar aos poucos | Cada caixa, seta e número do mapa entra na palavra que dá nome a ele. Uma peça nova por frase. O que já foi explicado fica apagado. No fim da cena, o mapa inteiro fica 1,5 s na tela | Toda peça da lista de revelação aponta para uma palavra da fala; reprova peça que entra mais de 0,3 s antes dela |
| 2 O que é dito é o que mais brilha | A peça da vez fica na cor de destaque. O zoom alterna entre 100% e 112% a cada troca de tomada. A tela muda pelo menos a cada 8 s | Mede o maior trecho sem mudança de imagem |
| 3 Rosto para opinião, mapa para estrutura | Opinião ou pergunta: o dono em tela cheia. Estrutura: o mapa com o rosto pequeno. Rosto em tela cheia pelo menos 3 vezes por parte | Conta os trechos de rosto em tela cheia |
| 4 Prova real nos primeiros 10 s | A abertura é a promessa em uma frase e a coisa real na tela: o PR, o repositório, a fábrica rodando | A lista de cortes tem uma tela real antes dos 10 s |
| 5 Legenda calma | Blocos de 3 a 7 palavras, pelo menos 1,2 s na tela, quebrados nas pausas. Termos principais e números em cor | Mede tamanho e duração de cada bloco; compara o texto com a fala transcrita de volta |
| 6 Ritmo que dá para entender | Pausas internas de 0,15 a 0,20 s e de 0,45 s na troca de cena. Depois da frase âncora, pausa de 0,5 s ou mais. Aceleração só até a fala chegar a 165 palavras por minuto, com teto de 1,09 vez | Mede palavras por minuto e pausas do vídeo final |
| 7 O número na tela | Todo número dito aparece em algarismo grande na hora em que é dito | Cada número da transcrição tem um cartão na lista de revelação |
| 8 A pergunta de quem assiste | Uma vez por cena, a dúvida do espectador entra como cartão e o dono responde curto. Termo novo ganha uma linha de explicação na tela | Todo termo da lista de termos novos do roteiro tem um cartão |
| 9 Som e marca | Voz em -14 LUFS, música baixa, whoosh só na troca de cena, etiqueta de cena no canto. Uma frase de efeito do dono por parte, em cartão com a letra do mapa | Mede volume e pico; confere a etiqueta em toda cena |
| 10 Onde estamos na série | Cada parte abre e fecha com 3 s do mapa da série, a parte atual acesa e a próxima anunciada | A lista de cortes tem os dois trechos |
