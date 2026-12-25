# Checks que só avisam e entradas da parte

## Check que só avisa, e quando volta a travar

Regra do dono: um alarme falso nunca fica num check que bloqueia. Estes quatro só deram alarme falso na v7 e hoje **avisam** (não mudam o código de saída do `conferir`). Cada um volta a travar só depois de passar na v7 sem nenhum alarme falso:

| Check | Conserto que falta |
|---|---|
| `1 a tela só troca onde o roteiro pede` | não ler o cartão do PerpetualMiner como mapa |
| `2 nenhuma frase do roteiro some do vídeo` | julgar a frase pelo sentido, não pela porcentagem de palavras-chave (paráfrase do dono e erro do Whisper não são defeito) |
| `2 mapa sem peça nova` | ignorar os sobrepostos aprovados |
| `fundo-unico` | ignorar os sobrepostos aprovados |

O grupo `piscada` já nasceu avisando: ele acusa a tela que muda e volta em até 10 quadros. A força da mudança não separa o defeito do movimento normal, por isso ele não trava. O limite de tempo dele cresce com o vídeo. Se passar do limite, ele para, mostra o que achou e diz até que minuto leu; o resto fica como não conferido.

## Tropeços na legenda

O `montar` procura na legenda uma lista curta de tropeços conhecidos (`scripts/video/montar/tropecos.py`) e avisa com o tempo e o trecho. A lista foi escrita a partir dos casos da v3, então não pega tropeço novo: quando o dono apontar um, ponha-o nela com um teste.

## Conferência curta do rascunho

`montar tudo --rascunho` roda no fim `conferir` só com os grupos `som` e `piscada`, mostra o resultado e o guarda em `trabalho/<nome do rascunho>/conferir.json`, de onde o `revisar` o leva para a página. Ela só avisa: erro ou demora de mais de 10 minutos (ou mais que a duração do vídeo, se ele for maior) não muda o resultado do `montar`, e o rascunho continua sem aprovação. `--sem-depois-conferir` desliga.

## Pausa na emenda das partes

O `juntar` mede a pausa na fala em cada emenda e avisa abaixo de 0,5 s. Só existe uma emenda medida até hoje, então a taxa de alarme falso não é conhecida.

## Nome na tela

O `preparar` lê o texto da tela de cada gravação que acabou de transcrever, uma vez, e guarda em `trabalho/fontes/<gravação>/texto-na-tela.json`, com permissão 600, porque ali fica todo o texto da tela. Gravação trocada, cortada ou estragada não vale como lida. Antes do render final, o `montar` avisa quando um trecho usado, com 1 segundo de sobra de cada lado, mostra um nome da lista sem cobertura, e diz quais gravações ainda não foram lidas.

O `pintar` só vale como cobertura onde o `montar` pinta: em tela de zoom `dono`, com a caixa toda dentro da área pintada e fora do recorte do dono. Em tela `quadro` ou `nenhum` ele não pinta nada: não use o trecho.

Gravação antiga ou com a transcrição reaproveitada (`palavras_de`) o `preparar` não lê: `python3 scripts/crew.py pesado -- python -m scripts.video nome-na-tela <gravação> --pasta <raiz>/trabalho/fontes`. A leitura leva mais ou menos a duração da gravação e para depois de 2 horas.

A lista fica fora do repositório, em `~/.config/video/nomes-na-tela.json` (ou no caminho de `VIDEO_NOMES_NA_TELA`): `{"nomes": ["..."], "python": "o Python com rapidocr_onnxruntime e cv2"}`. O aviso nunca repete o nome, e o erro não mostra caminho de arquivo, que pode conter o nome.

O que ele não vê: texto que fica menos de 1 segundo na tela, estrago na gravação que custe até 1,5 segundo de imagem, nome que a leitura errou por outra letra que não `l`, `1`, `|`, `!` ou `0`, e imagem posta por cima (`coberturas`, motion), mesmo feita a partir de uma gravação. Foi assim que o nome passou no vídeo inteiro v2. Para esse caso, rode `nome-na-tela` na gravação de onde a imagem saiu.

## Entradas da parte

O `conferir --parte` acha sozinho as entradas da parte quando o arquivo existe: `roteiro/soltas-<roteiro>.json` (`--soltas`), `roteiro/prosodia-<roteiro>.json` (`--prosodia`) e `roteiro/aprovado-<roteiro>.json` ou `video-dados/retro-respostas/aprovado-<roteiro>.json` (`--aprovado`), onde `<roteiro>` é o nome do arquivo do roteiro da parte (`parte-1`). O que o dono passa na linha de comando ou a lista de cortes aponta vale mais. O `entregar` recusa a versão cujo `conferir` deixou um check "não medido" por falta de `--prosodia`, `--soltas` ou `--aprovado`.

## Vídeo final sem conferir

O vigia do crew avisa o chief, uma vez por vídeo, quando um vídeo final passa de 4 h sem resultado do `conferir`, nem o de segundo plano (`trabalho/<versão>/depois/`) nem um rodado à mão. A idade conta do arquivo do vídeo. O aviso traz o comando que confere e grava o resultado. A cópia da pasta de trabalho para outra versão não repete o aviso.

Ele só vê o vídeo que o `montar` mandou conferir (`depois/pedido.json`): ficam de fora o final montado sem esse pedido e a pasta de trabalho renomeada. Um `conferir*.json` parcial, rodado à mão, conta como conferido.
