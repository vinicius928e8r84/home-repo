# O dia de gravar (vídeo semanal)

A lista única. O dono faz 5 passos por bloco de 10 min (mais 5 min de pausa); o resto nós deixamos pronto antes. Os passos de gravação, um a um, estão em [`gravacao.md`](gravacao.md); as checagens, em [`travas/gravacao.md`](travas/gravacao.md).

## O dono, no dia

1. Abre o OBS (um só), o DroidCam e o link do kit no Chrome ou no Edge; clica na faixa flutuante. O Opera GX não abre a faixa.
2. Grava 10 s de teste e diz "teste". Nós rodamos `gravar checar-antes` pelo túnel e respondemos verde ou o que mexer (microfone, câmera, disco, cena).
3. Grava o bloco: uma tomada por frase, e errou, refaz só a frase. Ao fim de 10 min, para.
4. Marca no kit o esforço de 1 a 5 de cada cena e "sou eu falando?" (5 s por cena).
5. Antes de desmontar, espera a lista do `gravar checar-bloco` (1 a 3 min) e regrava só as frases dela. Aí tem 5 min de pausa e começa o bloco seguinte.

## Nós, antes (até a véspera)

- Roteiro e kit congelados desde o dia anterior: um `cena_N.json` por cena do bloco ([`prototipo_kit`](../../scripts/video/prototipo_kit/LEIA.md)).
- Os campos em [colchetes] do roteiro preenchidos com o que sai do teste de verdade (números, nomes de skill, mensagens de bloqueio): `preparar-antes-de-gravar.md` ao lado do roteiro.
- O PNG da tela de cada cena (`gravar checar-antes --guardar-tela`), para o aviso de tela errada do `checar-bloco --telas`.
- OBS conferido uma vez com o dono presente: uma instância só, o filtro de ruído sem zerar o silêncio, a captura por janela com o título certo.
- Um lugar combinado para os mp4 do bloco chegarem à VPS, e a VPS com carga baixa: `crew.py pesado -- python -m scripts.video gravar checar-bloco ARQUIVOS --roteiro R --cenas N,N --saida PASTA`.

## Depois do bloco

`checar-bloco` grava `regravar.md` e a transcrição de cada sessão em `PASTA/transcricao/`. Com `palavras_de` apontando para essa pasta, `montar preparar` copia a transcrição das gravações que a lista de cortes não usa (a regra 2 as lê) e não as transcreve de novo. Os originais que entram no corte continuam com a transcrição do `large-v3-turbo`.
