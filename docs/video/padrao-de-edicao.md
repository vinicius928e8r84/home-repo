# Padrão de edição — vídeo "Software Factory"

Este é o padrão único de edição de todas as partes do vídeo. Quem aplica é o comando `montar` da ferramenta de vídeo
(`python -m scripts.video montar`, código em `scripts/video/montar/`). Os números daqui estão em um só arquivo de dados,
`scripts/video/montar/padrao.json` (seção 11), e cada parte é só uma lista de cortes em JSON (`partes/<parte>.json`).
Mudou o padrão, muda aqui e no `padrao.json`, e todas as partes saem iguais.

```
python -m scripts.video montar partes/parte-2.json preparar --raiz PASTA   # uma vez por original novo
python -m scripts.video montar partes/parte-2.json tudo --raiz PASTA       # regras, vídeo, legendas, som, final, lista, folhas
```

`PASTA` é a pasta de trabalho (padrão: a atual) e guarda `partes/`, `trabalho/` e `folhas/`; os originais, as imagens do mapa e as
transcrições ficam fora do git. Precisa de ffmpeg e de Python com numpy, scipy e Pillow; o `preparar`, de
`faster-whisper`.

## 1. As três regras do dono

Valem para todas as partes. O comando `regras` confere as três e grava `trabalho/<parte>/regras.md`; o comando `tudo`
para ali se houver violação (só segue com `--seguir`, e nesse caso as violações vão listadas em `notas.md`).

| # | Regra | Como o `montar` confere |
|---|---|---|
| 1 | **Nunca trocar do mapa para o terminal ou outra tela se o roteiro não pede.** | Cada cena declara em `telas` a sequência que o roteiro pede (por exemplo `["mapa"]` ou `["mapa", "vscode", "mapa"]`). O `montar` olha três quadros de cada trecho no original, reconhece a tela pela cor de fundo (`prova`) e compara a sequência que o corte mostra com a pedida. Tela a mais, tela a menos ou tela diferente da declarada é violação. Quando a gravação mostra a tela errada, o trecho só passa se estiver coberto pelo mapa em tela cheia (seção 5). |
| 2 | **Nenhuma frase gravada do roteiro pode sumir.** | Cada frase do roteiro é procurada no corte pelas palavras de conteúdo (o dono fala do jeito dele: conta como dita com 60% ou mais dessas palavras). A frase que falta é procurada em todas as gravações da mesma cena. Se foi gravada e não está no corte, é violação. Se nunca foi dita assim em nenhuma gravação, vira aviso ("sem gravação igual"). |
| 3 | **Nunca cortar antes de ele concluir a frase: 0,15 s de folga depois da última palavra e 0,10 s antes da primeira.** | O começo e o fim da fala são medidos no nível do microfone, não na transcrição. Se a lista termina com menos de 0,15 s de folga, o `montar` estende a borda na mesma tomada e avisa ("borda estendida"); se a gravação não tem os 0,15 s de silêncio, completa com tom de sala (seção 3) e avisa. É violação quando não dá para estender: a lista emenda no meio da frase com a fala em curso, a fala seguinte vem colada, ou a borda é fixa e tem menos de 0,15 s. Um começo com menos de 0,10 s, porque a gravação não tem, não é violação para o `montar`: vai listado como "começo curto" (o `conferir` o reprova). Os cortes de pausa dentro de uma tomada seguem a mesma folga. |

O `montar` nunca troca uma tomada por outra: ele só estende bordas dentro da mesma tomada. Troca de tomada é decisão de quem
escolhe os takes.

Regras 4 e 5, recorte por dentro e motion: [`padrao-de-motion.md`](padrao-de-motion.md).

## 2. Fontes e qualidade

- A imagem e o som vêm **só dos originais 1080p** (`sf-v3 AAAA-MM-DD HH-MM-SS.mp4`). Proxy 480p, prévia ou corte anterior
  nunca entram no vídeo final. Os tempos da lista de cortes são os do original.
- O som é a faixa do microfone do original (`faixa_mic`), sem o som do computador.
- Cada peça é gravada **sem perda** (x264 `-qp 0`) em `trabalho/<parte>/clipes/`. Há **uma única codificação final**.
- Final: 1920x1080, 30 quadros por segundo, libx264 `slow`, CRF 14, `tune film`, perfil high, BT.709; áudio AAC 320 kbps,
  48 kHz; `+faststart`. Volume em **-14 LUFS**, pico abaixo de -1 dBFS.
- O ffmpeg roda com `nice -n 19` e 2 fios (`codificacao.fios` nos clipes, `codificacao.fios_final` na codificação final). A cópia de segurança do script antigo usava 4 fios na codificação final; o x264 gera bits um pouco diferentes com outro número de fios (mesma imagem: 60,8 dB de PSNR entre 2 e 4 fios na amostra da parte 1), por isso o padrão ficou em 2, dentro do limite da VPS.
- O comando `final` confere com `ffprobe` que a saída tem 1920x1080 e mede o volume; se não tiver, falha.

## 3. Ritmo

- **Velocidade**: por trecho, de 1,00x a 1,30x, com a voz no mesmo tom.
- **Começo de trecho**: 0,10 s de silêncio antes da primeira palavra (`ritmo.pre`). Um trecho pode pedir outro
  valor com `antes`. A segunda metade de uma emenda de tentativas diferentes usa pelo menos 0,10 s (`ritmo.emenda_antes`). Se a
  gravação não tem esses 0,10 s (a sílaba anterior vem colada), entra o silêncio que houver, sem a sílaba anterior, e o
  `regras.md` lista o "começo curto".
- **Fim de trecho**: 0,15 s depois da última palavra (regra 3); mais 0,15 s no fim de uma cena e mais 0,50 s no fim do vídeo.
  Se a gravação tem menos silêncio que isso antes da fala seguinte, a imagem segue a gravação e o som do que falta é **tom de
  sala** do próprio original: um trecho quieto da mesma gravação, procurado a até 60 s do corte (depois a até 600 s, depois em
  toda a gravação), com 15 ms de transição, sem pegar a sílaba seguinte. O tom nunca vem de outra gravação, e um estalo solto
  (menos de 30 ms) depois da fala não conta como sílaba vizinha. Esses números são `som.tom_de_sala`. O
  som corta na hora exata do começo e do fim, e a imagem no quadro (1/30 s).
- **Pausas dentro da tomada**: o silêncio é medido no microfone (RMS de 30 ms, 25 dB abaixo da mediana da fala), não pelas
  palavras do Whisper. Hesitação fica com 0,20 s (0,11 + 0,09 s), fim de frase com 0,25 s (0,15 + 0,10),
  pergunta 0,70 s. O corte só cai onde nenhum quadro de 10 ms passa de −47 dB: só silêncio some.
  Cai onde o rosto está mais parado; se o salto aparece, a troca de zoom o esconde. Depois de fim de frase o
  corte é **L** (o silêncio do original continua sobre o próximo plano); depois de hesitação, **J** (o silêncio do próximo
  plano chega antes, sobre a cauda do anterior).
- **Transição**: corte seco. Entre cenas, um whoosh curto (seção 8) e a etiqueta de cena. Sem fusão, sem deslizar.

## 4. Zoom

- O quadro alterna entre **100% e 112%** a cada tomada nova e nos começos de frase. Dentro de uma tomada o zoom só troca
  num corte de fim de frase, e só se o plano anterior durou 3,0 s ou mais e sobra 1,8 s ou mais.
- **Câmera ou tela inteira** (`zoom: "quadro"`): o zoom é no quadro todo, puxando para o canto da câmera (âncora 85%, 85%).
  Uma tela pode ter o seu par de zooms e a sua âncora (`zooms`, `ancora`): a câmera sozinha da abertura da parte 1 usa
  125% e 138% presos ao topo, como no corte-3, para o texto que o OBS gravou no peito ("using droi") ficar fora do quadro.
- **Mapa gravado com o dono no canto** (`zoom: "dono"`): o mapa nunca se mexe; fica em 100%. Só o recorte do dono cresce
  para 112%, e só quando o recorte ampliado não tapa o desenho (até 400 px de traço). O `montar` acha o dono sozinho em cada
  tomada, pelo movimento.
- **Mapa em tela cheia** (`zoom: "nenhum"`): o movimento é o avanço lento da seção 5.

## 5. Mapa: quando gravado, quando em tela cheia

- **Mapa gravado** (o tldraw na gravação, com o dono no canto): é o padrão sempre que a gravação mostra o mapa que o
  roteiro pede. A moldura do navegador e os botões do tldraw são pintados com a cor do fundo (`pintar`).
- **Mapa em tela cheia** (`coberturas`): a imagem exportada do mapa (`mapa.png`) enche a tela, sem o dono. Usa-se só em dois
  casos: quando a gravação mostra outra coisa que o roteiro não pede (terminal, outra janela) e o roteiro pede o mapa
  (regra 1); ou quando o roteiro pede um detalhe do mapa que na gravação ficou pequeno demais para ler.
- No mapa em tela cheia o quadro entra em até 116% do tamanho que caberia, e **avança 3,5%** devagar, da caixa de partida
  à de chegada, do começo ao fim do trecho. Os 190 px de baixo ficam livres para a legenda.
- A cobertura começa 0,10 s antes da palavra de entrada e acaba 0,25 s depois da palavra de saída (ou no fim da cena)
  (`zoom.cobertura_antes` e `zoom.cobertura_depois`).
- Câmera em tela cheia só onde o roteiro pede "só eu" (a abertura).

## 6. Revelação progressiva

A informação do mapa aparece aos poucos, no ritmo da fala: **o que aparece é o próprio desenho do mapa**.

Em 16/12 o dono pediu a mistura: a revelação do mapa, descrita aqui, mais o motion design do corte 3 (etiquetas, as três
partes se juntando, o cartão de crédito), que este padrão tinha deixado de fora. As animações aprovadas estão em
`roteiro/aprovado.json` ([`aprovado.md`](aprovado.md)) e a regra é a 14 de [`estilo.md`](estilo.md). O `montar` ainda não as
desenha; a trava `animacao-aprovada` de [`travas/retro-imagem.md`](travas/retro-imagem.md) reprova a edição que sai sem elas.

- Cada elemento do desenho (título, caixa, seta, linha de texto) tem uma caixa e uma **deixa**: as palavras da fala em que
  ele entra. Antes da deixa o elemento fica **oculto** (coberto pela cor exata do fundo) ou **apagado** (22% do brilho,
  para quando o conjunto precisa estar à vista e uma parte ganha destaque depois).
- O elemento entra em **0,38 s**, começando 0,10 s antes da palavra. Depois que entrou, fica até o fim da cena.
- O título do quadro está sempre à vista desde o começo da cena. O resto entra na ordem em que o dono fala, não na ordem
  do desenho.
- Vale igual no mapa gravado e no mapa em tela cheia: a mesma deixa serve para os dois, então um elemento não some nem
  reaparece quando a imagem troca.
- No mapa gravado, as caixas são desenhadas uma vez, sobre um quadro de referência da cena. Em cada tomada o `montar` mede
  quanto o desenho está deslocado em relação à referência (nota de encaixe de 0 a 1) e leva as caixas junto. Com nota
  abaixo de 0,55 (`revelacao.nota_minima`) a tomada fica sem revelação (tudo à vista), para nunca tapar o lugar errado. As caixas nunca passam por
  cima do dono.

## 7. Legenda e etiqueta de cena

**Legenda** (a fala, em inglês):

- **Blocos de frase em uma linha só, nunca duas** (regra do dono de 16/12), de no máximo **592 px** (`legenda.largura_max`), centrado na tela (cabe no corte vertical 9:16, 664 a 1.256 px) e, com o dono no canto, à esquerda da caixa dele (margens da #278). O bloco aparece de uma vez e fica parado. `legenda_largura.py` mede o texto na fonte do padrão; palavra que não cabe sozinha para o `montar`; o `conferir` reprova `\N` e bloco mais largo.
- Cada bloco fica **no mínimo 1,10 s** na tela (`legenda.minimo`) e continua 0,45 s depois da última palavra; só some antes se o próximo chegar, e então o piso é de **0,40 s** (`legenda.piso`, decisão do chief de 18/12: antes 0,80 s). Abaixo do piso o bloco junta ao vizinho se couber; senão o `montar` para. Pausa de 0,70 s ou mais apaga a legenda.
- A quebra prefere pontuação e evita terminar em palavra fraca ("the", "of", "and"...).
- Fonte **Shantell Sans Bold, 46 px**, contorno preto de 2,5 px e sombra de 3 px; entrada de 0,08 s e saída de 0,06 s. **Karaokê** (`\k`): palavra ainda não dita em cinza (168), branca quando dita.
- Posição: embaixo, a 70 px da borda, centrada na faixa livre.
- **Uma só cor de destaque**: amarelo (250, 204, 56, `\1c`) nos números, nas `destaques` da parte e na **palavra forte** de cada frase, do mapa de prosódia congelado (`prosodia.json`). Sem mapa, a legenda sai sem a palavra forte; mapa pedido que não existe é erro.

**Etiqueta de cena = rodapé de capítulo** (`rodape.py`): número em Shantell Sans Bold 120 px roxo (`violet` de `mapa/estilo.json`), nome em 72 px ao lado e risco roxo à mão por baixo (0,4 s), sem caixa. De 0,10 s a 3,10 s de cada cena, com entrada de 0,20 s e saída de 0,30 s; numeração contínua (`etiqueta_base`); `primeira_sem_etiqueta` pula a primeira cena. O lugar é escolhido por cena, fora do texto do mapa (`rodape_lugar.py`).

Cores do mapa: fundo (12,12,12), branco (242,242,242), cinza (147,152,176), roxo (174,62,201), laranja (247,103,7), verde (9,146,104), vermelho (224,49,49), azul (79,114,252). Fontes em `scripts/video/fontes-tipo/`. Detalhes: [`legenda-e-etiqueta.md`](legenda-e-etiqueta.md).

## 8. Som: voz, música e efeitos

- **Voz**: cada tomada é levada ao mesmo nível antes do tratamento (ganho de até ±15 dB), para gravações de dias
  diferentes soarem iguais. Tratamento: corte abaixo de 80 Hz, redução de ruído, equalização (+2,5 dB em 125 Hz, -3,5 dB
  em 360 Hz, +2,5 dB em 3,4 kHz, +3 dB acima de 8,5 kHz), compressor 2,5:1, de-esser e limitador em -2,5 dB.
- **Música**: baixa e contínua, **21 dB abaixo da voz** (voz em -14,5 LUFS, música em -35,5 LUFS), com entrada de 2 s e
  saída de 2,5 s. A faixa do padrão é **Deliberate Thought, de Kevin MacLeod** (`musica/Deliberate-Thought.mp3`, CC BY 4.0); o `montar` a usa se o arquivo existir e põe o crédito no log. Outra faixa: `musica` da parte; sem arquivo, base sintética.
- **Efeito**: um whoosh curto e discreto (pico 0,22) em cada troca de cena, começando 0,30 s antes do corte. Nenhum outro
  efeito sonoro.
- **Mistura final**: -14,0 LUFS.

## 9. A lista de cortes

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

## 10. Conferência antes de entregar

1. `regras`: zero violações, ou cada violação listada em `notas.md` para decisão.
2. `folha`: folhas de contato em `folhas/<parte>/` (um quadro a cada 2 s; 5 s se o vídeo passa de 120 s); olhar zoom, legenda, etiqueta e revelação.
3. `final` imprime resolução, taxa e volume: tem de dar 1920x1080, 30 quadros por segundo e -14 LUFS (±0,3).
4. `lista`: `<saida>-lista-de-cortes.md` com o arquivo de origem de cada trecho.

## 11. Onde fica cada número

Tudo o que é número do padrão está em `scripts/video/montar/padrao.json`; as constantes de edição não ficam espalhadas no código. Seções do arquivo:

| Seção do `padrao.json` | O que define | Seção deste texto |
|---|---|---|
| `quadro` | 1920x1080, 30 quadros por segundo, áudio a 48 kHz | 2 |
| `ritmo` | velocidade por trecho, folga de 0,15 s, silêncio antes (0,10 s), fim de cena e de vídeo, pausas encurtadas | 1, 3 |
| `zoom` | níveis 100% e 112%, âncora, avanço e janela (0,10 s antes, 0,25 s depois) do mapa em tela cheia, rodapé livre, limite de traço sob o dono | 4, 5 |
| `revelacao` | duração de 0,38 s, adianto de 0,10 s, brilho do elemento apagado (22%), nota mínima do encaixe (0,55) | 6 |
| `regras` | cobertura mínima de 60% da regra 2 e o tamanho da janela de busca da frase | 1 |
| `folha` | passo da folha de contato (2 s; 5 s quando o vídeo passa de 120 s) | 10 |
| `legenda` | tempo mínimo e piso na tela, fonte (e o arquivo dela, que mede a largura), contorno, margens, sombra, cor de destaque, palavras fracas e números | 7 |
| `etiqueta` | fonte, cor roxa, margens, entrada, saída, duração | 7 |
| `som` | níveis da voz e da música, ganhos por tomada, tom de sala (transição de 15 ms, raios de 60 s, 600 s e toda a gravação), rampas da borda do som, whoosh, filtros de voz, limitador, base da música gerada | 8 |
| `codificacao` | fios, clipes por vez, parâmetros do x264 sem perda e do final, áudio AAC | 2 |

## 12. Código

O código do `montar` fica em `scripts/video/montar/`, em módulos pequenos (cada um com no máximo 20.000 bytes): `padrao` (lê o
`padrao.json`), `parte` e `fonte` (lista de cortes e originais), `medida` e `texto` (fim da fala no nível do microfone, frases),
`tempo`, `plano` e `cobertura` (peças, zoom, ritmo, mapa em tela cheia), `geo`, `filtro` e `revelacao` (dono, desenho e
revelação no mapa gravado), `video`, `legenda`, `legenda_largura`, `ass`, `som`, `audio`, `final` (clipes sem perda, legendas, som e codificação),
`frases`, `telas`, `parado`, `pecas` e `regras` (as regras), os `motion*` e `desenho`, `relatorio` (lista de cortes e folhas), `preparar` e `comando`.

Para trocar um número numa execução, `--padrao ARQ.json` com só as chaves a trocar:
`{"ritmo": {"pre": 0.08}}`.

A lista `amostra-parte-1` gera o mesmo `amostra-parte-1.mp4` bit a bit que o `montar.py` antigo (sha256 `b86613838f8f…`);
as regras novas mudam de propósito os trechos que tocam.

## 13. Fontes de tipo

As fontes da legenda e da etiqueta estão em `scripts/video/fontes-tipo/`: Shantell Sans Bold (legenda e etiqueta; instância estática de `ShantellSans.ttf`, OFL com nome reservado, por isso a instância leva o nome "Shantell Sans Bold" e não é vendida sozinha), Noto Sans ExtraBold/Medium (usadas antes) e
SemiBold (folha de contato), versão 2.015, Copyright 2022 The Noto Project Authors, sob a **SIL Open Font License 1.1** (texto em
`scripts/video/fontes-tipo/OFL.txt`). A licença permite redistribuí-las junto com o programa, sem vendê-las sozinhas. Black e Regular, que a cópia de segurança também trazia, nunca são usadas e ficaram de fora.
