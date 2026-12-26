# Peças de um vídeo

Um vídeo longo entra. Saem de 3 a 5 cortes em pé (1080x1920, de 20 a 58 segundos), com legenda grande na imagem, e os textos de YouTube, Shorts, TikTok, Instagram, X e LinkedIn. Nada é publicado e nenhuma API paga é usada.

## Usar

Uma vez: `pip install -r scripts/video/requirements-montar.txt` (e `requirements.txt`, se o vídeo não tiver transcrição). O `ffmpeg` precisa estar na máquina.

1. Copie `exemplo/ficha.json` e troque título, resumo, autor, licença, endereço e hashtags. `link` é para onde os textos mandam; sem ele, vale o endereço. `idioma` é `en` ou `pt`.
2. Rode, na raiz do repositório:

```
python scripts/crew.py pesado -- python -m scripts.video.pecas_de_um_video VIDEO.mp4 --ficha FICHA.json --transcricao FALA.srt --saida PASTA
```

`--transcricao` aceita `.srt`, `.vtt` e `.json` com o tempo de cada palavra. O `.json` dá a legenda mais certeira: no `.srt` o tempo de cada palavra é calculado dentro do bloco. Legenda feita ao vivo costuma vir fora de sincronia: a do vídeo de exemplo está de 4 a 9 segundos adiantada. O comando avisa quando boa parte da legenda cai em silêncio, mas esse aviso não pega todo atraso: veja um corte com som antes de postar. Sem `--transcricao`, o Whisper pequeno ouve o vídeo na própria máquina (na primeira vez ele baixa o modelo).

## O que sai na pasta

| Arquivo | O que é |
|---|---|
| `cortes/corte-1.mp4`... | os vídeos em pé, com legenda e som em −14 LUFS |
| `textos/youtube.txt`... | um arquivo por rede, pronto para copiar |
| `folha.jpg` | seis quadros de cada corte, para olhar de uma vez |
| `escolha.json` | os trechos escolhidos, a nota, os motivos e as reservas |
| `conferencia.json` | tamanho, duração, som, lugar da legenda, legenda em silêncio e rosto de cada corte |

## Corrigir e rodar de novo

Abra `escolha.json`, mude e rode o mesmo comando. Ele respeita o que você escreveu.

- `inicio` e `fim`: em segundos. Para trocar um trecho, copie os de `reservas`.
- `titulo`, `resumo`, `hashtags`: vão para os textos. Na primeira vez são a fala crua, e o comando avisa. Depois de melhorar, ponha `textos_revisados: true`.
- `destaques`: palavras que ficam amarelas na legenda. Números já ficam.
- `centro`: de 0 (esquerda) a 1 (direita), para enquadrar à mão. Vazio, o comando segue o rosto.

`--so-textos` refaz só os textos, em segundos. `--escolher-de-novo` joga a escolha fora.

## Como o trecho é escolhido

As regras ficam em `regras.json`. Um trecho só passa se:

- tem de 20 a 58 segundos;
- começa e acaba em frase inteira;
- não acaba numa pergunta sem resposta;
- não abre com palavra que depende do que veio antes ("And", "It", "Mas", "Isso"...);
- não tem pausa de mais de 1,8 segundo no meio.

Entre os que passam, ganha ponto a primeira frase que faz pergunta, tem número, fala com quem vê, traz surpresa, conta história ou é curta. "Well," e "Okay," do começo são cortados. As regras não entendem o assunto: leia os trechos antes de postar. O corte à mão passa pelas mesmas travas.

## Limites conferidos

| Rede | Limite que o comando cobra | Fonte |
|---|---|---|
| YouTube e Shorts | título 100, descrição 5.000, sem `<` nem `>` | https://developers.google.com/youtube/v3/docs/videos |
| TikTok | 2.200 | https://developers.tiktok.com/doc/content-posting-api-reference-direct-post |
| Instagram | 2.200 | https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media |
| X | 280, link conta 23 | https://docs.x.com/fundamentals/counting-characters |
| LinkedIn | 3.000 | https://www.linkedin.com/help/linkedin/answer/a528176 |

O número de hashtags (até 5) e a área segura da legenda (x de 120 a 940, y de 250 a 1500) são escolhas deste comando, não regra das redes.

## Exemplo

`exemplo/` tem a ficha, a transcrição, a escolha, os textos e a folha de quadros de uma entrevista do astronauta Don Pettit na Estação Espacial.

- Autor: NASA Johnson Space Center
- Licença: domínio público
- Endereço: https://commons.wikimedia.org/wiki/File:NASA_Astronaut_Don_Pettit_Talks_with_KOIN-TV,_Portland,_Oregon_-_April_16,_2025_(iss072m261061434).webm

A transcrição cobre só quatro trechos (de 8:23 a 9:07, 11:07 a 12:05, 13:07 a 14:02 e 14:23 a 15:07). Ela foi feita pelo Whisper pequeno e limpa à mão: repetições e gaguejos saíram, e a pontuação foi acertada. Ninguém conferiu palavra por palavra ouvindo o som.

Baixe o vídeo nesse endereço e rode com estes arquivos em `--ficha`, `--transcricao` e `--escolha`. É uma demonstração: a NASA não deixa usar a imagem nem o nome de astronauta da ativa em propaganda (https://www.nasa.gov/nasa-brand-center/images-and-media/).
