## 6 Edição e 7 Revisão: `montar` e `conferir`

`montar` para se as 3 regras do dono falham, com as duas folgas da regra 3, ou se falham as duas regras de ritmo da imagem (tela parada sem o dono; mapa com o dono no canto sem peça nova, última peça de um motion com pouco tempo em tela, motion em tela cheia demais na cena), com os limiares de [`limiares.md`](../limiares.md). As contas estão no [padrão de motion](../padrao-de-motion.md). `conferir` roda no vídeo pronto:

- As 3 regras do dono, de novo, com as duas folgas medidas no som do vídeo.
- Só os originais em 1080p entram, nunca a cópia leve.
- Uma compressão só, no padrão do dono. A trava confere o que dá para ler no arquivo, pelo ffprobe:
  - imagem h264, perfil High, 1920×1080 a 30 quadros;
  - na linha de opções que o x264 grava no arquivo, `crf=14.0`, os valores do `slow` (`subme=8`, `ref=5`, `trellis=2`, `rc_lookahead=50`) e os do `tune film` (`deblock=1:-1:-1`, `psy_rd=1.00:0.15`);
  - som AAC estéreo a 48 kHz, com taxa medida de pelo menos 256k. A taxa lida fica abaixo da pedida: 320k pedidos deram 275k lidos em 30 s do som do corte 3. Os 320k são conferidos no comando de `montar`, gravado no registro.
- Som: voz em -14 LUFS, com 1 de tolerância, medidos no arquivo; pico abaixo de -1 dBFS; sem salto de volume entre um trecho e o seguinte (um trecho todo baixo, ou mudo por mais de 1 s, também reprova).
- Som e imagem com menos de 40 ms de diferença em cada trecho. O `conferir` mede também o início de cada faixa no arquivo (`start_time`): som atrasado por `-itsoffset` ou por lista de edição reprova mesmo que as amostras estejam no lugar, e a conta do som do vídeo já leva esse atraso.
- Emenda sem estalo no som e sem pulo na imagem.
- Legenda igual à fala, palavra por palavra, com a palavra forte do mapa em destaque, e cada bloco em uma linha só, dentro da largura livre e com 1,1 s na tela, ou 0,8 s sem pausa (`legenda-uma-linha`, abaixo).
- Nenhum anúncio de tomada sobrou; nenhum quadro preto nem imagem congelada (imagem inteira igual por 2 s ou mais, com o rosto no canto do mapa também).
- Ritmo: a imagem não passa do limiar de tela do dono sem mudar, e cada peça do mapa entra na palavra dela. A troca da legenda não conta como mudança (`tela-parada`, #211, mede no vídeo pronto; o `montar` já recusa pelo plano, `montar-tela-parada`).
- Velocidade: até 165 palavras por minuto, aceleração por trecho (`aceleracao-por-trecho`, #251: o teto e a mediana em [`limiares.md`](../limiares.md)), e a faixa de tom da voz igual à da gravação.
- Cada regra em vigor de [`estilo.md`](../estilo.md).
- O relatório de prosódia do vídeo: palavras fortes acertadas, trechos monótonos, pausas, e os 10 trechos para o ouvido do dono.

### Como rodar `conferir`

```
python -m scripts.video conferir parte-1.mp4 --parte partes/parte-1.json --raiz . \
    --prosodia roteiro/prosodia.json --trechos trechos/ --relatorio relatorio.md --saida relatorio.json
```

- Sai com 0 se nenhuma trava reprova, 1 se alguma reprova, 2 se falta arquivo. Cada linha do relatório diz o que passou, o que reprovou e o que ficou sem medida (por exemplo, sem `--parte` não há como saber o original de cada peça).
- Os limites ficam em `scripts/video/conferir/limites.json`, não no código. A lista de cortes (`--parte`) é a mesma do `montar`: dela vêm as trocas de tela, as peças e as palavras esperadas.
- Estilo 6 (pausa depois da âncora e da piada) é trava (`pausa-depois-da-ancora`, #208): cada frase em `ancoras` ou `piadas` das falas do roteiro (`roteiro/parte-N.json`, o texto como o dono diz) tem a última palavra procurada na transcrição do vídeo, e o `conferir` mede no som do vídeo o silêncio depois dela: menos de 0,5 s reprova e diz a cena, a frase e a minutagem; a frase que não está no vídeo também reprova. Roteiro sem nenhuma marca fica como não medido, e o `conferir` diz que faltam as marcas. Estilo 14 (mapa e motion juntos) é trava (`mapa-e-motion`, #217, em [`retro-imagem.md`](retro-imagem.md)). Estilo 8 (etiqueta de cena) é trava: a caixa roxa tem de aparecer no canto em toda cena que o `montar` põe etiqueta.
- `--so compressao,som,regras,sincronia,estilo,fala,prosodia,soltas` roda só os grupos pedidos. `--ouvido arquivo.json` guarda a transcrição do vídeo (a parte demorada) e a reaproveita nas rodadas seguintes.
- `--cache pasta` (padrão `$CONFERIR_CACHE` ou `~/.cache/home-repo/conferir`) guarda sozinho as três medidas pesadas: a transcrição (chaveada pelo hash do áudio e pelo mapa de prosódia, então uma edição só de imagem não roda o Whisper de novo), a varredura do mapa (a mesma para `fundo` e `revelacao`) e a amostra de imagem (`estilo` e `regras`). A chave inclui o arquivo e o código que mede, então mudar o código mede de novo. `--sem-cache` mede tudo e não guarda nada. `--aquecer --parte P --raiz R` enche o cache sem conferir: codifica o `som.wav` do montar com a codificação do final, transcreve e guarda. O mp4 do final tem o mesmo áudio (mesmo md5), então a conferência seguinte de `fala` só lê o cache. A chave da imagem passou a ser o md5 do fluxo de vídeo, então trocar só o som não mede a imagem de novo.
- A folga de fim vale em todo corte, também no meio da frase (emenda `,`): o corte que deixa a fala colada reprova; só não vale onde o trecho seguinte continua a mesma gravação sem cortar nada. O tom de sala listado é o que o vídeo tem de fato (todo fim que ganhou enxerto, com os segundos).
- As duas folgas da regra 3 são trava: 0,30 s depois da última palavra e 0,15 s antes da primeira, medidas no som do vídeo e no que o `montar` sabe da gravação (`pre_plano`). Começo com menos de 0,15 s reprova e vai listado com a minutagem; o `montar` só o lista como "começo curto", o `conferir` o reprova. Folga de fim completada com tom de sala do próprio original passa e vem listada.
- Só a cor da prosódia é aviso. O trecho repetido na fala (estilo 7) é trava: reprova a sequência de 7 palavras dita duas vezes.
- As travas que o `conferir` já roda estão em [`regras/conferir.json`](../regras/conferir.json), cada uma com o teste de mutante dela em `scripts/video/conferir/test_mutantes.py` (nome `test_mutante_…`): troca de tela, frase do roteiro, as duas folgas, compressão, volume e pico, salto de volume, sincronia e trecho repetido. O teste estraga a entrada e exige que a trava reprove, e que não vire aviso.
- Grupo `soltas` (`fala-solta-decidida`, #222): `--soltas decisoes.json` ou `"soltas"` na lista de cortes traz fica ou sai, quem decidiu e o motivo de cada fala fora do roteiro. Reprova a decisão defeituosa (diz qual), a fala sem decisão (a decisão cobre só as palavras que sobrepõe; sobra de 3 palavras ou mais reprova, com a minutagem) e a "fica" fora da lista de cortes ou do vídeo. Regra com `"experimental": true` em `regras/fala.json` sai como "experimental: reprovaria" e não muda o código de saída. Sem o arquivo, não mede. O `lab.py` é ferramenta do chief; o dono vê o lab em página Lavish.
- Grupo `som`, `corte-seco` (#243): lê o `voz-pronta.wav` do `montar` (em `trabalho/<parte>/`; sem ele, não mede) e confere cada corte da lista de cortes. Silêncio digital de 0,1 s ou mais a até 0,3 s de um corte, ou tom de sala do fim mudo, reprova (foi o que o dono ouviu em 04:46 da v3). Buraco longe do corte, e corte com fala forte dos dois lados sem cauda nem ataque, saem como aviso (`corte-seco-buraco` e `corte-seco-nivel`, em [`limiares.md`](../limiares.md)), até o dono calibrar. Os limites ficam em `limites.json`, seção `corte_seco`.
- As outras travas da retro de 16/12 (os arquivos `retro-…` desta pasta) seguem a construir, cada uma na sua issue.
- `--trechos pasta/` corta os 10 trechos de 5 s para o ouvido do dono.
- Gasta zero token de IA. O que pesa (Whisper, ffmpeg) roda com `nice -n 19` e no máximo 2 threads.
- Aceleração por trecho (#251): cada trecho da lista de cortes pode ter `velocidade`; sem o campo vale a base do padrão de edição. O `montar` renderiza cada trecho na velocidade dele (imagem, voz, legenda e as marcas de tempo seguem o mesmo mapa, `montar/velocidade.py`) e confere a lista; o `conferir` confere a lista e a velocidade média do vídeo pronto. A `bloco-trocado-na-pausa` (grupo `regras`) mede cada emenda entre passadas e é experimental: sai como "experimental: reprovaria".
