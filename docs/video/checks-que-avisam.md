# Checks que só avisam e entradas da parte

## Check que só avisa, e quando volta a travar

Regra do dono: um alarme falso nunca fica num check que bloqueia. Estes quatro só deram alarme falso na v7 e hoje **avisam** (não mudam o código de saída do `conferir`). Cada um volta a travar só depois de passar na v7 sem nenhum alarme falso:

| Check | Conserto que falta |
|---|---|
| `1 a tela só troca onde o roteiro pede` | não ler o cartão do PerpetualMiner como mapa |
| `2 nenhuma frase do roteiro some do vídeo` | julgar a frase pelo sentido, não pela porcentagem de palavras-chave (paráfrase do dono e erro do Whisper não são defeito) |
| `2 mapa sem peça nova` | ignorar os sobrepostos aprovados |
| `fundo-unico` | ignorar os sobrepostos aprovados |

O grupo `piscada` já nasceu avisando: ele acusa a tela que muda e volta em até 10 quadros. A força da mudança não separa o defeito do movimento normal, por isso ele não trava.

## Conferência curta do rascunho

`montar tudo --rascunho` roda no fim `conferir` só com os grupos `som` e `piscada`, mostra o resultado e o guarda em `trabalho/<nome do rascunho>/conferir.json`, de onde o `revisar` o leva para a página. Ela só avisa: erro ou demora de mais de 10 minutos não muda o resultado do `montar`, e o rascunho continua sem aprovação. `--sem-depois-conferir` desliga.

## Nome na tela

O `preparar` lê o texto da tela de cada gravação que acabou de transcrever, uma vez, e guarda em `trabalho/fontes/<gravação>/texto-na-tela.json`. Antes do render final, o `montar` avisa quando um trecho usado mostra um nome da lista sem o `pintar` cobrir a caixa toda, e diz quais gravações ainda não foram lidas. Gravação antiga: `nome-na-tela <gravação> --pasta <raiz>/trabalho/fontes`.

A lista fica fora do repositório, em `~/.config/video/nomes-na-tela.json` (ou no caminho de `VIDEO_NOMES_NA_TELA`): `{"nomes": ["..."], "python": "o Python com rapidocr_onnxruntime e cv2"}`. O aviso nunca repete o nome.

O que ele não vê: texto que fica menos de 1 segundo na tela, nome que a leitura errou por outra letra que não `l`, `1`, `|`, `!` ou `0`, e imagem posta por cima (`coberturas`, motion), mesmo feita a partir de uma gravação. Foi assim que o nome passou no vídeo inteiro v2. Para esse caso, rode `nome-na-tela` na gravação de onde a imagem saiu.

## Entradas da parte

O `conferir --parte` acha sozinho as entradas da parte quando o arquivo existe: `roteiro/soltas-<roteiro>.json` (`--soltas`), `roteiro/prosodia-<roteiro>.json` (`--prosodia`) e `roteiro/aprovado-<roteiro>.json` ou `video-dados/retro-respostas/aprovado-<roteiro>.json` (`--aprovado`), onde `<roteiro>` é o nome do arquivo do roteiro da parte (`parte-1`). O que o dono passa na linha de comando ou a lista de cortes aponta vale mais. O `entregar` recusa a versão cujo `conferir` deixou um check "não medido" por falta de `--prosodia`, `--soltas` ou `--aprovado`.

## Vídeo final sem conferir

O vigia do crew avisa o chief, uma vez por vídeo, quando um vídeo final passa de 4 h sem resultado do `conferir`, nem o de segundo plano (`trabalho/<versão>/depois/`) nem um rodado à mão. A idade conta do arquivo do vídeo. O aviso traz o comando que confere e grava o resultado. A cópia da pasta de trabalho para outra versão não repete o aviso.

Ele só vê o vídeo que o `montar` mandou conferir (`depois/pedido.json`): ficam de fora o final montado sem esse pedido e a pasta de trabalho renomeada. Um `conferir*.json` parcial, rodado à mão, conta como conferido.
