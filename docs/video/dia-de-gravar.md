# O dia de gravar (vídeo semanal)

A lista única: o dono faz 5 passos por bloco de 10 min (5 min de pausa entre blocos); o resto nós deixamos pronto antes. Detalhes em [`gravacao.md`](gravacao.md) e [`travas/gravacao.md`](travas/gravacao.md).

## O dono, no dia

1. Abre o OBS (um só), o DroidCam e o link do kit no Chrome ou no Edge; clica na faixa flutuante (o Opera GX não abre a faixa).
2. Grava 10 s de teste e diz "teste". Nós rodamos `gravar checar-antes` na VPS: ele manda o OBS do PC gravar os 10 s (`--gravar-teste`, pelo obs-websocket); nós puxamos o arquivo do PC para a VPS (`--teste`) e respondemos verde ou o que mexer.
3. Grava o bloco: uma tomada por frase; errou, refaz só a frase. Ao fim de 10 min, para.
4. Marca no kit o esforço de 1 a 5 de cada cena e "sou eu falando?".
5. Antes de desmontar, espera a lista do `gravar checar-bloco` (1 a 3 min, estimativa: ainda não medi num bloco de 10 min) e regrava só as frases dela.

## Nós, antes (até a véspera)

- Roteiro e kit congelados: um `cena_N.json` por cena ([`prototipo_kit`](../../scripts/video/prototipo_kit/LEIA.md)); campos em [colchetes] preenchidos com o que sai do teste de verdade.
- PNG da tela de cada cena com `gravar checar-antes --guardar-tela` (já está na main), para o aviso de tela errada do `checar-bloco --telas`. Os PNG ficam fora do git; confira que não aparece dado pessoal na tela.
- OBS conferido uma vez com o dono: uma instância, ruído sem zerar o silêncio, captura por janela com o título certo.
- Os mp4 do bloco chegam em `~/video-dados/gravacoes-semana/AAAA-MM-DD/` (uma pasta por semana). A conferência de que chegaram inteiros ainda é manual (`ffprobe` abre e a duração bate com a do OBS).
- VPS com carga baixa: `crew.py pesado -- python -m scripts.video gravar checar-bloco ARQUIVOS --roteiro R --cenas N,N --saida PASTA --telas telas.json`.

## Depois do bloco

`checar-bloco` grava `regravar.md` e a transcrição de cada sessão em `PASTA/transcricao/`. `montar preparar` transcreve com `large-v3-turbo`; a transcrição leve do `checar-bloco` só serve para a lista de regravar.
