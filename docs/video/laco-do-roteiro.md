# O laço do roteiro

```
áudio ou notas dele + plano de cenas
  -> rascunho   (python -m scripts.video.rascunho)  mapa_fala.json, selo.json, rascunho.md
  -> unslop     (.agents/skills/unslop/SKILL.md)  tabela antes | depois | regra, só das frases que violam
  -> portão     (python -m scripts.video.portao)    voz + prosódia: zero acusações, sha256 do mapa
  -> página     com o selo (data-voz-resultado)     votar --mapa roda o voz no mapa; sem --mapa reprova
  -> rodada     (video registrar, tipo rodada)      a 3ª reprova
  -> comentários (python -m scripts.video.comentarios <sessão lavish>)  cada um vira candidata
```

O rascunho só reorganiza frases ditas por ele, cena a cena, e não escreve nenhuma. Cena sem fala dele fica vazia e aparece no relatório. A página de roteiro só vai ao dono depois de o portão dar zero acusações, e o `votar --mapa` roda o `voz` de novo no mapa e confere o selo e o sha256, então selo copiado não passa. Cada comentário dele vai para `videos/comentarios/` da pasta pessoal (`scripts/pessoal.py`) (um arquivo por sessão e por 8 comentários, para nenhum passar de 20 KB) com a fonte (sessão, uid, hora) e a etapa; o chief promove a candidata a regra ou marca como decisão de conteúdo. Depois de rodar `comentarios`, mande o que ele gravou com `python scripts/pessoal.py sincronizar`. Uma parte tem até 2 rodadas, cada uma com uma linha no registro.

Texto escrito por IA passa pelo `unslop` antes do portão. O Neon escreve (`gemini-4-neon-medium`, escolhido pelo dono em teste cego de 24/12), e o pedido da passada dá o caminho `.agents/skills/unslop/SKILL.md` e diz que o texto é fala de vídeo, para o modelo ler também os limites de `roteiro-falado.md`. O modelo recebe um bloco do roteiro por vez. A passada nunca reescreve a cena: troca só a frase que viola uma regra, com o número da regra ao lado. O que o dono escolheu ou aprovou não muda. Um diff confirma, e o portão roda depois das trocas.

Quem leva o rascunho de N acusações a 0 é o redator de IA: ele reescreve só com as palavras do dono e roda o `portao` de novo, até o `voz` dar 0, antes de o dono ver a página. O áudio é transcrito pelo Whisper sob `systemd-run --user --scope -p MemoryMax=4G nice -n 19`, com até 2 threads (o `large-v3-turbo` em `float32` ocupa 3,3 GB: com 2 GB o sistema o mata).

**O escritor oficial é o Neon** (decisão do dono em 24/12). Na final às cegas, o Neon levou 2 votos, o Fable 1, e o Opus e o Helium nenhum. No primeiro teste, sem o Neon, o Fable levou 3 de 3.

O dono revisa o roteiro escrito na página [`revisar-roteiro`](revisar-roteiro.md): anota o trecho, aprova a cena, e as notas voltam ao escritor num arquivo.

Quem escreve lê antes os [`padrões de copy`](padroes-de-copy.md). Quem revisa é o Neon em sessão nova, com `escrita --spec`, o mesmo comando dos checks; ele não vê a conversa de quem escreveu.
