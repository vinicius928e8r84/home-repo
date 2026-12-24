# Triagem das travas, 19/12

O dono pediu, na retro de 19/12, menos overthinking e overengineering. Esta triagem mede as 79 travas: as 78 do registro (`docs/video/regras/*.json` e `regras-antes-da-edicao.json`) e a `montar-caixa-sem-linha-cortada`, que tem linha em `travas/montar.md` e não tem regra. Para cada uma, ela responde três perguntas:

- vale para muitos casos ou foi feita para 1 caso só;
- quantas vezes reprovou um defeito de verdade nas versões v2 a v5 da parte 1, e quantos alarmes falsos deu;
- quanto tempo custa no `conferir`.

**É só proposta.** Nenhuma trava sai e nenhuma muda de dura para experimental nesta PR. O dono vota um card por grupo na página `.lavish/retro-p2/`; a PR seguinte aplica o voto.

Os dados de cada trava estão em [`travas-1912.json`](travas-1912.json) (grupos T1 a T3) e [`travas-1912-t4-t6.json`](travas-1912-t4-t6.json), com o número, a fonte e a proposta de cada uma.

## De onde vêm os números

- **O conferir da v3, da v4 e da v5** (`/home/factory/edicao-padrao/parte-1-v3-conferir.md`, `parte-1-v4-conferir.md` e as pastas `-conferir/`). A v4 também roda o fundo e a revelação sobre a v3 (`v3-fundo.md`, `v3-revelacao.md`). A v2 não tem conferir: ele nasceu na #207, depois dela.
- **O `montar regras`** de cada versão (`trabalho/parte-1-v3`, `v4` e `v5/regras.md`).
- **Os achados da v3** (#245, issues #240 a #244) e a triagem que o worker da v4 fez de cada reprovação (`parte-1-v4-conferir.md`, "o que cada reprovação é").
- **As notas do dono da v2, v3 e v5** (`video-dados/retro-respostas/feedback-dono-parte-1-v*.md`). Um ponto acusado conta como **real** quando o dono o apontou na mesma hora, ou quando o conserto entrou na versão seguinte. Conta como **falso** quando a triagem achou a causa, como o Whisper que ouviu errado ou a demo que conta como mapa. O resto fica **sem confirmação**.
- **O custo** vem da tabela "tempo por grupo" do conferir da v4: 2841 s, ou 47 min, um grupo por vez, com `nice 19`. Cada trava leva o tempo do grupo inteiro em que roda. Ninguém mediu uma trava sozinha.

## O resumo

| Grupo | Travas | Proposta |
|---|---|---|
| T1 Ficam como estão | 26 | nada muda |
| T2 O conferir repete o montar e só deu alarme falso | 4 | viram nota experimental no conferir; o montar continua duro |
| T3 Caras ou barulhentas | 5 | nota experimental, e o relatório mostra só os 5 maiores pontos |
| T4 Nunca rodaram numa versão | 14 | nota experimental; rodam na v6; a que não acusar nada real até a retro da parte 3 sai |
| T5 Feitas para 1 caso já consertado | 6 | saem do registro e viram 1 linha na lista do worker |
| T6 Uma frase do dono, várias travas | 24 | 8 ficam duras, uma por frase; 16 viram nota da dura (a `montar-recorte-por-dentro` junta com a `montar-recorte-interno`, do T1) |

Se o dono aprovar tudo, ficam **34 travas duras**: as 26 do T1 e as 8 do T6. Outras **39 viram nota experimental**: 4 do T2, 5 do T3, 14 do T4 e 16 do T6. As **6 do T5 saem**.

## O que os números mostram

1. **Das reprovações duras do conferir da v4 e da v5, nenhuma era um defeito novo do corte**, salvo uma. A troca de tela, a frase do roteiro, o mapa sem peça nova e a legenda igual à fala acusaram as mesmas horas nas duas versões. Os motivos foram o logo que escurece a câmera, o Whisper ouvindo "merch FK" e a demo que conta como mapa. A exceção é o `fundo-unico` em 02:32–02:38, que a triagem da v4 julgou "diferença pequena". O dono reclamou desse mesmo ponto (2:37) na v5: o alarme falso de todo dia ensinou a ignorar o verdadeiro.
2. **O `fundo-unico` é a trava de imagem mais precisa.** Na v3, 5 das 15 regiões acusadas caem nos pontos que o dono marcou: 0:47, 1:18, 2:05, 2:36 e 2:55.
3. **A `revelacao-sem-fantasma` é a mais barulhenta: 64, 65 e 53 pontos.** Ela acertou 2:05 e 2:36 da v3, e nenhum dos dois pontos que o dono marcou na v5 (1:55 e 2:37). A triagem da v4 diz que a maior parte dos pontos é a área apagada do próprio padrão. Isto corrige o que esta retro disse antes: quem previu o 2:37 da v5 foi o `fundo-unico`, e não a revelação.
4. **O `bloco-trocado-na-pausa` acertou 2 de 44.** Os dois são o 5:34 (o rosto muda 17% de tamanho) e o 6:02 (o tom de sala muda 9,5 dB) da v5; os outros 42 não têm confirmação.
5. **As travas que pegariam as notas repetidas do dono não rodaram.** São o `take-limpo` (os tropeços, itens 3 e 6 da v5), o `recorte-do-dono` (o cabelo, item 8: na v3 acertou 19 de 21) e o `fim-de-take` (o olhar de lado, item 11). Não rodaram na v5, porque o grupo não estava no comando.
6. **O conferir custa 47 min por versão.** Quatro grupos levam 89% desse tempo: `fala` (778 s e 4 GB), `fundo` (627 s), `regras` (608 s) e `revelacao` (520 s). Nas v4 e v5, o grupo `fala` passou nas duas, e o `montar regras` já mede a aceleração no plano.
7. **Uma frase do dono vira até 6 travas.** "O motion é mais bonito; o tldraw perde a força" virou `paleta-do-mapa`, `mapa-traco-e-letra`, `mapa-contraste`, `mapa-fundo-do-motion`, `mapa-sem-barra-lateral` e `etiqueta-arredondada`. Três pares medem a mesma coisa:
   - `quadro-tela-cheia` e `fundo-de-borda-a-borda`;
   - `peca-fora-da-camera` e `canto-da-camera-livre`;
   - `passo-novo-por-ponto` e `um-passo-por-revelacao`.
8. **As 40 travas de antes da edição nunca rodaram numa versão da parte 1.** São as do roteiro, do mapa, do treino e do laço, que nasceram em 17/12 para a parte 2. O teste delas é o mutante; não há registro guardado de reprovação num roteiro real.

## O que esta triagem não mede

- **O tempo de cada trava sozinha.** O custo é o do grupo; medir uma por uma pede rodar o conferir trava a trava, que é processo pesado.
- **Os pontos sem confirmação** do T3 (42 do `bloco-trocado`, cerca de 50 por versão da revelação) e o "duvidoso" da `ultima-palavra` (39 na parte 2 v2). Só o olho do dono separa o real do falso nesses pontos.
- **As travas de antes da edição** no roteiro e no kit da parte 2. Esta triagem não as rodou de novo.
