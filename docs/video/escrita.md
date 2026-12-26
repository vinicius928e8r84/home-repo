# Check de escrita

`python -m scripts.video escrita <arquivo> --tipo roteiro|post|pagina [--spec ARQUIVO] [--idioma en|pt] [--so-codigo]`

É um comando só: primeiro sai o que o código pega, depois o que o [revisor Neon](#o-revisor) acha. `--so-codigo` pula o Neon.

Lê Markdown, texto, HTML e o `.json` do roteiro, do mapa de fala e do kit. Cada aviso traz a frase, a regra, o porquê e uma versão melhor. Só avisa: sai com 0 mesmo com avisos, e com 2 quando não consegue ler um arquivo ou quando uma parte da revisão não terminou. O `voz` mostra os mesmos avisos no roteiro, e o `publicar checar`, no título e na descrição.

## As regras

A tabela é `scripts/video/escrita/tabela.py`. Regra nova do dono é uma linha a mais nela.

| Regra | O que mede | Hoje |
|---|---|---|
| `ativa` (2) | Passiva que diz quem fez ("was written by the agent"). Sem quem fez, passa | avisa |
| `simples` (3) | 3 ou mais orações encaixadas. "Porque" e lista de orações iguais não contam | avisa |
| `curta` (4) | Mais de 25 palavras ([GOV.UK](https://insidegovuk.blog.gov.uk/2014/08/04/sentence-length-why-25-words-is-our-limit/)) | avisa em post e página; em roteiro, não |
| `comum` (5) | Palavra pomposa que tem troca curta e certa (em inglês, da lista do plainlanguage.gov) | avisa |
| `longa` (5) | Palavra com 4 sílabas ou mais em inglês, 5 em português | desligada; `--todas` liga |
| `leitura` (3) | Anos de escola que o texto pede | avisa uma vez por texto |
| `repetida` | "O que já foi explicado não se explica de novo": frase que divide 4 ou mais palavras de conteúdo com uma anterior, 75% das suas e 50% das dela | desligada; `--todas` liga. Quem julga é o revisor; no roteiro, o `voz` já trava entre cenas |

O índice de leitura em inglês é o Flesch-Kincaid. Em português é `0,36 × palavras por frase + 10,4 × sílabas por palavra − 18`, a equação 13 de [Moreno e outros, 2022](https://arxiv.org/abs/2203.12135).

`curta` não vale em roteiro porque o dono votou em 17/12 que roteiro não tem teto de palavras; ali o `voz` mede o fôlego dele.

## As 10 diretrizes

O dono mandou as 10 inteiras em 25/12. Cinco já estavam na tabela de cima. As outras moram em `scripts/video/escrita/diretrizes.py`. Todas só avisam.

| Diretriz | Quem confere | Ruim | Bom |
|---|---|---|---|
| 1. Os 4 U's | o revisor, uma pergunta para cada: `p-urgente`, `p-util`, `p-so-ele`, `p-especifica` | "Um cartão bom dá trabalho." | "Um cartão bom dá trabalho: são oito abas abertas." |
| 2. Frase ativa | `ativa` | | |
| 3. Frase simples | `simples`, `leitura` | | |
| 4. Frase curta | `curta`, em post e página | | |
| 5. Palavra comum | `comum` | | |
| 6. Parágrafo de até duas linhas | `paragrafo`, em post e página: mais de 160 letras com duas frases ou mais | duas ideias num bloco só | uma linha em branco entre elas |
| 7. Sem pergunta | ninguém: ele liberou em 25/12 | | "Is my oven broken, or is the flour old?" |
| 8. Sem advérbio | ninguém: ele liberou em 25/12 | | "It's really good." |
| 9. Mostre, não conte | `imagine` pega só o "imagine"; se há cena, julga quem lê | "Imagine you open the oven." | "You open the oven and the bread is still flat." |
| 10. Converse com quem lê | `conversa`: texto de 3 frases ou mais sem nenhum "you", ou 12 frases seguidas sem ele. `sem-ponte`, em post e página: duas ideias seguidas que não retomam a anterior; no roteiro, o `voz` já confere | "I baked a loaf. It came out flat. So I waited." | "So you should wait more." |

Onde uma bate com outra fala dele:

- **Pergunta e advérbio**: livres em roteiro, post, página e bio. As diretrizes 7 e 8 são de 25/12 às 03:31. Mais tarde no mesmo dia ele liberou as duas, também em post e página. A mais nova vence. As regras `pergunta` e `adverbio` ficam no código, desligadas, e só rodam com `--todas`. `pergunta-seca` continua.
- **Frase curta**: em roteiro não há teto de palavras (voto de 17/12). Em post e página, a diretriz 4 aceita pedaço sem verbo. Ele cortou pedaços em série no roteiro e nos posts, então `fragmentos` vence.

## As regras tiradas das revisões

Saíram em 25/12 das notas do dono em cinco versões de um roteiro e nos posts. Valem as mesmas saídas: avisa, nunca barra. O código mora em `scripts/video/escrita/do_dono.py`. Os exemplos são inventados, com o mesmo defeito do original.

| Regra | Ruim | Bom | Vale em |
|---|---|---|---|
| `uma-pessoa` | "Do you guys test your code?" | "Do you test your code?" | todos |
| `detalhe` | "It breaks in `oven-queue.js`, line 40." | "It breaks in the part that lines up the bread." | roteiro |
| `dois-pontos` | "The oven has one job: baking." | "The oven has one job, and that's baking." | roteiro |
| `nao-diria` | "The funny part, my cat ate the dough." | "My cat ate the dough." | todos |
| `ao-vivo` | "Let's make a pizza together." | "This oven bakes any bread." | roteiro |
| `relembrar` | "Remember the recipe, where you mix, rest, shape, proof and bake?" | "Remember the recipe?" | todos |
| `email` | "Drop your email here and I'll send you the recipe." | "You can grab the recipe under the video." | roteiro |
| `comentario` | "Drop yours in the comments and we'll talk." | "Write your flour brand in the comments." | todos |
| `quem-fez` | "The dough got put in a cold oven" | "I put the dough in a cold oven" | todos, só em inglês |
| `pergunta-seca` | "My three neighbors with bread machines? Nope, all flat" | "My three neighbors make flat bread" | todos |
| `fragmentos` | "The dough sits in the bowl. No lid. No towel." | "The dough sits in the bowl, without a lid or a towel." | todos |
| `bloco` | três linhas seguidas sem linha em branco | duas linhas, linha em branco, uma linha | post |

`dois-pontos` é de 25/12 e vale sobre as partes 1 e 2, aprovadas antes: a fala mais nova do dono vence, e lá o comando avisa 33 vezes.

Em roteiro `.md` com seções, a fala é só `**Fala**` e `**Ponte**`, sem a tradução em itálico. O `**Pedido ao agente**` tem [regras próprias](#o-pedido-ao-agente).

`bloco` conta a linha escrita no arquivo, não a linha quebrada na tela do celular.

Seis ficam só com quem lê, porque o código não separa o certo do errado: `escrita-gancho`, `escrita-ligada`, `escrita-ponte`, `escrita-jargao`, `escrita-clara` e `escrita-convite-com-motivo`. O revisor as recebe em [`padroes-de-copy.md`](padroes-de-copy.md).

## As regras dos lotes 3 e 4

Vieram em 25/12 de duas leituras: as notas do dono nas versões do roteiro e dos posts, e as diretrizes, votos e ditados dele. Só avisam.

| Regra | Ruim | Bom | Vale em |
|---|---|---|---|
| `nota-atendida` | o trecho que ele criticou volta inteiro, sem olhar caixa nem ponto | só uma das frases dele continua | todos |
| `expressao` | uma expressão que ele já trocou, também em outra forma ("locked the oven") | outro jeito de dizer | todos |
| `metafora` | "The dough sticks to the wall." depois da última cena da metáfora; "plug" na lista também acha "plugged" | "The dough sticks to the bowl." | roteiro, com `--spec` |
| `lado-da-tela` | "The first tray rose, and on the right they went flat." | "The first tray rose, and the second one went flat." | roteiro |
| `ponto-final` | "I baked a loaf." | "I baked a loaf" | post |
| `nunca-diria` | "This oven is a game-changer" | "This oven bakes twice the bread" | todos, só em inglês |
| `contracao` | "It does not work with my oven" | "It doesn't work with my oven" | todos, só em inglês |
| `apresentacao` | "In this video you bake bread" | "Today you bake bread" | todos, só em inglês |
| `termo-fixo` | "It bakes with my agent fleet" | "It bakes with my software factory" | todos, só em inglês |
| `um-video-so` | "We knead the dough in this part." | "We knead the dough now." | roteiro |

As quatro de voz são as mesmas listas do `voz`, que antes só liam o mapa de fala. Uma bio roda com `--tipo post`. Se "chief" ou "worker" é o assunto do texto, aceite na linha com `escrita-ok` e o motivo. `ponto-final` não vale na descrição do vídeo (`publicar checar`). `um-video-so` só vale na fala: em 24/12 o dono pediu que a descrição avise que o vídeo é só a parte 1.

`nota-atendida`, `expressao` e a lista de frases dele são privadas: um `.json`, ou uma pasta deles, na chave `revisoes_da_copy` da pasta pessoal ou em `--revisoes`. Os campos: `pares` (`id`, `trecho`, `nota_do_dono`, `tema`, `data`, `depois`), `aprovados` (`texto`, `data`, `obs`) e `expressoes` (`expressao`). Sem eles o comando diz que rodou sem as notas.

Quando o revisor acusa uma frase que o dono ditou ou aprovou, o aviso sai da conta e diz "fica". Só vale para a frase inteira: um pedaço dela, picado em duas, volta a ser acusado. Vale sempre a fala mais nova: frase criticada depois de aprovada perde o "fica", e trecho aprovado depois da nota não avisa.

Ligar frases com conectivo foi a nota que ele mais repetiu, e não virou check: o melhor código acertava 21% e o revisor achava 1 de 36. Fica com quem escreve.

Quatro perguntas novas do revisor foram medidas em duas rodadas por texto, com a regra de decisão escrita antes, e ficaram fora: `p-prompt` achou o prompt ruim e acusou também o bom (o dono pediu a leitura do pedido no mesmo dia, e ela voltou num lado separado); `p-termo`, `p-comparacao` e `p-nicho` não acharam o alvo em nenhuma rodada.

## O pedido ao agente

O dono decidiu em 25/12: o check lê também o `**Pedido ao agente**` do roteiro, só como aviso. É o que ele digita no vídeo e quem assiste copia, então as regras da fala não valem nele, e as dele não valem na fala.

| Regra | Ruim | Bom |
|---|---|---|
| `pedido-formal` | "Constraints: you MUST bake once." | "Make sure it only bakes once." |
| `pedido-codigo` | "Fix `oven.bake()` in `oven-queue.js`." | "The oven bakes the same bread twice. Find out why and fix it." |

O revisor lê os pedidos num quarto lado, `pedido`, com `p-pedido-normal` e `p-pedido-de-todos`. Roteiro sem pedido não chama esse lado. No `.json` do roteiro o pedido não é lido.

## A voz está atualizada hoje?

`python -m scripts.video voz-hoje` mostra a data da última atualização da voz do dono e sai com 1 quando não é de hoje, no fuso dele. O `escrita` mostra a mesma linha no fim, sem mudar a saída. O dado é da rotina de `scripts/aprender`, que grava só data, contagem e fontes. Enquanto ela não rodar, a resposta é "Voz nunca atualizada".

## Exceção

Na linha da frase, com o motivo: `<!-- escrita-ok curta: é citação -->`. No `.json`, no ponto: `"escrita_ok": ["curta: ele fala assim"]`. Sem motivo ou com regra que não existe, a exceção não vale e vira aviso. Escrita na linha de cima ou de baixo, também. Ela vale para o código; o revisor não a lê.

## O revisor

É a segunda metade do `escrita`. Opções: `--spec`, `--persona`, `--falas`, `--revisoes` e `--modelo`. O padrão é o Gemini 4 Neon, em sessões novas que não se misturam:

| Lado | O que julga | O que recebe além do texto |
|---|---|---|
| `spec` | entregou o que ele pediu? | a spec, feita do [modelo](revisor/spec-modelo.md) e guardada na pasta privada do roteiro |
| `copy` | parece ele falando, frente a frente, com uma pessoa? | os [padrões de copy](padroes-de-copy.md), a persona e falas reais dele |
| `funcao` | cada frase tem um motivo para existir? | a [identidade](revisor/identidade.md), a persona e falas reais dele |
| `pedido` | ele pede ao agente como pediria a uma pessoa inteligente? | a persona e falas reais dele; o texto são só os pedidos |
| `volta` | só em post: ele pode chegar ao dono? | a [identidade](revisor/identidade.md), a persona e falas reais dele |
| `conteudo` | só no roteiro `.md`: quem assiste consegue fazer o mesmo? | o roteiro inteiro, com tela, pedidos e gravação, sem a tradução; e a spec, se houver |

Em post, `p-gancho` não vai ao revisor (25/12). Com os ganchos aprovados pelo dono como exemplo, ela ficou quieta nos 3 aprovados, mas só reclamou de 1 dos 3 que ele devolveu com gancho fraco. Quem julga o gancho de post é ele. Em roteiro e página ela continua.

Só o lado `volta` segura o texto: dois "não" fazem o comando sair com 1. Ele e a regra `primeira-linha` estão em [o check no post](escrita-post.md), com a medida.

As [perguntas](revisor/perguntas.md) são de sim ou não, e cada resposta cita a frase que prova. O revisor não vê a conversa de quem escreveu. Sem `--spec`, o lado `spec` não roda e o comando avisa. A persona e as falas reais ficam na pasta pessoal, nas chaves `persona_da_copy` e `falas_da_copy`, ou em `--persona` e `--falas`. Sem uma das duas não há resultado de voz: o revisor não roda, o comando diz o que falta e sai com 2, com os avisos do código já mostrados. Arquivo apontado que não existe ou não abre também sai com 2.

Duas réguas são do dono (sim dele em 25/12) e moram na [identidade](revisor/identidade.md): a frase que só o canal dele pode dizer, que `p-so-ele` cobra, e nunca falar como quem já sabe tudo, que `p-certeza` cobra.

Cada achado sai com a linha e a regra. O código recusa o que cita frase ou regra que não existe, o "sim" sem prova e a pergunta pulada. Fora do lado `volta`, só avisa: sai com 0 mesmo com achados, e com 2 quando o modelo não roda, está sem cota ou não dá nenhuma resposta válida num dos lados. O pedido vai pela entrada, nunca no argumento, que outros usuários da máquina leem. Não troca de modelo sozinho. No CI ele não roda, e o comando diz isso.

Com `--modelo claude-...`, roda pelo `claude` na assinatura ligada, sem ferramenta e sem a chave de API paga.

O lado `conteudo` tem duas perguntas: `p-qualquer-projeto` e `p-obvio`. Com `--antes ROTEIRO`, a versão que o dono já leu, ele só avisa nas cenas que mudaram e nem chama o modelo se nenhuma mudou. A medição está em [avisos do lado conteudo](revisor/medida-conteudo.md).

## O banco de textos

`python -m scripts.video comparar-revisores [--modelo M ...] [--banco ARQUIVO] [--vezes N] [--persona ARQUIVO] [--falas ARQUIVO] [--saida ARQUIVO]`

Roda os lados `copy` e `funcao` em textos bons e ruins e conta acertos, alarmes falsos e tempo. O banco público é `scripts/video/escrita/plantados.json`: cenas deste repositório com erros plantados e textos inventados, dois deles sem erro. `--banco` aponta outro, como o privado, com textos que o dono aprovou e recusou. Rode depois de mudar pergunta ou regra e compare com a rodada anterior: o padrão melhorou se os acertos sobem sem os falsos subirem.

A lista "falso?" é para ler: o texto original também pode ter defeito. O arquivo de `--saida` não leva a explicação do revisor, porque ela pode citar a persona.

## Aviso falso por regra

Medido em 25/12 por um leitor só, o agente que escreveu o check. Falso é o aviso que um editor não seguiria, ou a troca que estraga a frase. Fora `curta` e `simples`, contei todos os avisos dos textos que não serviram para ajustar.

| Regra | Falsos | Onde | Destino |
|---|---|---|---|
| `comum` | 0 de 12; antes do conserto, 12 de 25 pela troca "additional → more", que saiu | documentos do PerpetualMiner; 9 dos 12 vêm da licença | avisa |
| `ativa` | 4 de 39 (10%): instrumento tomado por quem fez | ADRs e documentos dos dois repos | avisa |
| `simples` | 3 de 25 sorteados (12%); antes do conserto, 13 de 28 (46%), por contar lista como encaixe | ADRs e documentos dos dois repos | avisa |
| `curta` | 7 de 25 sorteados (28%); 2 dos 7 já têm conserto | ADRs e documentos dos dois repos | avisa |
| `leitura` | não deu para medir: nenhuma peça de divulgação passou do teto | só documento técnico passa | avisa |
| `longa` | quase todos: acusa "PerpetualMiner" e "privacidade" sem ter troca | páginas de venda | fora |
| `repetida` | 15 de 28 (54%): passo repetido de propósito, frases paralelas e texto de licença | 137 documentos do PerpetualMiner, depois de apertar a regra uma vez | fora do código; vai para o revisor |

Nas peças de divulgação e nos roteiros (19 textos, 460 frases) o código dá 5 avisos, todos `curta`; 1 é falso, uma lista.

## Retro de 25/12: o que os textos feitos mais quebram

Lidos: 8 cenas de roteiro deste repo (`padaria` e `cena-12`, antes e final, e as cenas 9 a 12 do kit) e, do PerpetualMiner, 3 posts, 3 shorts, as 3 páginas de venda, o `sobre` e o README. As versões v1 a v4 do roteiro não estão na `main`. Os 4 U's foram julgados na leitura, sem IA paga; as outras regras, pelo comando.

| Ordem | Regra | Quebras | Frase e lugar | Por que passou | Onde a trava mora |
|---|---|---|---|---|---|
| 1 | 4 U's: urgente | 6 de 7 peças (3 posts, 2 páginas, `sobre`) | "Cansou de montar cartão do Anki à mão?" (post do cartão): não diz por que agora. A página da legenda acerta: "Na terceira vez, dá preguiça, e a frase se perde." | Sem regra, sem check e sem instrução a quem escreve | Instrução a quem escreve e revisão: o motivo vem do dono, nunca do agente |
| 2 | 4 U's: única | 3 de 7 peças (post e página do cartão, `sobre`) | "O PerpetualMiner é uma extensão de navegador para quem estuda idiomas." (`sobre`, linha 27): serve para qualquer extensão | O mesmo | Revisão |
| 3 | 4 U's: ultraespecífica | 2 de 7 peças e 2 de 8 cenas | "Um cartão bom dá trabalho." (página do cartão, linha 41), quando o short da mesma peça já tem "Oito abas abertas". "So next, we put it somewhere warm." (`padaria-antes`), que a final trocou por "in a banneton" | O mesmo | Revisão |
| 4 | Frase curta | 5 frases em 3 das 5 páginas | "Quem escreve o cartão é a OpenAI: você usa a sua chave e paga a ela pelo uso, ou entra com o ChatGPT Plus ou Pro." (página do cartão, linha 60) | Só o roteiro tinha check de frase | Código |
| 5 | Frase ativa, simples, palavra comum | 0 | nenhuma nas 460 frases | quem escreve já acerta | Código, para não voltar |

O defeito contrário também existe: o dono reclamou duas vezes de frase picada, sem ligação (`frase-com-conectivo`). Cortar toda frase longa traz esse defeito de volta, e por isso a sugestão divide a frase e nunca tira ideia.

## Para o dono votar

| Regra | Proposta |
|---|---|
| Palavra comum | Vira trava em post e página: não errou nenhuma troca depois do conserto, e a exceção na linha resolve o resto |
| Frase ativa | Continua avisando: 1 aviso em 10 é falso |
| Frase simples | Continua avisando: 1 em 8 é falso |
| Frase curta | Continua avisando em post e página: 1 em 4 é falso. No roteiro, mantém o voto de 17/12, sem teto |
| Índice de leitura | Continua avisando: falta texto que passe do teto para medir |
| Revisor Neon na fábrica | Rodar o `escrita` inteiro antes de publicar. Cada texto são 2 ou 3 chamadas ao Neon, pela assinatura |
