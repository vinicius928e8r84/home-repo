# Página de revisão do vídeo

O dono assiste ao vídeo e deixa notas no segundo, no quadro, no ponto da tela e na fala exatos. As notas se juntam enquanto ele assiste; no fim, "Send notes" manda todas ao agente.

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
| `O` | troca para a versão anterior no mesmo tempo (com `--antes`) |
| `Enter` / `Esc` | salva / fecha a nota |

As notas ficam no `localStorage` do navegador; dentro do Lavish (iframe sem origem, sem `localStorage`) ficam no estado da aba do Lavish, que volta depois de recarregar. "Send notes" monta o texto (markdown e JSON com tempo, quadro, caixa, palavras, tipo e texto), chama `window.lavish.queuePrompt` e mostra o texto para copiar.

A página segue o contrato de voto com um item (`Video review of <arquivo>`): `python -m scripts.video.votar .lavish/revisar-<nome>` aprova. A trava não entra no iframe do Lavish, então vota na pasta, não na URL da sessão.
