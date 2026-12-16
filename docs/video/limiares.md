# Os limiares do dono

Os números que o dono confirmou em 16/12 para as travas de [`travas-retro.md`](travas-retro.md). Deixam de ser valores de partida. **Este é o único lugar onde eles estão escritos.** [`estilo.md`](estilo.md), [`travas.md`](travas.md), [`travas-retro.md`](travas-retro.md), [`aprovado.md`](aprovado.md), [`regras.json`](regras.json) e as issues citam o limiar pelo nome. Quem muda um número é o dono, e muda aqui. `scripts/video/test_limiares.py` lê este arquivo e reprova se um desses números aparecer escrito em outro lugar.

| Limiar | Valor | Trava |
|---|---|---|
| Tela sem mudança de imagem, fora da faixa da legenda | 6 s | `tela-parada` |
| Mapa sem peça nova | 12 s | `tela-parada` |
| Última peça de uma animação na tela antes de sair | 1,5 s ou mais | `animacao-aprovada` |
| Motion em tela cheia | até 40% da cena | `mapa-e-motion` |

Uma regra e um número por medida: a medida de quadro inteiro, em que a troca da legenda conta como mudança, não vale como tela parada; a `tela-parada` a substitui, e o `conferir` não fica com dois limites para a mesma coisa.
