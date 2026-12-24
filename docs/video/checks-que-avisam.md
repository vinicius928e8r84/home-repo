# Checks que só avisam e entradas da parte

## Check que só avisa, e quando volta a travar

Regra do dono: um alarme falso nunca fica num check que bloqueia. Estes quatro só deram alarme falso na v7 e hoje **avisam** (não mudam o código de saída do `conferir`). Cada um volta a travar só depois de passar na v7 sem nenhum alarme falso:

| Check | Conserto que falta |
|---|---|
| `1 a tela só troca onde o roteiro pede` | não ler o cartão do PerpetualMiner como mapa |
| `2 nenhuma frase do roteiro some do vídeo` | julgar a frase pelo sentido, não pela porcentagem de palavras-chave (paráfrase do dono e erro do Whisper não são defeito) |
| `2 mapa sem peça nova` | ignorar os sobrepostos aprovados |
| `fundo-unico` | ignorar os sobrepostos aprovados |

## Nome na tela

O `preparar` lê o texto da tela de cada gravação que acabou de transcrever, uma vez, e guarda em `trabalho/fontes/<gravação>/texto-na-tela.json`. Antes do render final, o `montar` avisa quando um trecho usado mostra um nome da lista sem o `pintar` cobrir a caixa toda, e diz quais gravações ainda não foram lidas. Gravação antiga: `nome-na-tela <gravação> --pasta <raiz>/trabalho/fontes`.

A lista fica fora do repositório, em `~/.config/video/nomes-na-tela.json` (ou no caminho de `VIDEO_NOMES_NA_TELA`): `{"nomes": ["..."], "python": "o Python com rapidocr_onnxruntime e cv2"}`. O aviso nunca repete o nome.

O que ele não vê: texto que fica menos de 1 segundo na tela, nome que a leitura errou por outra letra que não `l`, `1`, `|`, `!` ou `0`, e imagem posta por cima (`coberturas`, motion), que não vem de gravação.

## Entradas da parte

O `conferir --parte` acha sozinho as entradas da parte quando o arquivo existe: `roteiro/soltas-<roteiro>.json` (`--soltas`), `roteiro/prosodia-<roteiro>.json` (`--prosodia`) e `roteiro/aprovado-<roteiro>.json` ou `video-dados/retro-respostas/aprovado-<roteiro>.json` (`--aprovado`), onde `<roteiro>` é o nome do arquivo do roteiro da parte (`parte-1`). O que o dono passa na linha de comando ou a lista de cortes aponta vale mais. O `entregar` recusa a versão cujo `conferir` deixou um check "não medido" por falta de `--prosodia`, `--soltas` ou `--aprovado`.
