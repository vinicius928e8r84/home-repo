## 5 Takes: `checar`

- As 3 regras do dono: a tela só troca quando o roteiro pede; toda frase gravada está no corte; 0,10 s de folga antes da primeira palavra e 0,15 s depois da última, medidos no som.
- Toda fala de `soltas`, em `roteiro/aprovado.json`, tem escolha, como as frases do roteiro (`nada-some`, no `conferir --aprovado`).
- O som logo depois do fim de cada trecho não traz a cauda da frase (`ultima-palavra`, no `conferir`).
- Toda frase tem escolha, e nenhum trecho cai sobre outro.
- A duração do trecho combina com o número de palavras.
- Desempate por prosódia: entre tentativas completas, a escolhida é a de melhor prosódia, ou o motivo diz por que não.
- A frase difícil foi pedida duas vezes, e as duas respostas batem. Frase acusada volta ao Neon com o motivo; reprovada de novo, vai ao dono ou para `regravar.md`.
- Emenda: cada trecho termina com a palavra inteira, a junção cai numa pausa, e os dois trechos mostram a mesma tela.
- Auditoria: letra que existe, trecho dentro da tentativa, pedido respondido, número com origem no registro.
