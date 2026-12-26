# Post do X: do pedido à lista do dono

Vale para post novo e para refazer um que voltou com nota.

## 1. A frase dele vem primeiro

Todo pedido de post abre com uma frase literal do dono sobre aquele assunto, com a fonte (nota, áudio, chat, data). O gancho nasce dela. Nota que ele deixou no post vale como frase.

Sem frase, o post espera: mande ao dono uma pergunta curta, por exemplo "o que você pensou quando viu isso?". Fato e número sustentam o gancho; quem o abre é a frase.

## 2. O pedido ao Neon

Um assunto por pedido, com estes campos:

```text
FRASE DELE (literal, com a fonte):
NOTA DELE (se o post voltou):
FATOS (cada um conferido, com a fonte):
PROIBIDO AFIRMAR:
TRAVADAS (frases dele que ficam palavra por palavra):
EXEMPLOS: posts que ele aprovou, inteiros, e pares de antes e depois
FORMA: até 280 letras por parte, bloco de até 2 linhas no celular
```

A opinião dele entra como afirmação dele, inteira, sem "I think" nem "In my view". A `unslop` e as regras de roteiro e legenda ficam fora do pedido: elas mandam cortar a atitude que ele quer.

Depois, uma sessão nova do Neon lê em voz alta e muda só o bloco que falhar. Leia o que ela trocou antes de aceitar.

Exemplos reais, só na VPS, em `~/video-dados/persona/posts/tres-2512/neon/`:

- `t6.pedido.txt`: a escrita, com um post só. Os campos acima mandam: nele falta a FRASE DELE e sobram regras de roteiro.
- `t3.pedido.txt`: a leitura em voz alta, com vários posts.

## 3. Ele escolhe o gancho

O post chega com 2 ou 3 ganchos de ideias diferentes em "Trocar texto", o melhor já na frente. Mesma ideia com outras palavras conta como um. Todos passam pelos mesmos checks, porque ele pode escolher qualquer um.

## 4. Os checks

- `texto.problemas()` de `scripts/posts_x/texto.py` volta vazio (o arquivo chega à `main` com a [PR 590](https://github.com/vinicius928e8r84/home-repo/pull/590)).
- O [check de escrita](video/escrita.md) roda com `--tipo post --idioma en --spec ARQUIVO`, em cada parte e em cada gancho. Espere o comando terminar e relate todos os lados que ele mostrar (`spec`, `copy`, `funcao`). A spec segue o [modelo](video/revisor/spec-modelo.md); sem ela, o lado `spec` não roda.
- Uma foto a 390 px mostra no máximo 2 linhas por bloco e imagem legível.

Quem julga o gancho é o dono: a pergunta `p-gancho` [saiu do check de post](video/escrita.md#o-revisor). Antes de entregar, compare o gancho com os que ele aprovou.

## 5. A imagem

A referência é o Adam Holter: o dado desenhado com clareza. Vale o jeito, sem copiar o @, a fonte paga ou os textos dele. O estudo, com um exemplo por ponto, fica só na VPS: `~/video-dados/persona/posts/referencias-imagem/estilo.md`.

- **O desenho é o assunto.** Desenhe a coisa contada (cédulas, relógios, telas) antes de pensar em barra.
- **Uma cor só no que importa**, o resto em cinza, sobre fundo branco e com muito vazio. Sem emoji, ícone de enfeite ou moldura.
- **Subtítulo cinza com a medida:** o que foi contado e em que escala.
- **Rodapé cinza com fonte, data e ressalva.** A ressalva é a mais forte contra o próprio dado.
- **Todo número é conferido na fonte** antes de entrar no desenho.

O molde desenha a partir de um JSON e só grava a imagem que passa:

```bash
python scripts/crew.py pesado -- ~/video-venv/bin/python -m scripts.imagem_post DADOS.json PASTA
```

Os tipos são `barras`, `numero`, `lista` e `cedulas`; os campos de cada um estão em `scripts/imagem_post/molde.py`. O check reprova:

- tamanho diferente de 1080x1350;
- título com mais de 2 linhas, ou texto que passa da área dele;
- falta do subtítulo, ou da fonte, data ou ressalva no rodapé;
- letra menor que 28 px (26 no rodapé);
- fundo que não é branco, falta da cor de destaque ou uma segunda cor.

O check vê se o campo está preenchido. Se a medida, a fonte e a ressalva são verdadeiras, e se o desenho é o assunto, quem confere é você, olhando a imagem a 390 px.

**Em aberto, até o dono escolher a imagem do voto cego:**

- qual das 4 versões vira o exemplo;
- se o título traz a conclusão, com a segunda linha na cor (A, B e C), ou só diz o que é (D). O molde aceita os dois.

## 6. A fila pesada

Pedido e check de texto são espera de rede: rode direto, um por vez. `crew.py pesado` fica para imagem, vídeo e áudio.
