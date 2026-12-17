# O laço do roteiro

```
áudio ou notas dele + plano de cenas
  -> rascunho   (python -m scripts.video.rascunho)  mapa_fala.json, selo.json, rascunho.md
  -> portão     (python -m scripts.video.portao)    voz + prosódia: zero acusações, sha256 do mapa
  -> página     com o selo (data-voz-resultado)     votar --roteiro reprova sem ele
  -> rodada     (video registrar, tipo rodada)      a 3ª reprova
  -> comentários (python -m scripts.video.comentarios <sessão lavish>)  cada um vira candidata
```

O rascunho só reorganiza frases ditas por ele, cena a cena, e não escreve nenhuma. Cena sem fala dele fica vazia e aparece no relatório. A página de roteiro só vai ao dono depois de o portão dar zero acusações, e o `votar` confere o selo e o sha256 do mapa. Cada comentário dele vai para `docs/video/regras-candidatas.json` com a fonte (sessão, uid, hora) e a etapa; o chief promove a candidata a regra ou marca como decisão de conteúdo. Uma parte tem até 2 rodadas, cada uma com uma linha no registro.
