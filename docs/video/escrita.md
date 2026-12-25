# Check de escrita

`python -m scripts.video escrita <arquivo> --tipo roteiro|post|pagina [--idioma en|pt]`

Lê Markdown, texto, HTML e o `.json` do roteiro, do mapa de fala e do kit. Cada aviso traz a frase, a regra, o porquê e uma versão melhor. Só avisa: sai com 0 mesmo com avisos, e com 2 quando não consegue ler. O `voz` mostra os mesmos avisos no roteiro, e o `publicar checar`, no título e na descrição.

## As regras

A tabela é `scripts/video/escrita/tabela.py`. Regra nova do dono é uma linha a mais nela.

| Regra | O que mede | Hoje |
|---|---|---|
| `4us` (1) | Urgente, útil, única e ultraespecífica: juízo de IA | desligada; `--quatro-us COMANDO` liga |
| `ativa` (2) | Passiva que diz quem fez ("was written by the agent"). Sem quem fez, passa | avisa |
| `simples` (3) | 3 ou mais orações encaixadas. "Porque" e lista de orações iguais não contam | avisa |
| `curta` (4) | Mais de 25 palavras ([GOV.UK](https://insidegovuk.blog.gov.uk/2014/08/04/sentence-length-why-25-words-is-our-limit/)) | avisa em post e página; em roteiro, não |
| `comum` (5) | Palavra pomposa que tem troca curta e certa (em inglês, da lista do plainlanguage.gov) | avisa |
| `longa` (5) | Palavra com 4 sílabas ou mais em inglês, 5 em português | desligada; `--todas` liga |
| `leitura` (3) | Anos de escola que o texto pede | avisa uma vez por texto |
| `repetida` | "O que já foi explicado não se explica de novo": frase que divide 4 ou mais palavras de conteúdo com uma anterior, 75% das suas e 50% das dela | desligada; `--todas` liga. Quem julga é o revisor; no roteiro, o `voz` já trava entre cenas |

O índice de leitura em inglês é o Flesch-Kincaid. Em português é `0,36 × palavras por frase + 10,4 × sílabas por palavra − 18`, a equação 13 de [Moreno e outros, 2022](https://arxiv.org/abs/2203.12135).

`curta` não vale em roteiro porque o dono votou em 17/12 que roteiro não tem teto de palavras; ali o `voz` mede o fôlego dele.

## As regras tiradas das revisões

Saíram em 25/12 das notas do dono em cinco versões de um roteiro e nos posts. Valem as mesmas saídas: avisa, nunca barra. O código mora em `scripts/video/escrita/do_dono.py`. Os exemplos são inventados, com o mesmo defeito do original.

| Regra | Ruim | Bom | Vale em |
|---|---|---|---|
| `uma-pessoa` | "Do you guys test your code?" | "Do you test your code?" | todos |
| `detalhe` | "It breaks in `oven-queue.js`, line 40." | "It breaks in the part that lines up the bread." | roteiro |
| `dois-pontos` | "The oven has one job: baking." | "The oven has one job, and that's baking." | roteiro |
| `nao-diria` | "The funny part is that I have a timer." | "I even have a timer." | todos |
| `ao-vivo` | "Let's build an oven right now." | "This oven bakes any bread." | roteiro |
| `relembrar` | "Remember the recipe, where you mix, rest, shape, proof and bake?" | "Remember the recipe?" | todos |
| `email` | "Leave your email on the page to get the recipe." | "The link for the recipe is in the description." | roteiro |
| `comentario` | "It's worth putting it in the comments right now." | "Tell me in the comments which bread you keep burning." | todos |
| `quem-fez` | "My oven got broken 16 ways on purpose" | "I had my friends put 16 loaves in my oven on purpose" | todos, só em inglês |
| `pergunta-seca` | "The other 10 ovens? None took bread" | "The other 10 ovens don't take bread" | todos |
| `fragmentos` | "The lamp goes into the wall. No plug. No socket." | "The lamp goes into the wall, with no plug and no socket." | todos |
| `bloco` | três linhas seguidas sem linha em branco | duas linhas, linha em branco, uma linha | post |

`dois-pontos` é de 25/12 e vale sobre as partes 1 e 2, aprovadas antes: a fala mais nova do dono vence, e lá o comando avisa 33 vezes.

Em roteiro `.md` com seções, o comando lê só `**Fala**` e `**Ponte**`, sem a tradução em itálico.

`bloco` conta a linha escrita no arquivo, não a linha quebrada na tela do celular.

Sete ficam só com quem lê, porque o código não separa o certo do errado: `escrita-gancho`, `escrita-ligada`, `escrita-ponte`, `escrita-jargao`, `escrita-metafora`, `escrita-clara` e `escrita-convite-com-motivo`. O `revisar-copy` as recebe em [`padroes-de-copy.md`](padroes-de-copy.md) e só roda quando alguém chama.

## A voz está atualizada hoje?

`python -m scripts.video voz-hoje` mostra a data da última atualização da voz do dono e sai com 1 quando não é de hoje, no fuso dele. O `escrita` mostra a mesma linha no fim, sem mudar a saída. O dado é da rotina de `scripts/aprender`, que grava só data, contagem e fontes. Enquanto ela não rodar, a resposta é "Voz nunca atualizada".

## Exceção

Na linha da frase, com o motivo: `<!-- escrita-ok curta: é citação -->`. No `.json`, no ponto: `"escrita_ok": ["curta: ele fala assim"]`. Sem motivo ou com regra que não existe, a exceção não vale e vira aviso.

## Os 4 U's

`--quatro-us COMANDO` manda o pedido na entrada padrão do comando e espera JSON. `--fonte ARQUIVO` dá os fatos que a troca pode usar. O código recusa a resposta quando a prova não está no texto, e recusa a troca com número, urgência ou promessa que não está no texto nem na fonte: no lugar, sai o que perguntar ao dono. No CI a opção é recusada.

## O revisor

`python -m scripts.video revisar-copy <arquivo> --tipo roteiro|post|pagina [--modelo M] [--persona ARQUIVO]`

Outro modelo revisa em sessão limpa: recebe só [`padroes-de-copy.md`](padroes-de-copy.md), a persona quando ela existe, e o texto. Roda pelo `claude`, na assinatura ligada, sem ferramenta, numa pasta vazia, e tira do ambiente a chave de API paga. O código recusa o achado que cita frase ou regra que não existe. No CI não roda.

`python -m scripts.video comparar-revisores [--modelo M ...] [--vezes N] [--persona ARQUIVO] [--saida ARQUIVO]`

Dá a cada revisor as mesmas 5 cenas deste repositório com 14 erros plantados (`scripts/video/escrita/plantados.json`) e mostra acertos, avisos falsos e tempo. A lista "falso?" é para ler: o texto original também pode ter defeito. O arquivo de `--saida` não leva a explicação do revisor, porque ela pode citar a persona. São 10 chamadas por vez.

A comparação entre opus e fable ainda não tem resultado: no pod de 25/12 o `claude` estava sem login.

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
| 4 U's | Entra na revisão de post e página antes de publicar. Cada texto é uma chamada de IA, e ligar é decisão do dono |
