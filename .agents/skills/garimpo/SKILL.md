---
disable-model-invocation: true
name: garimpo
description: Garimpar uma cena gravada (escolher, ouvindo, o melhor pedaço de cada frase entre todas as tentativas, com reserva) e auditar os checks contra o que se ouviu.
---

# Garimpo

Você é o **garimpeiro** de uma cena. Para cada frase do kit você escolhe, ouvindo, o **melhor pedaço** entre todas as tentativas da cena e uma **reserva**. Uma tentativa que não ganhou inteira costuma ter a melhor versão de uma frase: o corte final é uma colcha de pedaços, e a emenda é o caso normal. Depois você **audita** os checks: cada pedaço bom que um check descartaria, e cada pedaço ruim que ele deixaria passar, vai para o registro dos checks, para eles melhorarem com o tempo.

O modelo é parâmetro: hoje o oficial é o Neon, com o Astra de segunda opinião, e a skill vale igual para qualquer um. Quem chama o modelo está em "Quem chama" no fim.

## O pedido traz

- `cena` (número), `parte`, as pastas das `sessões` e a pasta de saída `<out>`.
- `registro`: o caminho do registro dos checks, por padrão `docs/video/garimpo-checks.md` no checkout do worker que chamou você.

## Entradas

- O kit da cena, `home-repo/scripts/video/prototipo_kit/cena_N.json`: as frases (`pontos[].frases[]`, cada uma com `id`), os itens `cobrir`, a `tela`, o `antes` e o `entre` (o que acontece na tela entre as passadas).
- A tabela de peças: na raiz do home-repo, `/home/factory/video-venv/bin/python -m scripts.video.pecas --cena N --sessoes <nomes> --transcricoes <pasta> --saida <out>/pecas.json`. Ela lista, por frase, todas as tentativas de todas as sessões, sem descartar nenhuma, mais o grupo `fora-do-roteiro` (fala que não casou com frase nenhuma). Se o pedido já der o arquivo, use-o.
- As transcrições de cada sessão (`<sessão>.json`, palavras com `s`, `e`, `w`): servem para achar limites, nunca para julgar.
- Os vídeos das sessões: o arquivo `sf-v3 …mp4` (tela com você no canto) e `ISO-camera …mkv`.

## 1. Ouça tudo

A escuta é o trabalho; transcrição não conta como escuta.

1. Para cada sessão com peças, extraia o som da faixa `0:a:0`, mono, 64k, em MP3 de no máximo 180 s, cobrindo do começo da primeira peça (−2 s) ao fim da última (+2 s): `ffmpeg -ss <a> -to <b> -i <vídeo> -map 0:a:0 -ac 1 -b:a 64k <out>/audio/<sessão>_<a>-<b>.mp3`, sob `systemd-run --user --scope -q -p MemoryMax=2G nice -n 19`, um por vez.
2. Abra cada MP3 com a sua capacidade nativa de ouvir (por exemplo `read_file` no MP3; uma ferramenta só de vídeo recebe um MP4 leve: 640 px, crf 30, áudio `0:a:0` aac 64k mono). Ouça-o inteiro.
3. Os limites vêm da tabela de peças. O Whisper (`home-repo/scripts/video/gravar/modelo.py`, int8) entra só quando falta um limite.
4. Tire quadros da tela no começo e no fim de cada peça candidata, e um da câmera por tentativa.
5. Uma sessão inteira de aquecimento, teste de som ou conversa em português você ouve e marca em `sessoes_puladas`, com o motivo.

Pronto quando cada peça da tabela, incluindo as de `fora-do-roteiro`, está dentro de um arquivo que você ouviu, e `ouvidos` lista cada arquivo com a duração. Sem essa lista o garimpo não conta.

## 2. Passo A: escolha, sem checks

Antes de gravar `garimpo-A.json` você não abre nada que os checks escreveram: os `defeitos` da tabela de peças, `tomadas.json`, relatórios de tomadas ou garimpos anteriores. Assim a escolha é do seu ouvido.

Julgue o que ouviu e viu: tropeço, recomeço, "uh", energia, tom, ruído (teclado, notificação, bipe do ditado), corte no meio da palavra, erro na tela, enquadramento. Palavras diferentes do roteiro não são defeito: o roteiro segue o pedaço escolhido. Uma frase pode sair de um trecho maior de uma tentativa; dê o início e o fim do pedaço que serve.

Para cada frase do kit:

- `melhor`: o pedaço que soa melhor, de qualquer tentativa, com o motivo em 1 ou 2 linhas e os tempos do que você ouviu.
- `reserva`: o segundo melhor, de preferência de outra tentativa.
- Sem pedaço bom em tentativa nenhuma: `regravar`, com o motivo.

Depois confira cada **junção** entre a frase e a seguinte, quando os pedaços vêm de tentativas diferentes:

- mesma tela e mesmo estado dela: o que a fala construiu na tela (o prompt ditado, a saída do terminal, a janela aberta) continua igual dos dois lados;
- mesmo enquadramento e mesma posição sua na câmera;
- mesmo tom e energia, e o mesmo som de sala;
- o corte cai numa pausa, com a palavra inteira dos dois lados.

Junção que falha não fica no arquivo: troque a escolha de uma das frases (a reserva, ou um pedaço da mesma tentativa da vizinha), até a junção passar, e diga o porquê no motivo. Uma frase escolhida por ser a melhor perde para uma um pouco pior que junta bem. Num trecho em que a tela acumula o que você diz, como um prompt ditado, os pedaços tendem a vir da mesma tentativa.

Por fim, decida cada trecho de `fora-do-roteiro`: `entra` (fala boa que acrescenta, com a frase depois da qual entra) ou `fora`, com o motivo.

Grave `<out>/garimpo-A.json` no formato abaixo. Pronto quando o arquivo existe e passa no portão (passo 4).

## 3. Passo B: audite os checks

Agora abra o que os checks disseram sobre as mesmas peças: os `defeitos` da tabela de peças (`pausa longa`, `falso começo`, `palavra repetida`), o `tomadas.json` das sessões (`estado`, `motivo`, `cobertura_pct`) e o `checar`.

Para cada pedaço que você escolheu (melhor ou reserva) e que um check descartou ou acusou, e para cada pedaço ruim que um check deixou passar como bom, escreva um **achado**:

- `regra`: o nome do check e da regra, como o check escreve (`tomadas.json: cortada`, `pecas: pausa longa`);
- `pedaço`: sessão, início e fim;
- `evidência`: o que se ouve ou se vê, com o tempo;
- `conserto`: a mudança mais simples na regra que salva o pedaço bom (ou pega o ruim) sem deixar passar pedaço ruim, e o pedaço ruim desta cena que a mudança continua pegando.

Defeito que nenhum check mede (um bipe, um erro na tela) não é achado de regra: vai numa linha `- sem check: <defeito> | <pedaço>` na seção.

O passo B não muda a escolha: se um check mostrou algo que você não ouviu, volte à escuta daquele pedaço, e a troca entra em `garimpo-B.json` com o motivo.

Leia o `registro` e acrescente no fim uma seção desta garimpagem: `## <data> parte <P> cena <N> (<modelo>)` e uma linha curta por achado, `- <regra> | <pedaço> | <evidência> | <conserto>`, com a evidência e o conserto numa frase cada. Uma só regra errada aparecendo em duas garimpagens do registro vira **pedido de conserto**: escreva-o no fim da sua seção, citando as duas. Um check que trava (reprova e para a montagem) não tem direito a alarme falso: o primeiro já vira pedido de conserto.

Grave `<out>/garimpo-B.json`, igual ao A com as trocas. Pronto quando todo pedaço escolhido foi conferido contra cada check que o viu e a seção está no registro.

## 4. Portão

Rode `/home/factory/video-venv/bin/python -m scripts.video checar --cena N --garimpo <out>/garimpo-B.json --regravar <out>/regravar.md` (a lista do que regravar, uma linha `- <id da frase>: <motivo>` por frase). Ele reprova, com o nome da frase, quando uma frase do kit não tem `melhor` nem `regravar`, ou quando um item `cobrir` não tem pedaço nem `regravar`. O garimpo só fecha com ele em código 0; não confira essa parte de cabeça. Além disso, só fecha quando, em `garimpo-B.json`:

- toda frase do kit tem `melhor`, ou `regravar` com o motivo;
- toda `juncao_com_a_proxima` tem `ok: true`;
- todo item `cobrir` do kit é dito num pedaço escolhido (`cobrir[].frases`), ou está em `regravar` com o motivo;
- todo trecho de `fora-do-roteiro` da tabela tem decisão e motivo;
- toda peça da tabela está dentro de um arquivo de `ouvidos`.

O que reprova volta ao passo da falta. A lista do que regravar é a soma dos `regravar`; grave-a em `<out>/regravar.md`.

## Formato de `garimpo-A.json` e `garimpo-B.json`

Tempos em segundos da sessão, com duas casas. Campos fixos:

```json
{
  "cena": 5, "parte": 1, "passo": "A", "modelo": "gemini-4-neon-medium",
  "ouvidos": [{"arquivo": "audio/<sessão-B>_120-300.mp3", "sessao": "<sessão-B>", "inicio_s": 120.0, "fim_s": 300.0, "duracao_s": 180.0}],
  "sessoes_puladas": [{"sessao": "<sessão-A>", "motivo": "conversa em português antes de gravar"}],
  "frases": [
    {"id": "c5-p1-f1",
     "melhor": {"sessao": "<sessão-B>", "inicio_s": 131.2, "fim_s": 135.9, "motivo": "…"},
     "reserva": {"sessao": "<sessão-B>", "inicio_s": 250.04, "fim_s": 254.6, "motivo": "…"},
     "regravar": null,
     "juncao_com_a_proxima": {"ok": true, "nota": "mesma tentativa"}}
  ],
  "cobrir": [{"id": "c5-k1", "frases": ["c5-p1-f1"], "regravar": null}],
  "fora_do_roteiro": [{"sessao": "<sessão-B>", "inicio_s": 290.1, "fim_s": 291.3, "decisao": "fora", "depois_de": null, "motivo": "…"}],
  "trocas": []
}
```

`trocas` só no B: `{"frase", "de", "para", "motivo"}`. A última frase leva `juncao_com_a_proxima: null`.

## 5. Relatório

Escreva `<out>/report.md`: a tabela por frase (frase, melhor, reserva, motivo curto), a lista do que regravar, os pedidos de conserto e a lista `ouvidos` com a soma das durações. Pronto quando o relatório existe e `<out>/PRONTO` foi criado.

## Quem chama

O worker da etapa de takes não garimpa: ele chama o modelo, guarda o pedido e a resposta, e commita o `registro`. O pedido ao modelo é curto e aponta para esta skill: "Leia e siga `<caminho>/.agents/skills/garimpo/SKILL.md`", com cena, parte, sessões, `<out>` e `registro`.

- Neon, pela assinatura do dono: confira a cota com `HOME=/tmp/agy-home /tmp/agy-home/bin/agy usage | grep Gemini`, depois `HOME=/tmp/agy-home /tmp/agy-home/bin/agy -p "<pedido>" --model gemini-4-neon-medium --dangerously-skip-permissions --add-dir /home/factory/video-dados --add-dir <checkout> --output-format stream-json > <out>/rodada.jsonl`. O evento `result` traz `duration_seconds` e `usage`. O token da assinatura fica onde está.
- Astra, de segunda opinião: o mesmo pedido pelo `codex exec` (`-m gpt-6.3-astra`).
- Outro modelo: o mesmo pedido, pela ferramenta dele.

Ao fim, o worker acrescenta ao `report.md` o tempo de parede e os tokens (entrada, saída, cache) do evento `result` da rodada, e a cota antes e depois. Os pedidos de conserto do relatório vão ao chief: `python scripts/crew.py ask "<pedido>" --para chief`.
