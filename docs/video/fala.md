# A fala do dono: a voz, a prosódia e o ensaio

A parte humana do processo de vídeo, que está em [`processo.md`](processo.md). O dono grava em inglês, que não é a língua dele, e quer soar como ele mesmo. O que ainda falta, nas palavras dele em 16/12, é a prosódia e a naturalidade de um nativo americano: a entonação, a palavra forte, a emoção. Por isso a prosódia é marcada no roteiro, treinada no ensaio e medida em toda etapa. As travas estão em [`travas.md`](travas.md) e as medidas em [`registro.md`](registro.md).

## A voz: conversa, não apresentação

O texto soa como o dono contando a um amigo. Os movimentos que fazem isso:

- abrir a cena apontando para a coisa na tela ou com uma pergunta ("See this PR?");
- frases curtas, uma ideia por linha, com as contrações da fala ("there's", "you're");
- o número concreto antes da conclusão ("Thirty files changed. All checks passed.");
- pergunta e resposta curta ("You know what I was doing? Literally anything else.");
- a emoção e o humor dele, inclusive rir de si ("And before you judge whoever wrote this... Yeah. It's my repo."); admissão pessoal só entra se for verdade;
- uma frase de efeito dele por parte.

Um exemplo que o dono deu, para a direção e não para copiar:

| Como estava | Na voz dele |
|---|---|
| "And the crazy part here is that just one single feature needs sixteen files." | "You see these orange files? That's a report button. Sixteen files for a freaking report button." |

`voz` roda em todo roteiro contra o perfil de voz (`conteudo/voz-vinicius.md`, que é local e fica fora de commit) e reprova forma sem contração, termo que o dono trocou por sinônimo, fala sem pausa acima do p90 dele e parte longe do perfil de voz (`scripts/video/voz-perfil.json`, medido das falas dele, sem teto rígido de palavras), construção de texto escrito e erro de gramática. As travas do roteiro estão em [`travas/roteiro.md`](travas/roteiro.md).

## O mapa de prosódia

Cada frase escrita do roteiro tem um mapa de prosódia, que diz como ela soa:

- as **ligações** e as reduções da fala corrida (connected speech): onde duas palavras se juntam, onde um som cai, "gonna", "'em". **É a única marca que o dono quer obrigatória, e reprova** (voto do dono de 17/12: "só precisa mesmo do Connected Speech"). O gerador (`fala_nativa --propor`, e o `alvos --propor`, que o chama) preenche `ligacoes`, `reducoes` e `contracoes` pelo texto da frase;
- a **palavra forte**, uma ou duas por frase (desligada por padrão);
- os **blocos**: os trechos que se dizem num fôlego, e a pausa entre eles (desligados por padrão);
- a **entonação**: se a voz sobe ou desce no fim, e onde há pergunta, lista ou contraste (desligada por padrão);
- a **emoção** da frase (empolgado, irônico, sério) (desligada por padrão);
- os **sons-alvo**: a consoante final, a vogal e as terminações "s" e "ed" que pedem cuidado;
- os **termos difíceis** da parte, cada um com dica de pronúncia e **saída segura**: outra forma de dizer a mesma coisa ("the files that call it" no lugar de "callers").

O mapa nasce assim:

1. Uma IA propõe o mapa, uma vez por roteiro, pela assinatura.
2. `voz` confere por código as marcas que vierem (palavra forte que está na frase, blocos que a refazem, entonação e emoção da lista) e reprova a frase com ligação possível e nenhuma marcada. `voz --prosodia-completa` volta a exigir todas as marcas em toda frase (a chave que liga a palavra forte e as setas de entonação).
3. O dono aprova, e o mapa fica **congelado** em `roteiro/prosodia.json`.

Daí em diante, toda trava de prosódia compara a fala gravada com esse arquivo, por script. Mudar o mapa depois de aprovado pede nova aprovação do dono.

O que o dono diz na hora, fora das frases escritas, não tem mapa: é medido pela faixa de tom, pelo ritmo e pelas pausas.

## Shadowing com o áudio fatiado

O áudio da voz modelo de cada frase é cortado pelo alinhamento das palavras, sem partir sílaba. Cada fatia toca sozinha, em laço, na velocidade que o dono escolher:

1. **a palavra**: a palavra forte, ou qualquer palavra em que ele tocar;
2. **três palavras**;
3. **o bloco**, com a melodia dele inteira;
4. **a frase**, isolada das vizinhas: a fala do meio de uma cena toca sem as outras duas;
5. **as palavras fortes** da frase, uma atrás da outra;
6. **a mesma frase em três jeitos** (neutra, enfática, emotiva), para ele ouvir a diferença;
7. **o parágrafo** e a cena inteira.

A página de ensaio só abre quando toda frase tem as fatias 1 a 6 geradas e conferidas.

Em cada fatia a página mostra o mapa de prosódia da frase, e o dono imita a música dela: o ritmo, a entonação, a emoção. A cada tentativa a página mede a prosódia contra o mapa, pela mesma conta da gravação, e pinta a frase de verde, amarelo ou vermelho.

O shadowing treina o som. As palavras da cena continuam sendo as dele, e por isso a voz modelo toca só no ensaio. A única exceção é o teste do jeito de gravar, descrito em "4 Gravação" de [`processo.md`](processo.md).

A página abre a sessão pelos termos e padrões em que ele mais errou nas últimas gravações, tirados do registro.

## Os cinco padrões de pronúncia

Cada tentativa do ensaio treina e registra um destes padrões:

| Padrão | O que é | Exemplo das gravações dele | Medida |
|---|---|---|---|
| Sentence stress | A palavra forte da frase mais alta, mais forte e mais longa que as vizinhas | Ainda sem medida nas gravações dele | `enfase_pct` |
| Final consonants | A consoante do fim da palavra, dita até o fim | "lib" entendido como "lip"; "slop" como "slot" | `termos` |
| Vowel precision | A vogal certa, curta ou longa | "seam" como "sin"; "guess" como "gas"; "callers" como "colors" | `termos` |
| Grammatical endings | O "s" do verbo e do plural, o "ed" do passado | "files has changed"; verbo sem "s" | `gramatica` |
| Pitch variation | A voz sobe e desce; pergunta e afirmação soam diferentes | Faixa de 5,8 semitons no gancho da parte 1 contra 7,0 na parte inteira | `tom_hz`, `tom_faixa_st` |

## Os exercícios

| Exercício | Como é | Treina | Tempo |
|---|---|---|---|
| A Termos do dia | Os 5 a 8 termos difíceis da parte, em pares que confundem, devagar e depois na frase; a página mostra o que entendeu | Final consonants, vowel precision | 5 min |
| B Shadowing das âncoras | Cada âncora pelas fatias: palavra forte, bloco, frase; falar junto 2 vezes e sozinho 1 vez | Sentence stress, pitch variation, ligações | 5 min |
| C Primeiro em português | A cena em 30 s em português, depois em inglês, sem ler | Personalidade | 5 min |
| D Cena inteira sem parar | Cada cena uma vez do começo ao fim; errou, segue | Fluência | 10 min |
| E Gancho de pé | A primeira frase do vídeo, de pé, um tom acima, 3 vezes | Energia da abertura | 2 min |
| F Um minuto por dia | Em todo dia sem vídeo: 60 a 90 s em inglês, sem roteiro, uma tomada | Constância | 10 min |

Toda tentativa vira uma linha do registro, com a fatia, o padrão treinado e a prosódia medida.

O roteiro de cada parte tem um `parte-N-termos.json` (ou `termos.json`) com o glossário, e `python -m scripts.video roteiro` confere que cada termo é explicado antes de usado, que nenhuma explicação se repete e que a fala não cita partes: o vídeo é um só. O `spawn` do `crew.py` recusa o pedido de roteiro, mapa de fala ou treino que não cita `conteudo/voz-vinicius.md`.
