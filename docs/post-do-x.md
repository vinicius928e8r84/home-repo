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

Modelo completo, só na VPS: `~/video-dados/persona/posts/tres-2512/neon/t3.pedido.txt`.

## 3. Ele escolhe o gancho

O post chega com 2 ou 3 ganchos de ideias diferentes em "Trocar texto", o melhor já na frente. Mesma ideia com outras palavras conta como um. Todos passam pelos mesmos checks, porque ele pode escolher qualquer um.

## 4. Os checks

- `texto.problemas()` de `scripts/posts_x/texto.py` volta vazio (o arquivo chega à `main` com a [PR 547](https://github.com/vinicius928e8r84/home-repo/pull/547)).
- O [check de escrita](video/escrita.md) roda com `--tipo post`, em cada parte e em cada gancho. Ele tem três partes (`spec`, `copy`, `funcao`): espere o comando terminar e relate as três.
- Uma foto a 390 px mostra no máximo 2 linhas por bloco e imagem legível.

O "sim" ou "não" do Neon na pergunta do gancho (`p-gancho`) não prova nada: em 25/12 ele aceitou 3 ganchos que o dono devolveu e reclamou de um que ele elogiou. Compare com os ganchos que ele aprovou.

## 5. A fila pesada

Pedido e check de texto são espera de rede: rode direto, um por vez. `crew.py pesado` fica para imagem, vídeo e áudio.
