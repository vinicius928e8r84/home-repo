---
disable-model-invocation: true
name: video
description: Trabalhar numa etapa de um vídeo do dono (roteiro, ensaio, gravação, takes, edição, revisão, publicação, retro) seguindo o processo único.
---

# Vídeo

Você recebeu uma **etapa** de um vídeo do dono. O processo é um só e está em `docs/video/processo.md` do home-repo. Você faz a sua etapa, do arquivo de entrada ao arquivo de saída, e fecha: uma sessão, uma etapa.

## Passos

1. **Ache a sua etapa.** O brief diz a série, a parte e a etapa. Leia a linha dela na tabela "As nove etapas" de `docs/video/processo.md` e a seção da etapa. Pronto quando você sabe dizer o arquivo de entrada, o de saída e o critério de pronto, e os três existem ou têm caminho.

2. **Rode o comando da etapa.** A seção "Os comandos" de `docs/video/processo.md` diz onde a ferramenta mora e o que cada comando faz. O comando faz o trabalho repetível: inventário, candidatas, medidas, folhas, montagem, conferência. Medir fala, prosódia e imagem é trabalho do comando, por script: não gaste modelo com isso. Se o comando ainda não existe, faça a etapa à mão, com a mesma entrada, a mesma saída e o mesmo critério de pronto de `docs/video/processo.md`, e diga isso no relatório: comando novo só nasce por ticket, não no meio de uma etapa. Se o comando existe e falha, conserte dentro da ferramenta, com teste, e commite. Pronto quando a saída da etapa está na pasta da parte.

3. **Julgue, e só julgue.** O seu trabalho é o que o comando deixa em aberto:
   - **Roteiro:** escreva as três âncoras de cada cena com as palavras do áudio do dono, em tom de conversa, e proponha o mapa de prosódia de cada frase escrita, como descrito em `docs/video/fala.md`: palavra forte, blocos, entonação, emoção, ligações e termos difíceis. Depois que o dono aprova, o mapa não muda.
   - **Takes:** quem escolhe é o Gemini, por `assistir`. Você não escolhe. Enquanto `assistir` não existir, chame o Gemini à mão, pela assinatura do dono, como diz a seção "5 Takes" de `docs/video/processo.md`. Nunca por API paga, nem pelo script do teste de 15/12, que usa a API. Sem caminho pela assinatura, pare a etapa e leve a decisão ao chief: escolher você mesmo não é saída. Para cada frase que `checar` acusar, devolva a frase ao Gemini com o motivo do `checar`. Se a resposta nova também reprovar, mande a frase ao dono, com as tentativas lado a lado, ou para `regravar.md`. A folha é apoio e auditoria: não tem som, e por isso não decide escolha.
   - **Edição:** antes de montar, leia `roteiro/aprovado.json` (formato em `docs/video/aprovado.md`): toda fala, animação e visual que está nele entra na edição. Depois escreva a lista de revelação (que peça do mapa entra em que palavra), seguindo `docs/video/estilo.md`. Se a edição nova fica sem algo que a anterior tinha, ou falta um arquivo de que ela precisa, pare e pergunte ao dono antes de entregar: uma nota no relatório não basta.
   - **Revisão por IA** (só quando o brief disser quem é o revisor): leia o que o revisor devolveu e fique com os comentários que valem contra o roteiro, `docs/video/estilo.md` e os comentários do dono nas partes anteriores, que estão no registro. Cada um com a minutagem.
   - **Retro:** cada comentário do dono vira uma regra em `docs/video/regras/`, como diz `docs/video/retro.md`, na mesma rodada e antes de aplicá-lo no vídeo. O destino a buscar é a trava por código, com teste de mutante, na tabela do grupo dela em `docs/video/travas/` (o índice é `docs/video/travas.md`); só fica sem trava o que não dá para medir, com o motivo escrito. Depois escreva a retro curta e proponha uma mudança só, com a medida que vai julgá-la.

   Pronto quando cada item da etapa tem uma decisão e um motivo, seu ou do Gemini.

4. **Registre.** Cada decisão é uma linha do registro, no formato de `docs/video/registro.md`, gravada pelo comando `registrar`, ou à mão, no mesmo formato, enquanto ele não existir. Todo número que você citar vem do registro ou da saída de um comando. Pronto quando o registro tem uma linha por decisão.

5. **Cheque.** Rode `voz` (roteiro), `checar` (takes) ou `conferir` (edição). Enquanto o comando não existir, confira à mão as travas da etapa em `docs/video/travas/` (o índice `docs/video/travas.md` diz o arquivo de cada etapa) e diga no relatório quais você conferiu e como. Trava de medida (prosódia, som, folgas, compressão) só vale conferida por código, e um comando de ffmpeg ou ffprobe serve. Sem código, ela fica "não conferida" no relatório: nunca peça a um modelo que meça ou confira no lugar do script. Vermelho volta ao passo 3. O vídeo só segue para o dono com tudo verde; se sobrou trava não conferida, a lista vai no alto do relatório e o chief decide se segue. Pronto quando o comando termina em verde, ou cada trava da etapa está conferida ou listada como não conferida, e o resultado está no relatório.

6. **Mostre ao dono só pela página `revisar`.** Toda versão nova de vídeo vai ao dono apenas pela página de `docs/video/revisar.md`, com a anterior (`--antes`) e as notas dele sobre ela (`--notas`): o `montar` imprime o comando exato ao fim. Não construa outro player nem mande o mp4 solto. Depois que ele enviar, `revisar <mp4> --guardar` grava as notas em `video-dados/retro-respostas/`, e antes de avisar o chief `python -m scripts.video entregar <mp4>` tem de passar. Pronto quando `entregar` sai com 0.

7. **Relate.** Diga o que o dono tem agora, o comando que provou e o que você deixou de verificar. Escreva por onde você trabalhou (quadros, transcrição, medidas ou o vídeo com som) e aponte os trechos que pedem o ouvido dele.

## Onde está o material

- Os originais ficam no PC do dono, só para leitura. Trabalhe pela cópia leve; a montagem final roda no PC.
- Os dados da parte ficam em `video-dados/<serie>/parte-<n>/`. Arquivo de trabalho também vai para lá, em `trabalho/`. O git desse repositório guarda só texto: áudio, vídeo e imagem ficam na pasta, fora do git, e nunca vão ao GitHub.
- O perfil de voz (`python scripts/pessoal.py voz/perfil.md` dá o caminho) é local e fica fora de commit, PR e página.
