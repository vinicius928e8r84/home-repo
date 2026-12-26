# O check de escrita no post

O que só vale com `--tipo post`. O resto está em [check de escrita](escrita.md); o caminho do post, em [post do X](../post-do-x.md).

## A primeira linha

`primeira-linha`, de 26/12, só em post, só avisa. Acusa a primeira linha sem "you" nem "your" e a que abre como lei geral.

| Ruim | Bom |
|---|---|
| "I redid my bakery's window" | "Your bakery's window is hiding the bread" |
| "You can tell good bread by the crust" | "How do you even know your bread is good?" |

Medida em 26/12, só na primeira parte de cada post: calou nos 5 aprovados e acusou 7 dos 12 recusados ou devolvidos. No mesmo grupo, `uma-pessoa`, `conversa` e a lista "people", "everyone", "developers" mal acusam alguma coisa, nem nos aprovados nem nos outros: não separam. A amostra é pequena e a regra nasceu dela.

## O lado que devolve o post

Até 26/12 nenhum "não" segurava um texto: o revisor avisava, o comando saía com 0 e o post chegava ao dono mesmo assim. No lado `volta`, dois "não" fazem o comando sair com 1 e escrever `VOLTA`. As perguntas são `p-agora`, `p-viveu`, `p-espanto` e `p-esconde`. A `p-so-ele`, que exige o repo dele mesmo em post aprovado, saiu do post e continua em roteiro e página.

Medida em 26/12, com duas rodadas nos mesmos 17 posts. O corte de dois "não" saiu da primeira; a decisão de manter foi escrita durante a segunda, com 6 dos 17 já vistos.

| Rodada | Aprovados que voltariam | Recusados ou devolvidos que voltariam |
|---|---|---|
| primeira | 1 de 5 | 10 de 12 |
| segunda | 2 de 5 | 10 de 12 |

Esse lado recebe só o texto, sem a persona nem as falas, como nessas rodadas. Com os dois anexos, uma terceira rodada devolveu 3 dos 5 aprovados e 9 dos 12 outros.

O primeiro teste em texto novo falhou. Em dois posts que o dono devolveu depois da medida, com duas rodadas cada, só uma das quatro rodadas escreveu `VOLTA`. Passar aqui não garante o gosto dele. Com dez posts novos julgados por ele, refaça a conta: se o lado não separar, volta a ser só aviso.

Como ele também devolve post bom, a saída existe: se o motivo do "não" for falso, leve o post com esse motivo escrito.

Resposta a alguém também roda com `--tipo post`, mas esse caso não foi medido: ali só o `p-agora` conta, e a pessoa é quem escreveu antes.

Não vale para bio, que roda com `--tipo post` mas não conta um fato: ali ignore o `VOLTA`. Roteiro e página não têm esse lado, porque não há textos inteiros aprovados e recusados em número para medir.
