# Padrões de copy

O "code standards" do texto do dono: roteiro, post e página, em inglês ou português. Quem escreve lê antes; quem revisa recebe só este arquivo e o texto. Cada linha aponta para onde a regra mora: para mudar a regra, mude lá.

## As regras

"Só leitura" quer dizer que nenhum comando confere: depende de quem revisa. Os comandos começam com `python -m scripts.video`.

Pergunta e advérbio são livres em roteiro, post, página e bio (dono, 25/12): não acuse uma frase por isso. A dupla seca "The rest? None." continua fora (`escrita-pergunta-seca`).

| Regra | Vale em | Em uma linha | Onde mora | Quem confere |
|---|---|---|---|---|
| `escrita-4us` | todos | Urgente, útil, única e ultraespecífica: o fato, o número ou o nome no lugar de "muito bom" | [`escrita.md`](escrita.md) | só leitura: o revisor responde uma pergunta para cada U |
| `escrita-frase-ativa` | todos | Quem faz vem primeiro. Passiva passa quando não se sabe quem fez | [`escrita.md`](escrita.md) | `escrita` |
| `escrita-frase-simples` | todos | Sem oração dentro de oração. "Porque" é permitido | [`escrita.md`](escrita.md) | `escrita` |
| `escrita-frase-curta` | post, página | Uma ideia por frase. Roteiro não tem teto de palavras | [`escrita.md`](escrita.md) | `escrita` |
| `escrita-palavra-comum` | todos | A palavra do dia a dia: "use", não "utilize" | [`escrita.md`](escrita.md) | `escrita` |
| `escrita-paragrafo` | post, página | Parágrafo de até duas linhas | [`escrita.md`](escrita.md#as-10-diretrizes) | `escrita` |
| `escrita-imagine` | todos | Mostre a cena acontecendo, sem mandar "imagine" | [`escrita.md`](escrita.md#as-10-diretrizes) | `escrita` pega a palavra; a cena, só leitura |
| `escrita-conversa` | todos | Quem lê aparece no texto: "you", "your" | [`escrita.md`](escrita.md#as-10-diretrizes) | `escrita` |
| `escrita-sem-ponte` | post, página | Uma ideia puxa a outra: conectivo, "it", "that" ou a mesma palavra | [`escrita.md`](escrita.md#as-10-diretrizes) | `escrita` |
| `escrita-uma-pessoa` | todos | "You", "your", "você": fala com uma pessoa, nunca com um grupo | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-detalhe` | roteiro | Sem nome de arquivo, número de linha ou nome de função na fala | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-dois-pontos` | roteiro | Sem dois-pontos falados: ligue as partes como numa conversa | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-nao-diria` | todos | Vá direto ao fato, sem "the funny part", "one more warning" ou "it's that simple" | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-ao-vivo` | roteiro | Não promete criar a coisa ao vivo | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-relembrar` | todos | Relembre pelo nome ("Remember the map?"), sem listar as etapas outra vez | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-email` | roteiro | A fala diz só que o link está na descrição; a página é que pede o email | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-comentario` | todos | O convite diz o que comentar | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-quem-fez` | todos | "I put 16 bugs in it", não "it got broken" nem "I had 16 bugs put in" | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-pergunta-seca` | todos | Sem "The rest? None." | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-fragmentos` | todos | Sem pedaços sem verbo em sequência ("No plug. No socket.") | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-bloco` | post | Bloco de até duas linhas | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita` |
| `escrita-nota-atendida` | todos | O trecho que ele criticou não volta igual | [`escrita.md`](escrita.md#as-regras-dos-lotes-3-e-4) | `escrita`, com as notas da pasta pessoal |
| `escrita-expressao` | todos | A expressão que ele já trocou não volta | [`escrita.md`](escrita.md#as-regras-dos-lotes-3-e-4) | `escrita`, com a lista da pasta pessoal |
| `escrita-lado-da-tela` | roteiro | Diga quem fez, não "on the right it…" nem "both sides" | [`escrita.md`](escrita.md#as-regras-dos-lotes-3-e-4) | `escrita` |
| `escrita-ponto-final` | post | Linha de post sem ponto no fim | [`escrita.md`](escrita.md#as-regras-dos-lotes-3-e-4) | `escrita` |
| `escrita-um-video-so` | roteiro | A fala não cita partes ("in this part"): o vídeo é um só | [`escrita.md`](escrita.md#as-regras-dos-lotes-3-e-4) | `escrita` |
| `escrita-so-o-canal-dele` | todos | O texto passa na frase que só o canal dele pode dizer | [`identidade.md`](revisor/identidade.md) | só leitura: o revisor responde a pergunta do canal |
| `escrita-sem-saber-tudo` | todos | Conta o que testou e viu, nunca como quem já sabe tudo | [`identidade.md`](revisor/identidade.md) | só leitura: o revisor responde a pergunta da certeza |
| `escrita-gancho` | post, roteiro | A primeira frase traz algo curioso e útil que muita gente não sabe | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `escrita-ligada` | todos | Duas frases da mesma ideia viram uma, ou a segunda retoma a primeira | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `escrita-ponte` | roteiro | Cada etapa puxa a seguinte: do prompt não se pula para o resultado | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `escrita-jargao` | todos | Termo técnico só quando o texto o ensina ou a pessoa já o usa | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `escrita-metafora` | roteiro | A metáfora abre a explicação e sai: depois, fala-se da coisa em si | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | `escrita`, com as palavras e a última cena na spec; sem a spec, só leitura |
| `escrita-clara` | todos | Quem não viu a tela entende de quem e do que a frase fala | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `escrita-convite-com-motivo` | roteiro | Promessa, prova e então o convite, que diz o que a pessoa ganha | [`escrita.md`](escrita.md#as-regras-tiradas-das-revisões) | só leitura |
| `sem-explicacao-repetida` | todos | O que já foi explicado não se explica de novo, nem com outras palavras | [abaixo](#o-que-já-foi-explicado) e [registro](regras-antes-da-edicao.json) | só leitura; `escrita --todas` ajuda; no roteiro, `voz` trava entre cenas |
| `explica-antes-de-usar` | todos | O termo novo é explicado antes de ser usado | [registro](regras-antes-da-edicao.json) | `voz` no roteiro; no resto, só leitura |
| `roteiro-com-a-minha-voz` | roteiro | Conversa com um amigo, não apresentação | [`fala.md`](fala.md) | `voz` |
| `frase-com-conectivo` | roteiro | As ideias se ligam (so, and, but, because). Três frases picadas em sequência soam a IA | [registro](regras-antes-da-edicao.json) | `voz` |
| `contracao-como-eu-falo` | todos | "Don't", "it's", "there's". A forma cheia soa a texto escrito | [registro](regras-antes-da-edicao.json) | `escrita`; no roteiro, também o `voz` |
| `palavra-que-eu-nunca-diria` | todos | Só palavra que ele usa | [registro](regras-antes-da-edicao.json) | `escrita`; no roteiro, também o `voz` |
| `meu-termo-fica` | todos | O termo que ele escolheu fica, sem sinônimo | [registro](regras-antes-da-edicao.json) | `escrita`; no roteiro, também o `voz` |
| `roteiro-quem-faz-e-onde-esta` | roteiro | Quem assiste roda e vê; quem edita, apaga e testa é o agente | [registro](regras/roteiro-c12.json) | `voz` |
| `unslop` | todos | Sem marca de texto de IA: "not just X, but Y", "testament", elogio vazio | [`unslop`](../../.agents/skills/unslop/SKILL.md) e, na fala, [`roteiro-falado.md`](../../.agents/skills/unslop/roteiro-falado.md) | só leitura |

## O que já foi explicado

Quem já entendeu para de prestar atenção na segunda vez. Leia o texto inteiro antes de julgar: a segunda explicação costuma estar longe da primeira, com outras palavras.

| | Texto |
|---|---|
| Errado | "A seam is a place where you can swap one part. [...] Now we add a seam, which is a spot where you can change a piece." |
| Certo | "A seam is a place where you can swap one part. [...] Now we add a seam in front of the database." |

Não é repetição: usar de novo o termo já explicado, um resumo de uma linha no fecho, um passo que se faz duas vezes, a pergunta que abre a cena seguinte.

## Quem lê: a persona

A persona é privada e não mora neste repositório. O caminho dela fica na chave `persona_da_copy` do `config.json` da pasta pessoal (`scripts/pessoal.py`), relativo a essa pasta. Quando ela existe, chega no pedido, depois deste arquivo, entre `<PERSONA>` e `</PERSONA>`. Use-a para julgar se a frase serve a essa pessoa e nunca copie nada dela na resposta. Sem ela, o comando avisa que rodou sem persona.

## Para quem revisa

Julgue só o que está escrito, regra por regra, nas que valem para o tipo. O jeito de responder está nas [perguntas do revisor](revisor/perguntas.md).

## Como este padrão cresce

Correção do dono que se repete vira regra: uma linha na tabela, com a data no registro, o exemplo ruim, o bom e um teste. O que o código não separa fica "só leitura". Depois de cada mudança, `comparar-revisores` mede acertos e alarmes falsos no banco de textos ([`escrita.md`](escrita.md#o-banco-de-textos)).
