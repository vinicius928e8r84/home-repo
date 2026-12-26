# Retro: por que postar no X pediu cinco PRs

Medido em 25/12 às 08:45 (Europa Central), só pelo histórico do git e por dois relatórios de revisão (#498 e #500). Os horários são dos commits de 25/12.

## Resposta curta

Cada PR abriu um jeito novo de postar antes de o anterior chegar à `main`, e umas saíram de dentro das outras. Nenhuma está na `main`: lá não existe `scripts/posts_x`. A branch mais completa, `x-um-clique`, saiu das outras antes dos consertos e **ainda tem defeitos que as revisões acharam e outras branches já consertaram**.

## As PRs e as branches

São seis branches para cinco PRs. O git prova a #473 (commit `f36b744`), a #498 e a #500 (relatórios de revisão). A #494 como vídeo é dedução: é a base das duas. A #513 é `x-revisar` ou `x-um-clique`; sem GitHub não deu para confirmar.

| PR | Branch | Começo | O que trouxe | O que repetiu ou desfez |
|---|---|---|---|---|
| #473 | `x-robo-api` | 01:06 | fila e envio pela API, desligado | 8 commits de conserto até 03:52 (+720 e -83 linhas em `scripts/posts_x`) |
| #494 (dedução) | `x-robo-video` | 01:34 | vídeo curto e registro do que saiu | às 07:08 refez o envio do anexo e a hora da tentativa |
| #498 | `x-robo-site` | 03:51 | robô que usa o site | segundo caminho automático, também desligado |
| #500 | `x-mao` | 04:11 | página para o dono postar à mão | às 07:07 refez a imagem e o "já postei" |
| #513 (a confirmar) | `x-revisar` e `x-um-clique` | 04:42 | revisão, agenda, app, um toque | mexeu de novo na página de postar da #500 e juntou a #498 |

## Por que cinco

1. **O caminho mais simples veio em quarto.** Postar à mão não precisa de robô nem de login de escrita, mas só apareceu às 04:11, depois da API, do vídeo e do site.
2. **As branches se copiaram em vez de esperar a `main`.** `x-um-clique` contém a #473, a primeira versão da #500 e a #498, com 49 commits em `scripts/posts_x`.
3. **O conserto ficou na branch revisada.** `x-um-clique` não tem `976ac7a` nem `4a9b1ae` (de `x-mao`), nem `679d543` e `f82e7d8` (de `x-robo-video`). Juntá-la com `x-mao` dá conflito em `mao.py`, `mao.html` e `test_mao.py`; com `x-robo-video`, em `publicar.py`.

## Defeitos achados tarde

| Defeito | Achado | Hoje em `x-um-clique` |
|---|---|---|
| Texto antigo com a imagem do post novo | revisão da #500 | **continua**: a imagem da versão antiga responde 200 com a imagem nova; em `x-mao` responde 409 |
| Post que nunca saiu aparece como publicado | revisão da #500 | **continua**: "I tested claude.ai" e depois "I tested cursor.com" dá `postado = True` e 409; em `x-mao`, `False` e 200 |
| O clique em enviar espera sem conferir de novo o botão de parar | revisão da #498 | mesma linha, `site.py:98` (lido, não rodado) |
| Link de qualquer conta vale como confirmação | revisão da #498 | mesma lógica, `site.py:144` (lido, não rodado) |
| Os testes do robô do site são pulados sem Playwright | revisão da #498 | continuam: `Ran 8 tests`, `OK (skipped=8)` |
| Voto ou registro muda durante a subida do vídeo | `3d98882`, conserto em `679d543` | conserto ausente |
| Qualquer voto sem número parava tudo | criado em `9246d21` (03:34), corrigido em `b49ed2e` (03:43) | corrigido |

## Mudanças de processo, em ordem de ganho

**1. O conserto de uma revisão chega a toda branch que contém o código revisado.** Antes de juntar uma PR, listar as branches que contêm o commit revisado (`git branch -r --contains <sha revisado>`) e exigir nelas o commit do conserto.
- Prova: `3d52b3f` está em `x-um-clique`; `4a9b1ae` e `976ac7a`, não. Os dois defeitos foram reproduzidos lá.
- Teria pego: as duas primeiras linhas da tabela e a do vídeo.
- Tamanho: pequeno, uma checagem de umas 30 linhas mais o teste em `scripts/crew.py mesclar`.

**2. Uma PR por vez sobre o mesmo código.** Não abrir PR que nasce de outra ainda não revisada; a próxima sai da `main`, depois do merge.
- Prova: `2e0e595` (página à mão) saiu às 04:11, `aa4f6c1` mexeu nela às 04:42 e os consertos da revisão só vieram às 07:07.
- Teria evitado: os conflitos em `mao.py`, `mao.html`, `test_mao.py` e `publicar.py`.
- Tamanho: pequeno, uma regra de 2 linhas em `.agents/skills/chief-of-staff/SKILL.md`.

**3. O caminho manual primeiro.** Na triagem, perguntar "qual é o jeito mais simples de o dono fazer isso hoje?" e entregar esse antes de qualquer robô.
- Prova: `6d15db1` (API, 01:06) e `dcf6cce` (site, 03:51) vieram antes ou perto de `2e0e595` (04:11), e os dois caminhos automáticos nasceram desligados.
- Teria evitado: provavelmente a #498 nesta rodada. É julgamento, não medida.
- Tamanho: pequeno, uma pergunta em `.agents/skills/triagem-de-pedido/SKILL.md`.

**4. Teste de navegador roda no GitHub, e teste pulado reprova.** Instalar Playwright e Chromium e falhar se `test_site` ou `test_mao_pagina` forem pulados.
- Prova: `.github/workflows/freios.yml:74` instala só `requirements-montar.txt`, e o Playwright está em `scripts/video/requirements.txt:3`. A linha 77 roda os testes sem olhar os pulados; a conferência de pulos lê só a saída dos freios.
- Teria pego: a verificação verde sem os 8 testes do robô.
- Tamanho: médio, cerca de 10 linhas no workflow, mais o tempo de instalar o navegador a cada rodada.

**5. Lista curta de falhas antes de escrever código que publica.** O autor escreve um teste para cada pergunta: o que muda entre ver e tocar? E durante uma espera? E se a resposta for de outra conta? E se o processo cair no meio?
- Prova: `ee0cf15`, `3d98882` e `939f1f8` são testes dessas perguntas, escritos só às 07:06 a 07:08, horas depois do código.
- Teria pego: imagem trocada, voto durante a subida, espera no clique e link de outra conta.
- Tamanho: pequeno, 4 linhas em `.agents/skills/implement/SKILL.md`.
