# Unslop em fala de vídeo

Limites do `unslop` quando o texto é o que o dono vai dizer na câmera. Em conflito, vale nesta ordem: o que ele escolheu ou aprovou, a voz e as notas dele, este arquivo, as regras do `SKILL.md`.

A voz dele está em `~/pessoal/voz/perfil.md` (`python scripts/pessoal.py voz/perfil.md`; fora de commit, PR e página) e em `docs/video/fala.md`. As notas, os trechos escolhidos (`escolhidos.json`) e a transcrição do que ele já gravou (`falado-*.txt`) ficam na pasta da parte, em `video-dados`. Leia a transcrição antes de cortar uma imagem ou um jeito de falar.

## Pode

- Trocar a frase que viola uma regra que vale para fala, dizendo o número da regra. As vizinhas ficam como estão.
- Trocar só a pontuação ou só uma palavra, quando isso basta.
- Entregar zero trocas. Na dúvida entre a regra e o jeito dele, a frase fica.

A frase nova diz a mesma coisa, em inglês simples, com contrações, e cabe num fôlego. A tradução embaixo acompanha.

## Não pode

- Tocar nos trechos que ele escolheu nem no que ele aprovou na página de revisão.
- Mudar fato, número, comando, pedido ao agente, `código`, [colchetes], termo técnico, título ou ordem das cenas.
- Inventar fonte, número, causa ou exemplo. Se a regra pede um dado que o roteiro não tem, a frase fica e a falta vai anotada.
- Reescrever a cena, juntar cenas ou cortar uma frase que carrega um fato.

## As regras na fala

| Regra | Na fala |
|---|---|
| 3, 5, 7, 8, 9, 10, 11, 12, 13, 14, 19, 24, 29, 31 | Valem inteiras. |
| 15, 16, 17, 18 | São de formatação. Não se aplicam à frase falada. |
| 20 | Corta frase de chatbot. Pergunta a quem assiste fica ("You ready?", "So how do I test it?"). |
| 22 | Corta elogio e concordância de abertura ("Great question!"). Abrir com "okay" ou com uma pergunta fica. |
| 23, 30 | Cortam enchimento de texto escrito. As marcas da fala dele ficam: okay, right?, kinda, just, look, so, really. |
| 25 | Corta conclusão genérica. A frase de efeito dele fica. |
| 26 | Corta metáfora abstrata. Termo que o vídeo ensina ou mostra fica (seam, adapter, hook, sandbox). |
| 27 | Pede o mecanismo ou o número que já está no roteiro. Humor, opinião e emoção dele ficam. |
| 28 | Não vale. Ele marcou frases picadas em sequência como "soa a IA" ("No plug. No socket."). Ligue as ideias com "so", "and", "but", e com "because" só se a causa já está no texto. |
| 32 | Corta metáfora de enfeite. A analogia que explica fica inteira (a luminária e a tomada, o mecânico ao telefone), e as imagens que são dele também: as que o vídeo usa como nome (brakes, walls) e as que ele já disse gravando (slop cannon, checks that bite). Expressão pronta que ele nunca disse sai. |
| 33 | Vale para frase telegráfica que não soa como fala. Pedaço de conversa fica ("Kinda stupid, right?"), e PR, CI e AFK também. |

## Entrega

Passe um bloco do roteiro por vez, uma regra por vez: com o roteiro inteiro num pedido só, o modelo achou apenas pontuação. Uma tabela `antes | depois | regra`, só com as frases que mudam. Pronto quando cada frase de fala foi conferida contra cada regra que vale, e um diff mostra que só as frases da tabela mudaram.
