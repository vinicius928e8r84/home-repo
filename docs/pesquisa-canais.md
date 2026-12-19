# Pesquisa dos canais de IA em inglês

Pedido do dono em 18/12: estudar os canais de YouTube de IA que ele mais assiste e levar o que achar ao processo de vídeo, ao canal e à marca pessoal. O comando é determinístico (zero token de IA) e roda só na VPS.

```
python -m scripts.pesquisa.canais URL [URL ...] [--saida PASTA] [--outliers N] [--medianos N] [--sem-amostras] [--com-video]
python -m scripts.pesquisa.canais --atualizar
python -m scripts.pesquisa.canais --baixados PASTA [--saida PASTA]
```

A pasta de saída padrão é `/home/factory/video-dados/canais-ia/` (fora do git). Cada canal tem a lista (`lista-DATA.json`), o `estudo.json`, as folhas de miniaturas (`folha-melhores.jpg`, `folha-piores.jpg`) e, por vídeo amostrado, `amostras/<id>/analise.json`. `canais.json` guarda os canais estudados; `--atualizar` os lê, baixa as listas de novo e escreve `semana-DATA.md` com os vídeos novos, os que mais ganharam visão, os canais bloqueados na lista e quantas legendas o YouTube bloqueou.

`--baixados PASTA` analisa vídeos que já foram baixados em outra máquina (o YouTube bloqueia a VPS), sem falar com o YouTube. A pasta tem uma subpasta por canal com `<id>.vtt` (legenda) e `<id>.mp4`; o resultado vai para `<saida>/<canal>/amostras/<id>/analise.json`. Se `<saida>/<canal>/lista-DATA.json` existir, os títulos vêm dela. Vídeo sem legenda ou sem `.mp4` fica com `erro` no campo correspondente e o comando avisa quais.

## O que mede

| Medida | Como |
|---|---|
| Visão relativa | visão do vídeo ÷ mediana dos 12 vizinhos (6 antes, 6 depois); campeão é 3x ou mais |
| Duração | faixas de 0 a 5, 5 a 10, 10 a 20, 20 a 40 e mais de 40 min, e a correlação com a visão relativa |
| Cadência | vídeos longos por mês e por semana |
| Título | efeito (média relativa com o traço ÷ sem o traço) de número, pergunta, dois-pontos, caixa alta, eu/meu, você, negativo, versus, ferramenta nomeada, parênteses, "como fazer" e até 6 palavras |
| Curtos e ao vivo | parte do canal e visão mediana contra a dos longos |
| Miniaturas | rosto, brilho, saturação e bordas dos 10 melhores contra os 10 piores; folhas de contato |
| Página do vídeo | visão, data, capítulos e descrição, lidos da página (sem yt-dlp) |
| Legenda | palavras por minuto de fala, gancho dos 30 s, chamadas ("inscreva-se", "link na descrição") e fechamento |
| Quadros | cortes por minuto, rosto, legenda provável e fundo de áudio, com o vídeo baixado |

## Limites conhecidos

- O YouTube bloqueia o IP da VPS na legenda (`RequestBlocked`) e no download de vídeo individual ("Sign in to confirm you're not a bot"). Funcionam as listas de canal, a página do vídeo e as miniaturas. Sem legenda e sem vídeo, ficam sem medida a fala em ppm, os cortes por minuto e o áudio; `--com-video` só funciona de uma máquina que o YouTube aceite, ou com cookies.
- Se o YouTube bloquear a lista de um canal (mensagem "Sign in to confirm you're not a bot"), o comando avisa (`AVISO: <url> ficou de fora`), segue com os outros canais e sai com código 1 só se nenhum deu certo. Bloqueio de legenda também é avisado, com a contagem e os ids dos vídeos.
- Dos vídeos amostrados só um teve legenda lida (Kun Chen, 158 ppm), então a faixa de 150 a 165 ppm do dono não foi comparada com os canais.
- Miniaturas e curtos vêm de amostras de 10 e de até 40 por canal; vale como pista.
- A lista do YouTube dá a visão com 2 algarismos nos vídeos antigos; os campeões são relidos na página.

## Rotina semanal

Não há agendamento deste projeto ainda. Rodar `--atualizar` uma vez por semana, à mão; o `semana-DATA.md` é o que o dono lê. Para agendar, `crontab -e` com `nice -n 19 /home/factory/video-venv/bin/python -m scripts.pesquisa.canais --atualizar` (o comando já se envolve em `systemd-run` com teto de 2 GB).

Dependências da venv: `pip install -r scripts/pesquisa/requirements.txt` (o `ffmpeg` do sistema também).

## Testes

```
/home/factory/video-venv/bin/python -m unittest discover -s scripts/pesquisa -t .
```

Cobrem a estatística, a legenda, a página, os quadros (com um vídeo gerado pelo ffmpeg; pulam sem ffmpeg), as amostras, a linha de comando, os bloqueios do YouTube (respostas gravadas, sem acesso à rede) e a pasta baixada.
