# As travas de cada etapa

Uma trava é uma checagem que roda por código, reprova sozinha, para a etapa e diz o conserto. O dono pediu em 16/12 travas em todas as etapas, com a prosódia como eixo (`/home/factory/video-dados/retro-respostas/checagens-video-1612.md`). O processo está em [`processo.md`](processo.md); aqui fica a lista do que cada comando confere.

## O que vale para todas

- **Script, sem IA.** A checagem de 30 segundos e toda trava de fala, de prosódia e de imagem rodam na máquina, sem chamar modelo: transcrição local (faster-whisper), alinhamento por palavra, e altura, energia e duração da voz (Praat, pela biblioteca parselmouth). Custam zero token e US$0 por tomada.
- **Contra o mapa congelado.** A prosódia é comparada com `roteiro/prosodia.json`, o mapa que a IA propôs uma vez e o dono aprovou. A trava não pede opinião a ninguém.
- **A mesma conta em toda etapa.** `medir` calcula as medidas do ensaio, da gravação, dos takes e do vídeo pronto. Os campos estão em [`registro.md`](registro.md).
- **Limite é valor de partida.** O número que separa verde de vermelho sai da primeira medição e é acertado com o ouvido do dono.

## A prosódia, medida por script

| O que o mapa marca | O que o script mede na fala | Campo |
|---|---|---|
| A palavra forte | O pico de altura dela contra a linha de declinação da frase (a altura cai ao longo da frase) e as vizinhas, mais um apoio: energia de pico ou duração acima das vizinhas | `enfase_pct` |
| Os blocos e as pausas | Se cada fronteira de bloco teve pausa (falta de pausa conta contra) e se não houve pausa dentro de um bloco | `pausas_no_lugar_pct` |
| A entonação do fim | Se a altura da voz subiu ou desceu no fim da frase, como marcado | `contorno_pct` |
| A voz que varia | A faixa de tom da frase, em semitons | `tom_faixa_st` |
| O ritmo | Palavras por minuto | `ppm` |

As cinco medidas dão a cor da frase: verde, amarela ou vermelha.

**A cor da prosódia é aviso, não trava, até a calibração do dono.** A frase de cima ("a trava reprova sozinha e para a etapa") não vale para ela. Enquanto os limiares são provisórios, `medir --prosodia` mostra as frases amarelas e vermelhas e a medida de cada uma, e sai com código 0 mesmo com frase vermelha. Só falha (código 1 ou 2) por causa que não é a cor: sem palavras ditas (`ppm` nulo), arquivo que não existe ou mapa mudado depois de aprovado. A cor vira trava quando o dono calibrar os limiares com tomadas reais e disser que passou.

**Os limiares são provisórios.** Todos os números da prosódia (margem da palavra forte, piso das pausas de bloco, subida e descida do fim, faixa de tom, ritmo, pontos de cada cor) ficam num arquivo só, [`scripts/video/prosodia-limiares.json`](../../scripts/video/prosodia-limiares.json). São provisórios até a calibração do dono, com o ouvido dele sobre tomadas reais. Cada resultado do `medir` grava os limiares que usou (`limiares`), para comparar a medida de antes e a de depois de uma calibração.

A emoção marcada no mapa não tem medida própria. O script mede o que a carrega (a faixa de tom, a energia, o ritmo), e o resto fica com o ouvido do dono, nos 10 trechos de 5 s de cada parte.

## 2 Roteiro e mapa: `voz`

- Frase de até 25 palavras.
- Duração estimada do roteiro, a 150 a 165 palavras por minuto, dentro da meta da parte.
- Gramática: "a" e "an", o "s" do verbo e do plural, o tempo do verbo. Cada erro sai com a sugestão.
- Tom de conversa: contrações, perguntas, "you", frases curtas. Acusa a frase com cara de apresentação.
- Mapa de prosódia completo em toda frase escrita. Falta de palavra forte, de blocos, de entonação ou de emoção reprova.
- Todo termo difícil com dica de pronúncia e saída segura.
- Toda frase diz a tela que mostra (mapa, câmera ou terminal), e a peça do mapa em passos que ela pede existe.

## 3 Ensaio: a página de ensaio

- A página só abre quando toda frase tem as fatias 1 a 6 do áudio modelo (a palavra, três palavras, o bloco, a frase isolada, as palavras fortes, os três jeitos).
- Cada fatia começa e termina no limite de uma palavra, pelo alinhamento, sem partir sílaba.
- Cada tentativa é medida contra o mapa e vira uma linha do registro.

## 4 Gravação: `cena` e `inventario`

Antes da primeira tomada:

- OBS na cena certa, em 1080p e 30 quadros, com o nome do arquivo no padrão.
- Microfone ativo e câmera com imagem.
- 10 s de teste: ruído de fundo, volume e estouro do som.
- Espaço livre no disco.

Depois de cada tomada, em até 30 s:

- Cobertura: cada frase escrita da cena tem uma tentativa completa.
- Prosódia de cada frase contra o mapa, com a cor da frase e a lista das vermelhas para regravar.
- Articulação: os termos difíceis, e as palavras do roteiro que a máquina ouviu como outra, separadas em consoante final, vogal e terminação.
- Imagem e som: sem quadro preto nem parado, som e imagem juntos, a tela esperada, o microfone só com a voz do dono.
- No máximo 3 tomadas por cena. No lado ponto a ponto do teste do jeito de gravar, 3 por ponto.

No carimbo da sessão:

- Cada arquivo com duração e sha256, e a cópia confirmada.
- Uma linha do registro por tentativa.
- A cobertura do roteiro na sessão e a lista do que regravar.

## 5 Takes: `checar`

- As 3 regras do dono: a tela só troca quando o roteiro pede; toda frase gravada está no corte; 0,15 s de folga antes da primeira palavra e 0,30 s depois da última, medidos no som.
- Toda fala de `soltas`, em `roteiro/aprovado.json`, tem escolha, como as frases do roteiro (a construir com `nada-some`).
- O som logo depois do fim de cada trecho não traz a cauda da frase (`ultima-palavra`, roda no `conferir`, grupo `regras`).
- Toda frase tem escolha, e nenhum trecho cai sobre outro.
- A duração do trecho combina com o número de palavras.
- Desempate por prosódia: entre tentativas completas, a escolhida é a de melhor prosódia, ou o motivo diz por que não.
- A frase difícil foi pedida duas vezes, e as duas respostas batem. Frase acusada volta ao Neon com o motivo; reprovada de novo, vai ao dono ou para `regravar.md`.
- Emenda: cada trecho termina com a palavra inteira, a junção cai numa pausa, e os dois trechos mostram a mesma tela.
- Auditoria: letra que existe, trecho dentro da tentativa, pedido respondido, número com origem no registro.

## 6 Edição e 7 Revisão: `montar` e `conferir`

`montar` para se as 3 regras do dono falham, com as duas folgas da regra 3, ou se falham as duas regras de ritmo da imagem (tela parada sem o dono; mapa com o dono no canto sem peça nova, última peça de um motion com pouco tempo em tela, motion em tela cheia demais na cena), com os limiares de [`limiares.md`](limiares.md). As contas estão no [padrão de motion](padrao-de-motion.md). `conferir` roda no vídeo pronto:

- As 3 regras do dono, de novo, com as duas folgas medidas no som do vídeo.
- Só os originais em 1080p entram, nunca a cópia leve.
- Uma compressão só, no padrão do dono. A trava confere o que dá para ler no arquivo, pelo ffprobe:
  - imagem h264, perfil High, 1920×1080 a 30 quadros;
  - na linha de opções que o x264 grava no arquivo, `crf=14.0`, os valores do `slow` (`subme=8`, `ref=5`, `trellis=2`, `rc_lookahead=50`) e os do `tune film` (`deblock=1:-1:-1`, `psy_rd=1.00:0.15`);
  - som AAC estéreo a 48 kHz, com taxa medida de pelo menos 256k. A taxa lida fica abaixo da pedida: 320k pedidos deram 275k lidos em 30 s do som do corte 3. Os 320k são conferidos no comando de `montar`, gravado no registro.
- Som: voz em -14 LUFS, com 1 de tolerância, medidos no arquivo; pico abaixo de -1 dBFS; sem salto de volume entre um trecho e o seguinte (um trecho todo baixo, ou mudo por mais de 1 s, também reprova).
- Som e imagem com menos de 40 ms de diferença em cada trecho. O `conferir` mede também o início de cada faixa no arquivo (`start_time`): som atrasado por `-itsoffset` ou por lista de edição reprova mesmo que as amostras estejam no lugar, e a conta do som do vídeo já leva esse atraso.
- Emenda sem estalo no som e sem pulo na imagem.
- Legenda igual à fala, palavra por palavra, com a palavra forte do mapa em destaque, e cada bloco em uma linha só (`legenda-uma-linha`, abaixo).
- Nenhum anúncio de tomada sobrou; nenhum quadro preto nem imagem congelada (imagem inteira igual por 2 s ou mais, com o rosto no canto do mapa também).
- Ritmo: a imagem não passa do limiar de tela do dono sem mudar, e cada peça do mapa entra na palavra dela. A troca da legenda não conta como mudança (`tela-parada`, a construir, #211; o `montar` já recusa pelo plano, `montar-tela-parada`).
- Velocidade: até 165 palavras por minuto, aceleração de até 1,09 vez, e a faixa de tom da voz igual à da gravação.
- Cada regra em vigor de [`estilo.md`](estilo.md).
- O relatório de prosódia do vídeo: palavras fortes acertadas, trechos monótonos, pausas, e os 10 trechos para o ouvido do dono.

### Como rodar `conferir`

```
python -m scripts.video conferir parte-1.mp4 --parte partes/parte-1.json --raiz . \
    --prosodia roteiro/prosodia.json --trechos trechos/ --relatorio relatorio.md --saida relatorio.json
```

- Sai com 0 se nenhuma trava reprova, 1 se alguma reprova, 2 se falta arquivo. Cada linha do relatório diz o que passou, o que reprovou e o que ficou sem medida (por exemplo, sem `--parte` não há como saber o original de cada peça).
- Os limites ficam em `scripts/video/conferir/limites.json`, não no código. A lista de cortes (`--parte`) é a mesma do `montar`: dela vêm as trocas de tela, as peças e as palavras esperadas.
- Estilo 6 (pausa depois da âncora) ainda não é medida: o `conferir` a lista como não medida até a issue #208. Estilo 8 (etiqueta de cena) é trava: a caixa roxa tem de aparecer no canto em toda cena que o `montar` põe etiqueta.
- `--so compressao,som,regras,sincronia,estilo,fala,prosodia` roda só os grupos pedidos. `--ouvido arquivo.json` guarda a transcrição do vídeo (a parte demorada) e a reaproveita nas rodadas seguintes.
- A folga de fim vale em todo corte, também no meio da frase (emenda `,`): o corte que deixa a fala colada reprova; só não vale onde o trecho seguinte continua a mesma gravação sem cortar nada. O tom de sala listado é o que o vídeo tem de fato (todo fim que ganhou enxerto, com os segundos).
- As duas folgas da regra 3 são trava: 0,30 s depois da última palavra e 0,15 s antes da primeira, medidas no som do vídeo e no que o `montar` sabe da gravação (`pre_plano`). Começo com menos de 0,15 s reprova e vai listado com a minutagem; o `montar` só o lista como "começo curto", o `conferir` o reprova. Folga de fim completada com tom de sala do próprio original passa e vem listada.
- Só a cor da prosódia é aviso. O trecho repetido na fala (estilo 7) é trava: reprova a sequência de 7 palavras dita duas vezes.
- As travas que o `conferir` já roda estão em [`regras.json`](regras.json), cada uma com o teste de mutante dela em `scripts/video/conferir/test_mutantes.py` (nome `test_mutante_…`): troca de tela, frase do roteiro, as duas folgas, a cauda da última palavra (`ultima-palavra`, no grupo `regras`: lê o som do microfone do original, `trabalho/fontes/*/db10ms.npy`, logo depois do fim de cada trecho), compressão, volume e pico, salto de volume, sincronia e trecho repetido. O teste estraga a entrada e exige que a trava reprove, e que não vire aviso.
- Ainda não medido, com issue: tela parada fora da faixa da legenda (#211), legenda de uma linha só (#214, hoje confere até 2 linhas), pausa depois da âncora (#208). As outras travas de [`travas-retro.md`](travas-retro.md) seguem a construir, cada uma na sua issue.
- `--trechos pasta/` corta os 10 trechos de 5 s para o ouvido do dono.
- Gasta zero token de IA. O que pesa (Whisper, ffmpeg) roda com `nice -n 19` e no máximo 2 threads.

### As travas do `montar` que já rodam

O `montar` recusa antes de gravar: `regras` conta as violações e o `tudo` para com "ha violacao das regras do dono". Cada trava está em [`regras.json`](regras.json) com o teste de mutante dela, em `scripts/video/montar/test_travas.py`; o teste passa pela montagem inteira (o comando `tudo`, `blocos` da legenda, o corte do microfone), não só pela conta. A medida no vídeo pronto continua a construir no `conferir`, na issue de cada trava de [`travas-retro.md`](travas-retro.md).

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `montar-tela-parada` (#226) | O vídeo é gravado com a imagem parada sem o dono, ou com o mapa sem peça nova e o dono no canto | No plano de cortes: o maior tempo sem peça nova no mapa em tela cheia e no painel de motion (regra 4), e no mapa com o dono no canto (regra 5) | Os limiares de tela e de mapa de [`limiares.md`](limiares.md) | Logo abaixo de cada limiar o `tudo` grava; logo acima, `regras` sai com 1, o `tudo` para e nada é gravado. Morrem: `regras()` sem a regra 4 ou sem a 5, o `tudo` que não para, os dois limiares afrouxados (`test_mutante_tela_parada_e_mapa_sem_peca_param_a_montagem`) |
| `montar-ritmo-das-pecas` (#226) | A última peça de um motion some rápido demais, ou o motion em tela cheia toma a cena | No plano: o tempo de tela da última peça de cada motion e a parte de cada cena com painel de motion sem o mapa de fundo | Os limiares de última peça e de motion em tela cheia de [`limiares.md`](limiares.md) | Dentro do limiar o `tudo` grava; fora dele, para. Morrem: `regra_pecas` sem uma das duas contas e os dois limiares afrouxados (`test_mutante_ultima_peca_e_motion_em_tela_cheia_param_a_montagem`) |
| `montar-legenda-uma-linha` (#226) | A legenda sai em duas linhas, ou com uma linha que não cabe na tela | Cada bloco que `blocos` devolve: sem quebra de linha e com até `legenda.bloco` caracteres | Uma linha de até 28 caracteres | A frase longa sai em blocos de uma linha; a palavra que sozinha passa da linha (um link) para a montagem com o nome dela, em vez de ficar em laço sem fim. Morrem: o teto afrouxado, a divisão sem o teto e sem o erro (`test_mutante_legenda_em_uma_linha_de_ate_28_caracteres`) |
| `montar-legenda-que-se-le` (#226) | Um bloco fica na tela tão pouco que não dá para ler (na v3, dois saíam com duração negativa: as palavras vinham fora de ordem) | O tempo de tela de cada bloco, depois de acertados os fins | `legenda.na_tela_minimo`, 0,25 s | Bloco de 0,30 s passa; de 0,20 s e de duração negativa param a montagem. Morrem: `blocos` sem a conferência e o mínimo em zero (`test_mutante_bloco_que_nao_da_para_ler_para_a_montagem`) |
| `montar-recorte-por-dentro` (#226) | O recorte por dentro do take deixa um degrau de volume ou um clique na emenda | No som cortado do trecho com `recorte`: o volume do tom de sala que completa a folga contra o da sala em volta, e o maior degrau entre duas amostras, da rampa ao fim do tom, contra o que o original aceita (o da sala do original fora do tom colado, no mínimo o de `piso`, mais o da fala nos `janela_fala` s antes da rampa, na proporção que a rampa ainda leva) | `som.tom_de_sala`: `volume` 6 dB (abaixo de `piso` não se ouve), `clique` 1 vez, `janela_fala` 0,02 s, `percentil_sala` 95 | O recorte com a sala do lugar passa; o tom de sala 12 dB acima ou mudo, o corte seco de 0,2 e o estalo de 0,1 (na emenda, 1 ms depois dela ou no começo da rampa) reprovam, mesmo com uma rajada de fala 0,4 s antes; sem silêncio perto do recorte ou sem `fala_fim` é recusado. Morrem: as duas contas, os quatro limites, a rampa, a janela da emenda, a janela da fala (peça inteira, 200 ms), a régua da sala (nunca o tom colado) e o ramo sem silêncio (`test_mutante_recorte_com_volume_casado_e_sem_clique`) |

### As travas do `conferir` que já rodam

Cada uma está em [`regras.json`](regras.json) com o teste de mutante dela; o teste roda no CI e reprova se a trava virar aviso, for desligada ou deixar passar o defeito.

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `conferir-troca-de-tela` (#207) | O vídeo troca do mapa para o terminal, ou para outra tela, onde o roteiro não pede | A tela de cada trecho do vídeo pronto contra a tela que a lista de cortes e o roteiro pedem naquele tempo | Nenhuma troca de tela fora do tempo que o roteiro pede | A troca na hora certa passa; a mesma troca 16 s depois, a troca que o roteiro pede e não acontece e a violação da lista de cortes reprovam (`test_mutante_troca_de_tela_fora_do_roteiro`) |
| `conferir-frase-do-roteiro` (#207) | Uma frase gravada do roteiro não está no vídeo pronto | Cada frase do roteiro procurada na transcrição do vídeo pronto | Toda frase do roteiro presente | As duas frases presentes passam; uma frase trocada por outra reprova (`test_mutante_frase_do_roteiro_some_do_video`) |
| `conferir-folgas` (#207) | A fala é cortada rente: falta folga antes da primeira palavra ou depois da última | A folga antes e a folga depois de cada trecho, medidas no som do vídeo | 0,15 s antes e 0,30 s depois, de `docs/video/limiares.md`/regra 3 do dono | Folgas de 0,2 s e 0,5 s passam; de 0,05 s e 0,1 s reprovam (`test_mutante_folga_de_fim_e_de_comeco`) |
| `conferir-compressao` (#207) | O arquivo sai com compressão fora do padrão do dono | h264 High 1080p30, `crf=14.0`, os valores do `slow` e do `tune film` na linha do x264, AAC estéreo a 48 kHz e o comando de `montar` do registro | O padrão do dono, sem tolerância | O arquivo no padrão passa nas três conferências; `cabac=1`, 1280 px, mono e `-preset fast` reprovam nas três (`test_mutante_compressao_fora_do_padrao`) |
| `conferir-volume` (#207) | A voz sai mais baixa ou mais alta que o padrão, ou com pico estourado | Volume integrado em LUFS e pico em dBFS do vídeo pronto | -14 LUFS com tolerância de 1; pico abaixo de -1 dBFS | -14 LUFS e pico -3 passam; -16 LUFS e pico 0,5 reprovam (`test_mutante_volume_fora_de_menos_14_e_pico_acima_de_menos_1`) |
| `conferir-salto-de-volume` (#207) | O volume muda de repente de um trecho para o outro, ou um trecho sai baixo demais | O volume de cada trecho contra o dos vizinhos, e contra o volume geral | Salto e trecho baixo dentro do limite de `scripts/video/conferir/limites.json` | Trechos de -20, -21,5 e -20,5 passam; um trecho a -26 reprova; um trecho a -36 reprova (`test_mutante_salto_de_volume_entre_trechos`) |
| `conferir-sincronia` (#207) | Som e imagem fora de sincronia | A diferença entre som e imagem em cada trecho, por correlação, e o início das duas faixas no arquivo | Menos de 40 ms | Diferença 0 passa nas duas conferências; o som 98 ms atrasado no arquivo reprova a do início das faixas, e uma peça com 50 ms de diferença reprova a de cada trecho, nunca como aviso (`test_mutante_som_e_imagem_fora_de_sincronia`) |
| `conferir-sem-trecho-repetido` (#207) | Um falso começo ou uma tomada repetida fica no vídeo | A transcrição do vídeo pronto procurada por trechos de palavras repetidos | Nenhum trecho repetido; reprova, e não só avisa | Fala sem repetição passa; a mesma frase dita duas vezes reprova como falha, nunca como aviso (`test_mutante_trecho_repetido_na_fala_reprova_e_nao_avisa`) |

## 8 Publicação: `publicar`

- O arquivo final abre, tem a duração esperada e passa de novo na trava da compressão.
- Título, descrição, miniatura e legenda `.srt` existem; os capítulos batem com as cenas.
- A privacidade está declarada no envio. No degrau 1, ela é "não listado": nada fica público sem o dono.

## Travas da retro de 16/12

As travas que saíram do comentário do dono sobre a parte 1 v2 estão em [`travas-retro.md`](travas-retro.md), uma tabela só, para este arquivo ficar dentro do teto de 20.000 bytes. Valem como as daqui.

## Como uma trava nasce

Todo comentário do dono que o código pode pegar vira uma linha deste arquivo, na mesma rodada em que ele comenta, e uma checagem no comando da etapa. A linha nasce com o erro que impede, a medida, o limiar de partida e o teste de mutante; enquanto a checagem não existe, a linha diz "a construir" e aponta a issue.
