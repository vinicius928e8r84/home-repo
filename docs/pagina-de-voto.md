# Página de voto do dono: o contrato e a trava

Toda página que pede um voto ao dono (as de `/tmp/protos-web`, a `/voto` do treino) passa por uma trava antes de o worker avisar o chief: um teste que abre a página no Chromium sem tela, vota em cada item até o fim e exige o resumo para copiar. A trava existe por causa de 16/12: a página `quadro-cena-r2` escondia o resultado no fim (`#fim{display:none}` no CSS e `style.display = ''` no código), e o dono votou os 9 Cartões e viu uma página em branco.

```
python -m scripts.video.votar <url | pasta | arquivo.html> [...]
```

Sai com 0 se todas passam, 1 se alguma reprova (cada reprovação diz o conserto) e 2 se a trava não pôde rodar (sem Chromium, sem Playwright, página que não existe). Vota sempre numa janela nova do navegador: não herda voto guardado e nunca grava voto de verdade (veja "O que a trava não prova").

## O contrato

Seis atributos `data-voto-*`. Os três primeiros são obrigatórios; o último, só no teste cego.

| Atributo | Onde | O que diz |
|---|---|---|
| `data-voto-itens` | um elemento qualquer | Lista JSON com o texto de cada item a votar, na ordem: `'["en-hubble-04", "en-tos-01"]'`. O número de itens é o número de votos que a trava dá. Cada texto tem de aparecer no resumo. |
| `data-voto-opcao` | cada botão ou opção que registra um voto | O valor é livre, mas é ele que o resumo escreve na linha do item (`par-01: A`; pode vir com mais texto, como `par-01: quadro (voto A)`). A trava clica em uma opção visível e habilitada por item, girando entre elas, e anota o valor votado em cada item. |
| `data-voto-resumo` | o bloco ou caixa de texto com o resumo que o dono copia | Só aparece (visível e preenchido) depois do último voto. Depois dele, está visível e tem, para cada item de `data-voto-itens`, uma linha com o item e o valor votado nele. Com um item só, pode já estar visível antes. |
| `data-voto-avancar` | o botão que confirma ou avança depois de votar, quando o voto não avança sozinho (opcional) | Clicado depois de cada voto, se estiver visível e habilitado. |
| `data-voto-concluir` | o botão que abre o resultado (opcional) | Clicado depois do último voto, se estiver visível e habilitado. |
| `data-voto-concorrentes` | o parágrafo que diz ao dono quem concorre (obrigatório no teste cego) | Lista JSON dos nomes combinados com o dono: `'["Opus 5.6", "Neon"]'`. Os mesmos nomes aparecem no texto do parágrafo, à vista antes do primeiro voto. |

Os atributos podem ser postos pelo código da página (`setAttribute`), desde que existam quando a trava os lê: `data-voto-itens`, `data-voto-opcao` e `data-voto-resumo` na carga e a cada passo.

Exemplo mínimo, de uma página que mostra um item por vez e o painel do fim:

```html
<meta name="viewport" content="width=device-width, initial-scale=1">
<div id="voto" data-voto-itens='["par-01", "par-02"]'>
  <button data-voto-opcao="A">A</button>
  <button data-voto-opcao="B">B</button>
</div>
<div id="fim"><textarea data-voto-resumo readonly></textarea></div>
```

Voto único (uma escolha e um botão Votar): `data-voto-itens` com um texto só, o que a página escreve ao registrar (`'["Voto registrado"]'`); `data-voto-opcao` nos botões de rádio; `data-voto-avancar` no Votar; `data-voto-resumo` na linha de estado.

Páginas de exemplo, uma de cada forma (um item por vez; votar, avançar e ver o resultado; voto único): `scripts/video/dados_de_teste/votar/`.

## O teste cego e quem concorre

No teste cego o dono vota sem saber quem fez cada versão, mas tem de saber quem está concorrendo. Em 24/12 ele votou em três versões de um texto e só depois soube que o Opus 5.6, o Neon e o Helium não estavam entre elas.

```
python -m scripts.video.votar <página> --gabarito <gabarito.json>
```

O gabarito diz, por item, de quem é cada letra: `{"abertura": {"A": "Neon", "B": "Opus 5.6"}}`. Ele fica fora da pasta da página, que é servida ao dono. Os itens do gabarito são os mesmos textos de `data-voto-itens`, e as letras de cada item são as opções dele (`A` casa com `Versão A`; "Tanto faz" e outras que não são letra ficam de fora). A trava reprova se:

- um nome de `data-voto-concorrentes` não está no gabarito, ou o gabarito tem um nome que a página não declara (a grafia é a mesma nos dois);
- o dono não lê os nomes na página;
- a página declara concorrentes e foi votada sem `--gabarito`, ou o contrário;
- falta ou sobra item no gabarito; num item, uma letra não tem botão, um botão de letra não tem dono ou um nome se repete;
- o gabarito está na pasta da página;
- um nome está num botão de voto (texto ou atributo), ou a página liga letra e nome (`A = Neon`, `"A": "Neon"`) no texto ou no código.

A procura por quem entrega a resposta não é completa: não vê nome de arquivo de áudio ou imagem, script em arquivo à parte, rótulo ao lado do botão nem a ligação escrita de outro jeito. Quando a origem é uma URL, a pasta servida não é conhecida e não é conferida.

Quando passa, a trava imprime os nomes: eles vão no aviso ao dono, sem dizer qual é qual. Página sem `data-voto-concorrentes` e votada sem `--gabarito` não é tratada como cega. Se as opções dela são só letras (A/B, X/Y, Versão A), sai um aviso, que não reprova.

## A página de roteiro e o selo do `voz`

Uma página que mostra o roteiro ao dono (`data-pagina="roteiro"` no elemento principal) tem de trazer o resultado do `voz`. `python -m scripts.video.portao <mapa_fala.json>` roda o `voz` e a prosódia congelada, e só com 0 acusações imprime o trecho a colar:

```html
<p data-voz-resultado data-acusacoes="0" data-mapa-sha256="<64 letras hexadecimais do mapa>">voz: 0 acusações</p>
```

O selo é só o que a página diz: ele não vale por si. Por isso a página de roteiro é votada sempre com `--mapa <mapa_fala.json>`: o `votar` roda o `portao` nesse mapa e reprova se o `voz` acusa qualquer coisa nele, seja qual for o `data-acusacoes` da página. Também reprova a página sem o elemento, com `data-acusacoes` acima de 0 ou sem número, com um sha256 que não tenha 64 letras hexadecimais ou que não seja o do arquivo (o mapa mudou depois do `voz`, ou o selo é de outro mapa). Página de roteiro (com `data-pagina="roteiro"`, ou votada com `--roteiro` ou `--mapa`) votada sem `--mapa` reprova: o selo não pode ser conferido. O autoteste usa o mapa limpo de `scripts/video/dados_de_teste/votar/mapa-do-roteiro/`.

## O que a trava confere

1. O contrato: `data-voto-itens` é uma lista JSON de textos distintos; existe `data-voto-opcao`; existe `data-voto-resumo`. Se falta mais de um, a trava diz todos de uma vez.
2. Em cada item há uma opção visível e habilitada, e o clique nela funciona (botão coberto por outro elemento reprova).
3. Depois do último voto, o `data-voto-resumo` está visível. É o defeito de 16/12: o CSS escondia o painel e o código não o mostrava.
4. Antes do último voto (quando há mais de um item), o resumo não está visível e preenchido. Um resumo sempre à mostra esconderia a página que trava no meio.
5. O resumo não está vazio e lista todos os itens (um item só conta se aparece inteiro: `c1` não é achado dentro de `c10`).
6. Cada item recebeu o voto que a trava deu: a linha do item no resumo traz o valor da opção votada nele. Página que para de avançar no meio deixa itens sem o voto, e reprova dizendo quais.

7. No celular, emulado com 390 px de largura, ao abrir: a página tem a etiqueta `viewport`, sem a qual o celular a monta com 980 px e a encolhe; não passa mais de 8 px para o lado; nenhum texto, botão ou imagem fica cortado do lado direito, nem texto ou botão embaixo, por `overflow: hidden` ou `clip`; mostra tantas opções de voto quanto no computador; e não dá erro de código.

Cada reprovação sai com a linha `conserto:`. Uma página fora do contrato reprova com a lista do que pôr.

## O que a trava não prova

- **Não grava voto de verdade.** Todo envio (POST, PUT, DELETE) que a página faz a um servidor é barrado e respondido com `200 {}` pela trava, a não ser que a página esteja numa URL da própria máquina (`http://127.0.0.1:<porta>/...`). Por isso a `/voto` do treino se prova numa cópia do servidor com os dados numa pasta de teste (`TREINO_V2_PASTA`), nunca no endereço do dono: o voto de teste apareceria como último voto dele.
- **Não prova que o servidor guarda o voto.** Prova que a página, depois de votar, mostra o resumo.
- **No celular, só olha a página ao abrir.** A trava não vota nem rola a 390 px: bloco largo que só aparece depois de um toque ou no painel final passa. Corte por painel fixo, por elemento com `transform` ou com reticências (`text-overflow: ellipsis`) e texto só para leitor de tela (`clip-path`), painel recolhido (altura até 8 px) e texto com limite de linhas (`line-clamp`) são tomados por intencionais e passam. Imagem cortada na altura, conteúdo que sai pela esquerda e `<audio>` cortado também passam. A medida a 390 px é feita antes de votar, porque uma página local que guarda o voto reabre já votada. Se a página já tentou um envio, que é barrado, o erro de código que vem depois não conta.
- **Não julga a aparência.** Um resumo visível mas fora da tela, ilegível ou em cinza claro passa.
- **Não sabe o que foi combinado com o dono.** Confere a lista que a página declara; quem escreve a lista copia do pedido.
- **A ordem dos itens** não é conferida: a trava vota no que a página oferece e confere o resumo no fim.
- **O que o dono vê numa página que trava** não é julgado além disso: a trava só sabe que o voto não chegou ao resumo.

## Onde roda

O Chromium e o Playwright de Python só existem na VPS (`/home/factory/video-venv`, Chromium em `~/.cache/ms-playwright/chromium-*/`; `VOTAR_CHROMIUM` aponta outro executável). O CI não tem Chromium e não roda a trava no navegador: roda os testes de `scripts/video/test_votar_regras.py`, `test_votar_cego.py` e `test_votar.py`, que cobrem as regras (com os mutantes `test_mutante_*`), o contrato das páginas de teste, o servidor de pastas, a barreira de envios e o comando com uma página simulada. A prova no Chromium é local:

```
/home/factory/video-venv/bin/python -m scripts.video.votar --autoteste
```

Cada página de teste vota até o fim e deve passar, e cada defeito plantado nela deve reprovar: o painel do fim escondido (na `quadro`, exatamente o de 16/12), a página que trava no meio com o resumo sempre visível, o voto trocado no resumo, o resumo nunca escrito, na `cego`, o concorrente combinado que ficou de fora e os nomes escondidos e, na `roteiro`, o selo do `voz` ausente, com acusações ou com o sha256 quebrado. O autoteste sai com 1 se alguma página boa reprovar ou algum defeito passar. Rode-o depois de mexer na trava.

A trava roda com `nice 19`, em até 2 núcleos, e leva de 1 a 2 s por item.

Instalar o Playwright na venv, uma vez: `/home/factory/video-venv/bin/pip install playwright==1.63.0`.
