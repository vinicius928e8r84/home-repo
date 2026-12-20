# A lista de cortes (`partes/<parte>.json`)

Parte do [padrão de edição](padrao-de-edicao.md), seção 9.

Uma parte é um arquivo `partes/<parte>.json`. O `montar` nunca escolhe tomada: ele monta o que a lista diz.

Chaves da parte (o `montar` lê a lista de cortes pelo caminho dado, relativo à `--raiz`):

| Chave | O que é |
|---|---|
| `titulo`, `saida` | Nome da parte e arquivo final (por exemplo `parte-2-v2.mp4`). |
| `takes` (ou `trechos`) | Arquivo JSON com a lista de trechos, ou a própria lista. |
| `roteiro` | JSON do roteiro (`cenas` → `falas`), para a regra 2. |
| `gravacoes` | Padrões de arquivo com todas as gravações da parte, para a regra 2 achar frase gravada e não usada. |
| `faixa_mic` | Número da faixa de áudio do microfone no original. |
| `palavras_de` | Pasta com transcrições já feitas (opcional; sem ela o `preparar` transcreve). |
| `telas` | As telas da parte. Cada uma: `zoom` (`quadro`, `dono` ou `nenhum`), `legenda_x`, `zooms` e `ancora` (só se fugirem do padrão), `prova` (cor de fundo e caixa onde olhar, para a regra 1), `conta_como` (o mapa em tela cheia conta como o mapa). |
| `tela_padrao`, `tela_de` | Qual tela cada trecho mostra: por arquivo e intervalo de tempo. |
| `pintar` | Por arquivo, as caixas da moldura a pintar com a cor do fundo; na cobertura, as caixas do tldraw a apagar do mapa. |
| `ajustes` | Conserto de borda feito na montagem, sem mexer no arquivo de takes: `trecho` (número), `inicio` (confere que o trecho é o mesmo) e `muda` (as chaves a trocar). |
| `cenas` | Por número: `nome`, `telas` (a sequência que o roteiro pede), `revelar` (referência + elementos com `caixa` e deixa `na`), `nao_gravada`. |
| `coberturas` | Mapas em tela cheia: `cena`, deixas `de` e `ate`, `imagem`, `de_caixa`, `para_caixa`, `elementos`. |
| `destaques` | Palavras-chave que ficam em amarelo na legenda. |
| `prosodia` | Mapa de prosódia congelado (opcional): as palavras de `forte` de cada frase ficam em amarelo. Padrão: `prosodia.json` ao lado do `roteiro`. |
| `etiqueta_base`, `primeira_sem_etiqueta` | Numeração da etiqueta de cena; em `cenas`, `sem_etiqueta` tira a etiqueta de uma cena. |
| `musica` | Arquivo de música (opcional). |

Chaves de cada trecho: `arquivo` (o original 1080p), `inicio` e `fim` (segundos do original), `cena`, `texto` (a fala, como
deve aparecer na legenda), `emenda` (`.` fim de frase, `,` meio de frase, `#` fim de cena), `usar` (`false` guarda o trecho
sem montar), `tela` (só se fugir da regra de `tela_de`), `antes` (silêncio antes da primeira palavra, se não for 0,10 s), `inicio_fixo` (o começo vale a borda da lista, para fala anterior colada), `fala_fim` (fim da fala dado à mão), `cortar` (recortes por dentro do take, `[de, ate]` em segundos do original; `[de, ate, "colado"]` emenda no meio do som, sem folga nem tom de sala, só para gaguejo sem pausa nenhuma, como o “a, a, a” do trecho 30 da parte 1).

**Cena ainda não gravada**: a cena fica declarada com `nao_gravada: true` e os trechos de ponte ficam na lista com
`usar: false`. Quando a gravação chegar, basta acrescentar os trechos, pôr `usar: true` na ponte e tirar `nao_gravada`.
