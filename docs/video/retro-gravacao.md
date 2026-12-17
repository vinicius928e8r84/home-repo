# Retro do processo de gravação (16/12)

Retro de como o dono ensaia e grava, não da edição. Pedido dele em 16/12: gravar está demorado e com fricção demais, e o melhor take é o ponto de equilíbrio entre espontaneidade, naturalidade, fluência, sotaque e prosódia, não só a articulação. Este documento mede a parte 1 contra a parte 2, propõe três desenhos de gravação e um experimento para o bloco D (cenas 9 a 12 da parte 2). Nada aqui muda `processo.md`, `fala.md` ou `travas.md`: as mudanças estão escritas como proposta, e o dono decide na página de voto.

## Resumo

- **O dono tem razão: a parte 1 foi mais espontânea.** No corte da parte 1, de 39% a 49% das palavras estão fora do roteiro; no da parte 2, de 7% a 8% estão fora das frases modelo treinadas.
- **A parte 2 saiu mais fluente e mais limpa, e o relógio dela foi alto.** O bruto foi de 130 para 156 palavras por minuto e de 8,6 para 3,7 recomeços por minuto. O custo medido: 8h50 de relógio para 8,4 min prontos (63 min por minuto pronto). O relógio da parte 1 não foi medido; só a gravação bruta dela, 9,2 min por minuto pronto. Dividir 63 por 9,2 dá 6,8, mas isso é um teto, não uma medida: o relógio real da parte 1 foi maior que a gravação, então a razão real é menor que 6,8 vezes.
- **O tempo não está na gravação.** Das 8h50, 19% foram com o OBS gravando, 55% na página de treino e 26% em nenhuma das duas (trocas, espera, descanso).
- **A melodia da voz não mudou.** A variação de altura é igual nas duas partes (9,2 e 9,6 semitons). O treino ponto a ponto não deu mais expressividade medida.
- **Proposta:** separar a aquisição (shadow curto, todo dia, fora da gravação) da gravação (cena inteira, três passadas, sem nota de articulação entre elas), e o garimpo passa a pesar os 7 eixos.

## O que foi medido

Código determinístico, sem IA, com `scripts/video` (`fala`, `candidatas`) sobre as transcrições por palavra que a edição já tinha, mais Praat (parselmouth) para altura e energia. Scripts e saídas: `/home/factory/video-dados/retro-gravacao/` na VPS.

- **Parte 1:** uma gravação de 09/12, 68,7 min; corte `takes-v5/parte-1.json` (87 trechos, 7,5 min).
- **Parte 2, cenas 1 a 8:** 41 arquivos de 12/12 a 14/12, 101 min; corte `takes/parte-2.json` (43 trechos, 8,4 min).
- **Treino da parte 2:** `treino-v2/antiga/eventos.jsonl` e `tentativas.jsonl` (1.597 eventos da página e 198 áudios próprios, 196 deles nas duas noites).

| Medida | Parte 1 | Parte 2 |
|---|---|---|
| Palavras do corte fora do texto que ele tinha na frente (trigramas exatos / alinhamento frouxo) | 49% / 39% | 8% / 7% |
| Trechos do corte que são fala solta (menos de 35% no texto) | 19 de 87 (17% das palavras) | 0 de 43 |
| Palavras do bruto fora do texto (frouxo) | 56% | 16% |
| Tentativas por frase achada (média; máximo) | 1,75; 5 | 3,75; 13 |
| Frases com 5 tentativas ou mais | 1 de 68 | 17 de 82 |
| Anúncios de "take N" no bruto | 0 | 144 |
| Palavras por minuto, bruto / corte | 130 / 162 | 156 / 167 |
| Taxa de articulação (só o tempo falando), bruto | 142 | 175 |
| Recomeços por minuto, bruto / corte | 8,6 / 1,9 | 3,7 / 1,7 |
| Pausas de 0,5 a 3 s por minuto, bruto / corte | 9,0 / 1,9 | 6,7 / 4,5 |
| Pausa mediana, bruto | 0,97 s | 0,65 s |
| Palavras que o Whisper ouviu com pouca certeza, bruto / corte | 5,7% / 3,9% | 5,7% / 1,9% |
| Faixa de altura da voz no corte (percentil 5 a 95) | 9,2 semitons | 9,6 semitons |
| Desvio da altura no corte | 2,9 semitons | 3,0 semitons |
| Altura mediana no corte | 127 Hz | 112 Hz |
| Desvio da intensidade no corte | 5,9 dB | 5,2 dB |
| Minutos brutos por minuto pronto | 9,2 | 12,0 |
| Arquivos de gravação | 1 | 41 (34 usados no corte) |
| Relógio do dono (ensaio + gravação) por minuto pronto | não medido | 63 min |

**É medida:** tudo na tabela. "Fora do texto" compara a parte 1 com o `roteiro.md` e a parte 2 com as frases modelo do mapa de fala e do treino, que eram o texto na frente dele em cada caso.

**É limite da medida:**

- O Whisper erra mais onde o inglês sai pior, e palavra mal ouvida conta como fora do texto. Isso infla um pouco o número da parte 1. A diferença (39% contra 7%) é grande demais para vir só disso.
- A intensidade depende do ganho do microfone e da distância, que mudaram entre as partes. A diferença de 0,7 dB não prova nada.
- Não há registro de ensaio da parte 1. O relógio dela além dos 68,7 min de gravação não foi medido.
- Naturalidade não tem medida por código. O que existe é o ouvido do dono.

**É palpite:** a voz 2,2 semitons mais alta na parte 1 pode ser mais energia ou tensão, ou só o microfone. Não dá para dizer com estes dados.

## Onde o tempo e a fricção vão

Parte 2, cenas 1 a 8, noites de 12/12 e 13/12 (4h22 e 4h23 seguidas) mais uma tomada em 14/12:

| Onde | Minutos | Parte |
|---|---|---|
| Página de treino (ouvir, tocar frase, gravar o próprio áudio) | 292 | 55% |
| OBS gravando | 101 | 19% |
| Nem uma nem outra (trocar de janela, esperar, descansar) | 137 | 26% |
| Total | 530 | 8h50 |

- **34 pontos, 15,6 min por ponto.** A meta do ADR 0003 era 2.
- **332 escutas do modelo, 654 toques de frase, 196 áudios próprios.** A mediana é 8 escutas por ponto.
- **72 dos 196 áudios próprios e 39 min foram no aquecimento de palavras** (cena 0), antes de qualquer cena.
- **41 inícios e paradas do OBS**, com 7 min de intervalo mediano entre um arquivo e o seguinte. Cada intervalo é uma volta à página de treino.
- **3 é a moda das tentativas por frase** (44 de 82 frases): a regra dos três takes vira três takes mesmo quando o primeiro serviu.
- **Em 16/12, no treino novo,** a frase `c9-p1-f1` foi gravada 4 vezes em 5 minutos. A primeira já tinha 13 de 14 palavras claras, e a quarta também. Não há critério de parada: repetir não mudou o resultado.

No ritmo da parte 2, o bloco D (14 pontos, 38 frases, 524 palavras, cerca de 3,3 min prontos) custaria perto de 3h30. O alvo de `processo.md` (25 min de ensaio e 45 de gravação numa parte de 6 a 7 min) dá uns 36 min para o bloco.

## Diagnóstico por eixo

Cada eixo traz o diagnóstico, a medida que passa a valer e a proposta. Nenhuma proposta piora um eixo para melhorar outro sem dizer a troca.

**1. Espontaneidade.** Caiu de 39% para 7% de palavras próprias no corte, e a fala solta sumiu (19 trechos contra 0). Causa: a frase modelo toca antes de cada ponto e ele repete a frase. Medida: % de palavras do take fora do texto, com todas as âncoras ditas. Proposta: a gravação mostra a pauta (a ideia e as âncoras do ponto), não a frase. A troca: a fala solta da parte 1 veio com erro de gramática ("and when the humans matters in this whole process"), e a parte 2 quase não tem.

**2. Sotaque e prosódia.** A faixa de altura não mudou (9,2 e 9,6 semitons). O shadow frase a frase, na véspera do take, não deu mais melodia medida. Medida: faixa de altura do take, e as frases vermelhas contra o mapa de prosódia. Proposta: a prosódia é aquisição, e aquisição pede semanas (ver a pesquisa). Ela sai do dia da gravação e vira prática diária curta.

**3. Naturalidade.** Sem medida por código. Sinais indiretos: 144 anúncios de take e 3 tentativas iguais por frase dizem que ele estava executando, não falando com alguém. Medida: o dono marca por cena "sou eu falando?" (sim ou não), e o garimpo usa a marca. Proposta: cena inteira, falando para uma pessoa, sem parar entre frases.

**4. Fluência.** Melhorou muito e é o ganho a preservar: 130 para 156 palavras por minuto, 8,6 para 3,7 recomeços por minuto, pausa mediana de 0,97 para 0,65 s. Medida: as mesmas, no bruto e no take. Proposta: manter a repetição, que é o que dá fluência, mas da cena inteira e em três passadas.

**5. Articulação.** No corte, as palavras de pouca certeza caíram de 3,9% para 1,9%. No bruto ficou igual (5,7%): o ganho veio de escolher o take, não de falar melhor em média. Medida: termos difíceis ditos e % de pouca certeza no take. Proposta: shadow só nos termos difíceis da cena, antes dela, e conferência de articulação no fim da sessão.

**6. Fricção.** 41 arquivos, 196 áudios próprios, 15,6 min por ponto, 26% do tempo em nenhuma ferramenta. O passo "gravo o meu áudio; se ficou bom, gravo a cena" grava tudo duas vezes. Medida: nota de esforço de 1 a 5 por cena (5 segundos), arquivos do OBS por cena, áudios próprios fora do OBS. Proposta: um arquivo do OBS por cena com as três passadas dentro, e zero áudio próprio na página.

**7. Tempo até o vídeo pronto.** 63 min de relógio por minuto pronto, contra uns 11 do alvo de `processo.md`. Medida: relógio de ensaio mais gravação por minuto pronto, tirado das datas dos arquivos. Proposta: os desenhos abaixo.

**8. O que a edição compensa** (acréscimo do dono, 16/12 à noite). Está em [`retro-gravacao-edicao.md`](retro-gravacao-edicao.md): o que cada recurso de edição rende, o risco de soar falso, a trava, e a regra de medir a evolução do inglês só no cru.

## O que a pesquisa diz

Conferi o resumo de cada artigo abaixo na fonte (Crossref e OpenAlex), menos o de Ericsson, citado de memória.

- **O shadowing funciona em semanas, em dose pequena.** 10 min, 4 vezes por semana, por 8 semanas: melhoraram a compreensibilidade e a fluência na fala livre, e o sotaque não (Foote e McDonough, 2017, doi:10.1075/jslp.3.1.02foo). Uma revisão de 44 estudos acha ganho de prosódia e fluência, resultado inconclusivo nos sons isolados, e avisa que quase tudo foi medido em fala controlada (2025, doi:10.1080/29984475.2025.2546827).
- **O treino de pronúncia aparece na fala monitorada, e pouco na espontânea.** Meta-análise de 77 estudos (Saito e Plonsky, 2019, doi:10.1111/lang.12345). É o que os números daqui mostram: o take treinado sai limpo, e a média do bruto não muda.
- **Repetir a mesma fala inteira dá fluência, e o ganho maior está nas três primeiras vezes.** A velocidade sobe mais até a 3ª repetição (Lambert, Kormos e Minn, 2017, doi:10.1017/S0272263116000085). Quem repete a mesma fala guarda o ganho depois; quem troca de assunto não (de Jong e Perfetti, 2011, doi:10.1111/j.1467-9922.2010.00620.x).
- **Sotaque e compreensão são coisas diferentes.** Fala com muito sotaque pode ser perfeitamente inteligível (Munro e Derwing, 1995, reimpresso em 1999, doi:10.1111/0023-8333.49.s1.8). A palavra forte no lugar certo faz o ouvinte lembrar mais e avaliar melhor quem fala (Hahn, 2004, doi:10.2307/3588378). Para soar fluente, pesam as pausas e a velocidade; os reparos pesam pouco (Bosker e outros, 2013, doi:10.1177/0265532212455394).
- **O que melhora o desempenho no treino pode piorar o aprendizado.** Prática em bloco e correção a cada tentativa sobem a nota na hora e baixam a retenção e a transferência (Schmidt e Bjork, 1992, doi:10.1111/j.1467-9280.1992.tb00029.x).
- **Vigiar o próprio movimento atrapalha o automático.** Atenção no efeito, e não no movimento, dá mais automatismo e menos carga (Wulf, McNevin e Shea, 2001, doi:10.1080/713756012). Para a fala a evidência direta é pouca (Maas e outros, 2008, doi:10.1044/1058-0360(2008/025)): aplicar isso à articulação durante o take é hipótese, não fato.
- **Hábito leva de 18 a 254 dias, no mesmo contexto, e faltar um dia não estraga** (Lally e outros, 2010, doi:10.1002/ejsp.674).
- **Prática deliberada é esforço e não é prazerosa em si; por isso se sustenta em sessões curtas** (Ericsson, Krampe e Tesch-Römer, 1993, doi:10.1037/0033-295X.100.3.363; de memória).

**Sem fonte:** não achei fonte primária confiável sobre como criadores gravam em segunda língua. O que existe é relato de criador, e não entrou.

O que isso diz do processo de hoje: ele junta no mesmo ato a prática deliberada (cansativa, de ganho lento) e a apresentação (que pede atenção em quem assiste). Cada uma estraga a outra.

## Três desenhos de gravação

Os três têm em comum: **a aquisição sai do dia da gravação.** Shadow de 10 min por dia, na mesma hora e lugar, com o áudio fatiado de `fala.md` e as frases do próximo roteiro. No dia de gravar, shadow só dos termos difíceis da cena (no máximo 3 termos, 2 min). Nenhum áudio próprio é gravado na página no dia de gravar.

**Desenho 1: cena inteira com o texto.** É a decisão 1 do ADR 0003, enxuta. Ele lê o mapa de fala da cena, ensaia a cena uma vez em voz alta, e grava a cena inteira com o texto à vista, até 3 tomadas.

**Desenho 2: três passadas.** O ensaio é a gravação. O OBS grava a cena três vezes seguidas num arquivo só: a 1ª com o texto à vista, a 2ª só com a pauta (ideia e âncoras), a 3ª livre, como contaria a um amigo. Entre as passadas não há nota nem volta à página. O garimpo escolhe entre as três.

**Desenho 3: só a pauta.** Não há frase modelo no dia. Ele vê a ideia e as âncoras de cada ponto e fala do jeito dele, duas tomadas por cena.

| Eixo | Desenho 1 | Desenho 2 | Desenho 3 |
|---|---|---|---|
| 1 Espontaneidade | Sobe pouco: o texto continua na frente | Sobe: a 2ª e a 3ª passadas são dele | Sobe mais: volta ao nível da parte 1 |
| 2 Prosódia | Igual | Igual ou melhor: a cena inteira tem a melodia inteira | Igual |
| 3 Naturalidade | Sobe: acaba o ponto a ponto | Sobe | Sobe mais |
| 4 Fluência | Mantém | Mantém ou sobe: três repetições da mesma fala | Risco de cair para perto da parte 1 |
| 5 Articulação | Mantém | Mantém na 1ª passada; risco leve nas outras | Risco de cair |
| 6 Fricção | Cai: 1 a 3 arquivos por cena | Cai mais: 1 arquivo por cena, zero decisão no meio | Cai mais |
| 7 Tempo do bloco D (estimativa) | 60 min | 45 min | 35 min |
| Risco | Fica recitado, e a espontaneidade não volta | A 3ª passada sai com erro de gramática e não é usada; perde-se 1 min por cena | Erro de gramática e termo trocado, como na parte 1; mais emenda na edição |

Os tempos e os efeitos da tabela são estimativa, não medida. O experimento existe para medir.

**Recomendação: o desenho 2.** Ele contém os outros dois: a 1ª passada é o desenho 1 e a 3ª é o desenho 3. O garimpo mostra, cena por cena, qual passada ganha, sem o dono gravar de dois jeitos.

## O experimento do bloco D

**Pergunta:** o desenho 2 entrega o bloco D em até 60 min de relógio, com esforço baixo e sem piorar nenhum dos 7 eixos contra o corte das cenas 1 a 8?

**A comparação.** `processo.md` manda gravar metade das cenas do jeito antigo. Proponho não gravar essa metade: o jeito antigo já está medido nas cenas 1 a 8 (63 min por minuto pronto) e o dono já disse que a fricção dele é o problema. A base é essa medida. Dentro do bloco D, a comparação é entre as três passadas de cada cena. Isso troca uma frase de `processo.md` e é a pergunta 1 da página de voto.

**Antes (chief e workers, sem o dono):**

1. A pauta de cada cena: por ponto, a ideia e as âncoras, tiradas de `treino-v2/dados.json`. Uma tela por cena, sem a frase modelo.
2. A lista dos termos difíceis de cada cena, no máximo 3, dos erros do registro.
3. A base medida das cenas 1 a 8 (a tabela deste documento).
4. O mapa de cena (pedido do dono, 16/12): uma imagem por cena com a direção dela: onde ele está na tela, o que faz, o que segura ou mostra, para onde aponta e quando avança o mapa. Entra no kit de cada roteiro, junto do treino e do mapa no tldraw. Efeito esperado na fricção, sem medida ainda: ele decide a cena antes de ligar o OBS, e não no meio da tomada; é palpite que parte dos 26% do tempo fora das duas ferramentas fosse isso. No dia, fica ao lado da pauta, na mesma tela.

**No dia (o dono), por cena:**

1. Lê a pauta e o mapa de cena e ouve a cena modelo inteira, uma vez. 1 min.
2. Shadow dos termos difíceis da cena, em laço. Até 2 min. Sem gravar o próprio áudio.
3. Fecha a página. Liga o OBS uma vez.
4. Passada 1, com o texto à vista. Passada 2, só com a pauta. Passada 3, livre. Errou no meio: segue em frente; o garimpo resolve. Só recomeça a passada se perdeu o fio.
5. Para o OBS. Marca o esforço de 1 a 5 e "sou eu falando?" (sim ou não). 5 segundos.
6. Próxima cena. Sem ver nota de articulação.

No fim da sessão, `cena` e `inventario` rodam sobre os 4 arquivos e dizem o que regravar. Uma regravação por cena, no máximo.

**O que medir, antes e depois:**

| Eixo | Medida | Base (cenas 1 a 8) | Sucesso no bloco D |
|---|---|---|---|
| 7 Tempo | Relógio de ensaio mais gravação | 63 min por minuto pronto | Até 60 min no bloco (18 por minuto pronto) |
| 6 Fricção | Nota de esforço por cena, 1 a 5 | A nota que o dono der às noites de 12 e 13/12 (pergunta 6) | Mediana até 2, nenhuma cena com 5 |
| 6 Fricção | Arquivos do OBS; áudios próprios na página | 41; 196 | Até 8; 0 |
| 1 Espontaneidade | % de palavras do take fora do texto, com as âncoras ditas | 7% | 15% ou mais |
| 2 Prosódia | Faixa de altura do take | 9,6 semitons | 9,6 ou mais |
| 3 Naturalidade | "Sou eu falando?" | sem base | Sim em 3 das 4 cenas |
| 4 Fluência | Palavras por minuto; recomeços por minuto no bruto | 167 no corte; 3,7 | De 150 a 170; até 3,7 |
| 5 Articulação | Termos difíceis ditos; % de pouca certeza no take | 1,9% | Todos os termos; até 3% |

O experimento passa se o tempo e o esforço passam e nenhum outro eixo fica abaixo do sucesso. Se um eixo cai, a retro do bloco diz qual e o dono decide a troca. Também sai do experimento: qual das três passadas o garimpo escolheu em cada cena. Se a 1ª ganha sempre, o desenho 1 basta; se a 3ª ganha, o desenho 3 vira o padrão.

**O que o experimento não prova:** são 4 cenas e um dia. As cenas 9 e 10 são demonstração no VS Code e as 11 e 12 são no mapa, então elas diferem das cenas 1 a 8. O resultado orienta a parte 3, não fecha a questão.

## O que muda nas travas e no garimpo (proposta)

Nada disto foi editado. Entra em `travas.md` e `processo.md` se o dono aprovar.

- **A escolha do take pesa os 7 eixos.** Hoje o desempate é por prosódia (`travas/takes.md`, "Desempate por prosódia"). Proposta: cada tentativa leva uma ficha com os eixos medidos (palavras próprias, faixa de altura, palavras por minuto, recomeços, termos difíceis, pouca certeza) e a marca "sou eu falando?" da cena. Nenhum eixo pode estar vermelho. Entre as que passam, o desempate é o que o dono escolher na pergunta 3.
- **A cobertura conta âncoras, não frases.** Hoje "cada frase escrita da cena tem uma tentativa completa". Na passada livre a frase muda, e a trava reprovaria uma fala boa. Proposta: a cobertura confere que cada ponto teve a ideia dita e as âncoras presentes.
- **A passada inteira vale mais que a emenda.** Entre uma passada inteira aprovada e uma emenda de frases de passadas diferentes, vale a inteira.
- **A checagem de 30 segundos sai de cada tomada e vai para o fim da cena.** Só interrompe por imagem, som ou âncora que faltou nas três passadas. A articulação vira resumo no fim da sessão.
- **O registro ganha três campos por cena:** `passada`, `esforco` e `sou_eu`.

**Prova que falta:** `cena` roda no PC do dono. Que ele consiga separar as três passadas num arquivo só (pelo silêncio entre elas ou por uma tecla) só se prova lá.

## Perguntas para o dono

Estão na página de voto, com a recomendação em cada uma.

1. O desenho para o bloco D.
2. "Para a minha esposa, para a minha tese e ver as falhas dela": a transcrição de voz não deixou claro o que isso quer dizer. Não interpretei. O que é, e muda algo na gravação?
3. Quando dois takes passam em tudo, qual ganha.
4. Quando ele quer ver a nota de articulação.
5. O shadow de 10 min por dia, fora da gravação.
6. A nota de esforço, de 1 a 5, das noites de 12 e 13/12, para servir de base.
7. O teto da aceleração, de ouvido, com o mesmo trecho em cinco velocidades.
8. Se a edição pode trocar um bloco de frase pelo de outra passada.
9. Se o tratamento de voz muda.
