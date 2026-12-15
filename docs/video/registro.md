# Registro, medidas e painel

Tudo o que acontece na produção de um vídeo vira uma linha de um registro único. Os dados ficam no repositório privado `video-dados`, uma pasta por parte, só texto. Os vídeos ficam no PC do dono; o repositório guarda `originais.json`, com nome, tamanho, duração e sha256 de cada arquivo.

```
video-dados/<serie>/parte-<n>/
  registro.jsonl   roteiro/   escolhas.json   lista-de-cortes.json   originais.json   retro.md
```

## A linha

Uma linha JSON por acontecimento, em `registro.jsonl`. O arquivo só cresce.

```json
{"quando": "2026-12-12T20:31:07-03:00", "serie": "software-factory", "parte": 2, "cena": 2,
 "etapa": "gravacao", "tipo": "tomada", "quem": "dono",
 "arquivo": "sf-v3 2026-12-12 20-30-11.mp4", "inicio_s": 4.2, "fim_s": 51.8,
 "tomada": 2, "variante": "cena-inteira",
 "medidas": {"ppm": 152, "recomecos": 1, "clareza_pct": 4.1, "pausas_05": 3,
             "tom_hz": 128, "tom_faixa_st": 6.4, "termos": {"callers": "colors"}},
 "checagem": {"ancora": true, "camera": true, "tela": true, "som_do_treino": false},
 "ferramenta": "video 0.1.0"}
```

Campos de toda linha: `quando` (com fuso), `serie`, `parte`, `etapa`, `tipo`, `quem` e `ferramenta`. Os outros dependem do tipo.

| Etapa | Tipo | O que a linha guarda |
|---|---|---|
| `ensaio` | `tentativa` | exercício, cena ou termo, `medidas`, o que a máquina ouviu |
| `gravacao` | `tomada` | arquivo, trecho, número da tomada, `medidas`, `checagem` |
| `takes` | `candidata`, `escolha` | a tentativa e as medidas; na escolha, a letra, o motivo, quem julgou, a folha lida |
| `edicao` | `decisao`, `versao` | o corte, o zoom, a peça revelada, a velocidade; na versão, o arquivo e o resultado de `conferir` |
| `revisao` | `comentario` | minutagem, texto do dono, a versão que resolveu |
| `publicacao` | `envio`, `numeros` | link, título, miniatura; depois, os números do YouTube |
| `retro` | `mudanca` | a mudança proposta, a medida que decide, o resultado |

`variante` marca o lado de um teste A/B (por exemplo `cena-inteira` contra `ponto-a-ponto`).

## As medidas de fala

`medir` calcula as mesmas medidas no ensaio, na gravação e no vídeo final. Medida que falha sai como `null` com o motivo em `erro`, e `checar` reprova a etapa.

| Medida | Campo | O que é | Alvo de partida |
|---|---|---|---|
| Clareza | `clareza_pct` | parte das palavras que o reconhecedor ouviu com menos de 50% de certeza | abaixo de 5% |
| Termos difíceis | `termos` | o que a máquina escreveu para cada termo da lista da parte | certo em 2 de 3 |
| Ritmo | `ppm` | palavras por minuto de fala | 150 a 165 |
| Recomeços | `recomecos` | voltas e repetições, por minuto | abaixo de 3 |
| Trecho limpo | `limpo_max`, `limpo_mediana` | palavras seguidas sem recomeçar | mediana acima de 15 |
| Pausas | `pausas_05`, `silencios_30` | pausas de 0,5 s ou mais; silêncios acima de 30 s | zero silêncio longo |
| Entonação | `tom_hz`, `tom_faixa_st` | altura da voz e a faixa dela, por cena | gancho acima do resto |
| Gramática | `gramatica` | erros conhecidos do dono, por mil palavras | caindo a cada parte |
| Custo | `min_por_min`, `tomada` | minutos gravando por minuto pronto; tomadas por cena | até 4; até 3 |

"Clareza" é o que uma máquina entendeu. Uma vez por parte o dono ouve 10 trechos de 5 s e marca "claro" ou "não claro"; a diferença entre o ouvido dele e a máquina fica no registro e corrige a leitura do painel.

## O painel

`painel` lê os registros de todas as partes e escreve uma página: um gráfico por medida, um ponto por gravação e por minuto diário, a parte nova ao lado da anterior, e o resultado de cada teste A/B com a medida que o decidiu.
