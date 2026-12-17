## O que vale para todas

- **Script, sem IA.** A checagem de 30 segundos e toda trava de fala, de prosódia e de imagem rodam na máquina, sem chamar modelo: transcrição local (faster-whisper), alinhamento por palavra, e altura, energia e duração da voz (Praat, pela biblioteca parselmouth). Custam zero token e US$0 por tomada.
- **Contra o mapa congelado.** A prosódia é comparada com `roteiro/prosodia.json`, o mapa que a IA propôs uma vez e o dono aprovou. A trava não pede opinião a ninguém.
- **A mesma conta em toda etapa.** `medir` calcula as medidas do ensaio, da gravação, dos takes e do vídeo pronto. Os campos estão em [`registro.md`](../registro.md).
- **Limite é valor de partida.** O número que separa verde de vermelho sai da primeira medição e é acertado com o ouvido do dono.

## Como uma trava nasce

Todo comentário do dono que o código pode pegar vira uma linha deste arquivo, na mesma rodada em que ele comenta, e uma checagem no comando da etapa. A linha nasce com o erro que impede, a medida, o limiar de partida e o teste de mutante; enquanto a checagem não existe, a linha diz "a construir" e aponta a issue.
