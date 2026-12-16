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
- O som logo depois do fim de cada trecho não traz a cauda da frase (`ultima-palavra`, a construir).
- Toda frase tem escolha, e nenhum trecho cai sobre outro.
- A duração do trecho combina com o número de palavras.
- Desempate por prosódia: entre tentativas completas, a escolhida é a de melhor prosódia, ou o motivo diz por que não.
- A frase difícil foi pedida duas vezes, e as duas respostas batem. Frase acusada volta ao Neon com o motivo; reprovada de novo, vai ao dono ou para `regravar.md`.
- Emenda: cada trecho termina com a palavra inteira, a junção cai numa pausa, e os dois trechos mostram a mesma tela.
- Auditoria: letra que existe, trecho dentro da tentativa, pedido respondido, número com origem no registro.

## 6 Edição e 7 Revisão: `montar` e `conferir`

`montar` para se as 3 regras do dono falham, com as duas folgas da regra 3. `conferir` roda no vídeo pronto:

- As 3 regras do dono, de novo, com as duas folgas medidas no som do vídeo.
- Só os originais em 1080p entram, nunca a cópia leve.
- Uma compressão só, no padrão do dono. A trava confere o que dá para ler no arquivo, pelo ffprobe:
  - imagem h264, perfil High, 1920×1080 a 30 quadros;
  - na linha de opções que o x264 grava no arquivo, `crf=14.0`, os valores do `slow` (`subme=8`, `ref=5`, `trellis=2`, `rc_lookahead=50`) e os do `tune film` (`deblock=1:-1:-1`, `psy_rd=1.00:0.15`);
  - som AAC estéreo a 48 kHz, com taxa medida de pelo menos 256k. A taxa lida fica abaixo da pedida: 320k pedidos deram 275k lidos em 30 s do som do corte 3. Os 320k são conferidos no comando de `montar`, gravado no registro.
- Som: voz em -14 LUFS, com 1 de tolerância, medidos no arquivo; pico abaixo de -1 dBFS; sem salto de volume entre um trecho e o seguinte.
- Som e imagem com menos de 40 ms de diferença em cada trecho.
- Emenda sem estalo no som e sem pulo na imagem.
- Legenda igual à fala, palavra por palavra, com a palavra forte do mapa em destaque, e cada bloco em uma linha só (`legenda-uma-linha`, abaixo).
- Nenhum anúncio de tomada sobrou; nenhum quadro preto ou parado.
- Ritmo: a imagem não passa do limiar de tela do dono sem mudar, e cada peça do mapa entra na palavra dela. A troca da legenda não conta como mudança (`tela-parada`, a construir, #211).
- Velocidade: até 165 palavras por minuto, aceleração de até 1,09 vez, e a faixa de tom da voz igual à da gravação.
- Cada regra em vigor de [`estilo.md`](estilo.md).
- O relatório de prosódia do vídeo: palavras fortes acertadas, trechos monótonos, pausas, e os 10 trechos para o ouvido do dono.

## 8 Publicação: `publicar`

- O arquivo final abre, tem a duração esperada e passa de novo na trava da compressão.
- Título, descrição, miniatura e legenda `.srt` existem; os capítulos batem com as cenas.
- A privacidade está declarada no envio. No degrau 1, ela é "não listado": nada fica público sem o dono.

## Travas da retro de 16/12

O dono comentou a parte 1 v2 em 15 pontos (`/home/factory/video-dados/retro-respostas/feedback-dono-parte-1-v2-1612.md`) e pediu que nenhum deles possa acontecer de novo. A causa de cada ponto está em `/home/factory/video-dados/retro-respostas/retro-parte-1-v2-1612.md`.

**Estado: a construir.** Nenhuma das travas abaixo roda ainda; as que leem o vídeo pronto entram no `conferir`. Cada uma tem uma issue de construção, com o número ao lado do nome, e a prova da issue é a parte 1 v2 reprovar nos pontos do comentário que a trava cobre. Até a issue fechar, quem edita confere a trava à mão e escreve no relatório como conferiu.

Todas rodam por código, sem modelo de IA. O registro das regras do dono, onde cada uma se liga a uma trava, está em [`retro.md`](retro.md). As que leem `roteiro/aprovado.json` seguem o formato de [`aprovado.md`](aprovado.md). Os limiares do dono estão confirmados e ficam em [`limiares.md`](limiares.md); os outros números da tabela são valores de partida, medidos na v2 e no corte 3, e valem até o dono calibrar.

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `nada-some` (#209) | Uma fala que o dono já aprovou some na edição nova. Na v2 sumiram 32 trechos do corte 3; 31 estavam fora do roteiro, e a regra 2 do dono só olha o roteiro | Cada fala da edição aprovada (`edicao_aprovada.falas`) e cada fala de `soltas` é procurada na transcrição do vídeo novo, por trios de palavras seguidas. Fala ausente reprova, a não ser que esteja em `remocoes` | Presente com 50% dos trios ou mais; fala de 1 ou 2 palavras, a sequência inteira | Tirar um trecho da lista de cortes de uma edição que passa: reprova e diz a fala. Pôr a fala em `remocoes`: passa |
| `ultima-palavra` (#210) | O corte termina antes da última palavra do dono. Na v2, o trecho 5 perdeu o "on" de "turn one on": a folga foi medida sobre a transcrição, que não ouviu a palavra | No som do original, logo depois do fim de cada trecho: a fala volta, numa rajada curta, e depois vem uma pausa longa. É a cauda da frase que ficou de fora | Reprova se a fala volta em menos de 0,45 s, a rajada dura até 0,60 s e a pausa depois dela tem 1,0 s ou mais | Num trecho que passa, puxar o fim para antes da última palavra: reprova. Voltar o fim: passa |
| `tela-parada` (#211) | A tela fica parada, sem o dono e sem nada se mexendo. Na v2, 13,7 s em 00:43,0–00:56,7. A medida de quadro inteiro não pega: a troca da legenda conta como mudança, e ela dá 4,0 s | Diferença entre quadros seguidos do vídeo pronto, a 6 quadros por segundo, fora da faixa da legenda (os 22% de baixo). O maior trecho em que nenhuma parte da imagem muda. E, pela lista de cortes, o maior tempo sem peça nova enquanto a tela é o mapa (zoom e troca de tomada não contam): a abertura do corte 3 ficou 24,7 s assim | Os dois de [`limiares.md`](limiares.md), tela sem mudança e mapa sem peça nova (o corte 3 passa na primeira medida; a v2 reprova com 13,7 s e 9,0 s) | Congelar a imagem um pouco além do limiar, com a legenda trocando por cima: reprova. Congelar um pouco abaixo: passa. Atrasar uma peça até passar o limiar do mapa sem peça nova: reprova |
| `visual-da-mencao` (#212) | A fala cita uma coisa que pede imagem, e a imagem não vem. Na v2: PerpetualMiner sem a logo, o produto explicado sem demonstração, as cinco etapas sem motion | Cada item de `visuais` tem a deixa procurada na transcrição do vídeo; a lista de cortes precisa de uma peça com `aprovado` igual ao item, na tela naquele tempo; e, no vídeo pronto, a área da peça muda quando ela entra | A peça entra até 0,3 s antes ou depois da deixa e fica pelo menos o `min_s` do item. A logo vale só na primeira citação de cada cena; nas seguintes, pelo menos uma tem um visual variado (logo, demonstração ou animação) na tela | Tirar a peça da lista de cortes: reprova e diz a deixa e o tempo. Encurtar a peça para menos de `min_s`: reprova. Declarar a peça sem desenhá-la: reprova. Cena com três citações e visual só na primeira: reprova; com visual na segunda: passa |
| `animacao-aprovada` (#213) | Uma animação que o dono aprovou não está na edição nova, ou passa rápido demais. Na v2 faltam as etiquetas dos triggers e dos brakes, as três partes se juntando, o crédito da Lauren Tan e o cartão do PerpetualMiner | Cada item de `animacoes` tem a deixa procurada na transcrição; a lista de cortes precisa de uma peça com `aprovado` igual ao item naquele tempo, e a área da peça muda no vídeo pronto quando ela entra. Mede a duração da peça e o tempo entre a entrada da última peça e a saída. Na revelação do mapa, conta as peças. Deixa que não está no vídeo reprova | Duração de pelo menos `min_s`; a última peça fica `assenta_s` ou mais, e `assenta_s` nunca é menor que o limiar de [`limiares.md`](limiares.md); na revelação, o número de `pecas` do item | Tirar a peça: reprova. Encurtar para menos de `min_s`: reprova. Fazer a última peça entrar 0,5 s antes do fim: reprova. Declarar a peça sem desenhá-la: reprova |
| `legenda-uma-linha` (#214) | A legenda sai em duas linhas. Na v2, 126 dos 150 blocos têm duas | Cada bloco de fala do arquivo de legenda: quebra de linha dentro do bloco, e a largura do texto, medida com a fonte do padrão, contra a largura livre da tela | Zero blocos com quebra; nenhum bloco mais largo que 1.800 px (os 1.920 da tela menos as duas margens de 60) | Pôr uma quebra num bloco: reprova. Alongar um bloco além da largura: reprova |
| `material-presente` (#215) | Um arquivo de que a edição precisa não está na máquina, e a edição segue sem ele ou com outro no lugar. Na v2, a pasta com a fonte Shantell Sans, o avatar e o quadro da palestra não estava na VPS: a letra virou Noto Sans e as animações do corte 3 ficaram de fora | Cada arquivo de `materiais`, em `animacoes` e `visuais`, e cada fonte do padrão de edição: existe e tem o sha256 gravado. `montar` roda a mesma conferência antes de começar | Todo arquivo presente e igual | Renomear um arquivo de `materiais`: `montar` para antes de montar e diz qual falta |
| `mapa-e-motion` (#217) | A edição traz só a revelação do mapa, ou só o motion. A v2 tem só a revelação; o corte 3 tinha só o motion. O dono: "nenhum dos dois sozinho" | Em cada cena de mapa: as peças de revelação do mapa original, as peças de motion (cada uma conferida no vídeo pronto) e a fração do tempo da cena com motion em tela cheia | Pelo menos 1 de cada em toda cena de mapa; motion em tela cheia dentro do limiar de [`limiares.md`](limiares.md) | Tirar o motion de uma cena: reprova. Tirar a revelação: reprova. Pôr a cena em `remocoes`: passa |
| `take-limpo` (#221) | Um take bom entra no vídeo com uma sujeira no meio (falso começo, gaguejo, palavra repetida: "is that the, the question") | Cada trecho entregue é alinhado, palavra por palavra, ao texto da frase: palavra fora do texto ou repetida dentro do trecho é acusada, com a minutagem. `montar` recorta a sujeira por dentro do take, completando folga e volume nas pontas | Nenhuma palavra repetida ou fora do texto, salvo exceção aprovada pelo dono; folgas da regra 3 e volume nas pontas do recorte, medidos | Desligar a detecção de repetição: o caso "what to build" deixa de reprovar. "the, the" sem recorte: reprova com a minutagem; recortado: passa |
| `fala-solta-decidida` (#222) | Uma fala espontânea que não está no roteiro some sem ninguém decidir. Na v2, 31 dos 32 trechos perdidos estavam fora do roteiro | `candidatas` lista toda fala ouvida nas gravações que não casa com frase do roteiro, com minutagem e texto. Cada uma tem decisão registrada (fica ou sai, quem decidiu, motivo curto); a que fica está na edição | Toda fala solta com decisão; toda "fica" ouvida na edição | Tirar a decisão de uma fala solta: reprova e diz a fala. "Fica" fora da edição: reprova. "Sai" com motivo: passa |
| `pagina-de-voto` (#219) | A página de voto do dono esconde o resultado no fim, e ele vota tudo e vê a página em branco (a `quadro-cena-r2`, em 16/12) | Um script abre a página num Chromium sem tela, clica um voto em cada par até o fim e confere que o resumo para copiar fica visível e lista todos os pares. A página só vai ao dono depois de o script passar | Resumo visível e com todos os pares | Pôr o resumo escondido (o defeito de 16/12): reprova. Tirar um par do resumo: reprova |
| `regra-com-trava` (#216, a primeira a construir) | Uma regra do dono fica só escrita, sem checagem por código, e o erro volta; ou um comentário dele é aplicado no vídeo sem virar regra | No CI: cada regra de [`regras.json`](regras.json) tem trava, ou `so_ouvido` com motivo; cada teste de mutante citado existe. No `conferir`: cada ponto numerado do arquivo de comentários da parte está na `fonte` de uma regra | Toda regra com trava ou motivo; todo teste citado existe; todo ponto com regra | Tirar as travas de uma regra: o CI reprova e diz a regra. Citar um teste que não existe: reprova. Tirar um ponto da `fonte`: o `conferir` reprova e diz o ponto |

## Como uma trava nasce

Todo comentário do dono que o código pode pegar vira uma linha deste arquivo, na mesma rodada em que ele comenta, e uma checagem no comando da etapa. A linha nasce com o erro que impede, a medida, o limiar de partida e o teste de mutante; enquanto a checagem não existe, a linha diz "a construir" e aponta a issue.
