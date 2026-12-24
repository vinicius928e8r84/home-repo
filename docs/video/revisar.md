# Página de revisão do vídeo

O dono assiste ao vídeo e deixa notas no segundo, no quadro, no ponto da tela e na fala exatos. As notas se juntam enquanto ele assiste; no fim, "Send notes" manda todas ao agente.

**Toda versão nova vai ao dono só por esta página.** Não se monta outro player, outra página de comparação nem se manda o mp4 solto. Fechou a versão, é este caminho:

1. O `montar` (`final`, `tudo`), ao terminar o vídeo inteiro, imprime o comando exato: `revisar <novo.mp4> --antes <versão anterior> --notas <notas do dono sobre a anterior>`. A anterior é a versão `-vN` menor mais próxima na mesma pasta; as notas são o `feedback-dono-<parte>-v<N>-*.md` mais recente de `video-dados/retro-respostas/`.
2. Rode esse comando; ele abre a página no servidor do chief.
3. O dono manda as notas; elas são guardadas sozinhas, sem ninguém copiar: `revisar <mp4 que ele viu> --guardar` (com `--pasta` se a página não está em `.lavish/revisar-<nome>/`) lê o que o Lavish recebeu e grava `video-dados/retro-respostas/feedback-dono-<parte>-<versão>-<ddmm>.md` (títulos Concrete fixes, Taste, Praise; itens `N. m:ss–m:ss "fala": texto`), o formato que a retro lê e que o `--notas` reabre. O texto que a página manda ao agente já pede esse passo. Só vale a sessão do Lavish cujo arquivo é exatamente a página dessa versão (caminho resolvido) e o pedido cujo pacote traz o nome exato do vídeo; a página tem de existir e ser do mesmo arquivo. Sem esse par, recusa: sessão de outro worktree ou de outra versão nunca entra. Rodar `revisar` de uma versão nova com `--antes` guarda antes as notas pendentes da anterior, se ainda não estiverem em arquivo. Sem Lavish ligado: `--guardar-de <arquivo ou ->` com o texto copiado da página.
4. Antes de avisar que a versão está pronta, rode `python -m scripts.video entregar <novo.mp4>` (trava `revisar-antes-do-dono`, em [`travas/edicao.md`](travas/edicao.md)): recusa, dizendo o comando, se não há página dessa versão, se ela foi gerada de outro arquivo, se não compara com a anterior, se abriu sem as notas da anterior ou se as notas abertas não são `feedback-dono-<parte>-v<anterior>-*.md` da mesma parte e da versão anterior.

```
python -m scripts.video revisar <video.mp4> [--antes <versão anterior.mp4>] [--notas <notas.md | notas.json>] [--palavras <ouvido.json>] [--legendas <legendas.ass>]
```

- Escreve `.lavish/revisar-<nome>/` (o vídeo entra por hardlink ao lado do `index.html`, com caminho relativo) e abre a página no servidor Lavish do chief (porta 4388). `--sem-abrir` só escreve; `--pasta` escolhe outra pasta.
- As palavras vêm do JSON do `conferir --ouvido` (`--palavras`, ou `trabalho/<nome>/ouvido-conferir.json`); sem ele, das legendas do `montar`, com o tempo aproximado. As cenas vêm do `legendas.ass` (estilo `Cena`).
- `--notas` aceita o JSON que a própria página manda (para reabrir uma revisão) ou um `.md` com itens numerados: `3. 1:07–1:09 "a fala citada": o que está errado`. O título da seção dá o tipo (`Taste`, `Praise`; o resto é `fix`). Item sem hora vai para a hora da cena citada entre aspas, ou das palavras citadas; sem nada disso, vale para o vídeo inteiro.

## Na página

| Tecla ou gesto | O que faz |
|---|---|
| `Space`, clique no vídeo | toca ou pausa |
| `←` `→` (`Shift`: 5 s) | volta ou avança 1 s |
| `,` `.` | um quadro para trás ou para a frente |
| `N`, botão New note | pausa e abre a nota no tempo e quadro de agora |
| arrastar no vídeo | marca o ponto da tela (caixa em frações do quadro) |
| clicar ou selecionar palavras | prende a fala à nota aberta; com a nota fechada, pula para a palavra |
| `F`, botão Full screen | abre o vídeo ocupando a tela; `F` ou `Esc` volta no mesmo tempo |
| `>` `<`, botão da velocidade (mostra a atual) | 1x, 1.25x, 1.5x, 1.75x ou 2x, sem mudar o tom da voz |
| `O` | troca para a versão anterior no mesmo tempo (com `--antes`) |
| `Enter` / `Esc` | salva / fecha a nota |

**Tela cheia.** O iframe do Lavish não dá permissão de tela cheia (`allow="fullscreen"`), então `requestFullscreen` é sempre recusado lá dentro. Por isso o botão e o `F` abrem `cheia.html` (cópia do `index.html` que o `revisar` escreve ao lado; o Lavish a serve sem o token que o `index.html` exige) numa janela do tamanho da tela. O vídeo segue no mesmo tempo, velocidade e versão. O navegador só libera a tela cheia de verdade com um gesto dentro da própria janela: o primeiro clique ou tecla nela esconde a barra do navegador. Lá se anota do mesmo jeito, e cada nota vai para a página do Lavish enquanto é digitada; fechar a janela não perde nada. O envio continua na página do Lavish. Se o navegador bloquear a janela, o vídeo cresce dentro da própria página; se o Lavish for fechado antes, a janela guarda as notas e mostra o texto para copiar. A lógica está em `pagina/telao.js`.

**Velocidade.** A escolha fica ao pausar, pular, clicar numa nota, ir à tela cheia e recarregar. O tempo e o quadro das notas são sempre os do vídeo. A comparação de 3 s entre o velho e o novo toca em 1x.

Cada nota é guardada a cada tecla digitada (e ao mudar tipo, caixa ou fala), sem precisar de Enter, e volta ao reabrir a página. Elas ficam no `localStorage` do navegador; dentro do Lavish (iframe sem origem, sem `localStorage`) ficam no estado da aba do Lavish. O iframe do Lavish não tem `allow-modals`, então a página não tenta avisar ao fechar a aba: um selo "N notes not sent" fica visível até o envio (e volta a aparecer com qualquer nota nova ou editada). "Send notes" monta o texto (markdown e JSON com tempo, quadro, caixa, palavras, tipo e texto), chama `window.lavish.queuePrompt` e mostra o texto para copiar.

A página segue o contrato de voto com um item (`Video review of <arquivo>`): `python -m scripts.video.votar .lavish/revisar-<nome>` aprova. A trava não entra no iframe do Lavish, então vota na pasta, não na URL da sessão.

## O revisor por IA (Neon)

`python -m scripts.video conferir <mp4> --neon <pasta>` dispara o Neon (vídeo inteiro, em segundo plano) ao mesmo tempo que o conferir, porque os dois leem o mesmo arquivo. Nas rodadas seguintes, `python -m scripts.video neon <mp4> --pasta <pasta> --mudou <janelas.json> --notas-antes <notas do Neon da versão anterior>` corta com `-c copy` só os trechos mudados ±2 s e os manda com as notas daqueles minutos, o roteiro (`--roteiro`) e o `--o-que-mudou`; as notas do resto descem pela lista de cortes (`revisar --antes`). `--previa` manda uma prévia leve no lugar do final na primeira revisão. As janelas são uma lista JSON `[{"t0", "t1"}]`. O `agy` e a cota Gemini são os do dono; o token nunca é lido.
