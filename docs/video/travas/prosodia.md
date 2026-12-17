## A prosódia, medida por script

| O que o mapa marca | O que o script mede na fala | Campo |
|---|---|---|
| A palavra forte | O pico de altura dela contra a linha de declinação da frase (a altura cai ao longo da frase) e as vizinhas, mais um apoio: energia de pico ou duração acima das vizinhas | `enfase_pct` |
| Os blocos e as pausas | Se cada fronteira de bloco teve pausa (falta de pausa conta contra) e se não houve pausa dentro de um bloco | `pausas_no_lugar_pct` |
| A entonação do fim | Se a altura da voz subiu ou desceu no fim da frase, como marcado | `contorno_pct` |
| A voz que varia | A faixa de tom da frase, em semitons | `tom_faixa_st` |
| O ritmo | Palavras por minuto | `ppm` |

As cinco medidas dão a cor da frase: verde, amarela ou vermelha.

**A cor da prosódia é aviso, não trava, até a calibração do dono.** A frase de cima ("a trava reprova sozinha e para a etapa") não vale para ela. Enquanto os limiares são provisórios, `medir --prosodia` mostra as frases amarelas e vermelhas e a medida de cada uma, e sai com código 0 mesmo com frase vermelha. Só falha (código 1 ou 2) por causa que não é a cor: sem palavras ditas (`ppm` nulo), arquivo que não existe ou mapa mudado depois de aprovado. A cor vira trava quando o dono calibrar os limiares com tomadas reais e disser que passou.

**Os limiares são provisórios.** Todos os números da prosódia (margem da palavra forte, piso das pausas de bloco, subida e descida do fim, faixa de tom, ritmo, pontos de cada cor) ficam num arquivo só, [`scripts/video/prosodia-limiares.json`](../../../scripts/video/prosodia-limiares.json). São provisórios até a calibração do dono, com o ouvido dele sobre tomadas reais. Cada resultado do `medir` grava os limiares que usou (`limiares`), para comparar a medida de antes e a de depois de uma calibração.

A emoção marcada no mapa não tem medida própria. O script mede o que a carrega (a faixa de tom, a energia, o ritmo), e o resto fica com o ouvido do dono, nos 10 trechos de 5 s de cada parte.
