# Página de revisão do roteiro

O dono lê o roteiro, seleciona qualquer parte (palavra, frase, várias frases ou a cena), deixa a nota ali e aprova cena a cena. **Todo roteiro vai ao dono por esta página**, gerada por comando; não se monta outra.

```
python -m scripts.video revisar-roteiro <roteiro.md> [--escolhidos <trechos.json>]
python -m scripts.video revisar-roteiro <roteiro.md> --guardar
python -m scripts.video revisar-roteiro <roteiro novo.md> --antes <roteiro anterior.md> --notas notas-<anterior>.json --feitos <respostas.json>
```

1. O primeiro comando escreve `.lavish/revisar-<nome>/` e abre a página no Lavish do chief. `--sem-abrir` só escreve; `--pasta` escolhe outra pasta.
2. Depois do envio, `--guardar` grava ao lado do roteiro `notas-<nome>.md`, para o escritor, e `notas-<nome>.json`, para a rodada seguinte. Ele junta todos os envios com o que está no guarda-notas, diz quantas notas veio de cada lado e guarda a cópia crua em `notas-<nome>-bruto.json`. Nota apagada no guarda-notas não volta; nota de envio antigo com outro texto no mesmo trecho fica de fora, e ele diz qual. Recusa envio cortado e notas de outro roteiro. O `lavish-axi poll` tira as notas do estado do Lavish: se ele já rodou, salve a saída dele num arquivo e use `--guardar-de <arquivo>`.
3. O escritor muda o roteiro **num arquivo novo** e responde a cada nota num JSON: `{"1": "o que fiz"}`.
4. O terceiro comando gera a rodada seguinte: o que mudou, com o antes; cada nota com a resposta, ou com o aviso de que ficou sem resposta ou de que o trecho continua igual; e a cena que não mudou recolhida.

`--escolhidos` marca "Você escolheu" nos trechos que o dono já votou, e reprova se algum não estiver igual no roteiro: `{"trechos": [{"nome": "...", "frases": ["..."]}]}`.

## O formato do roteiro

`## Bloco (tradução)`, `### Cena (tradução)` e, na cena, as seções `**Tela**`, `**Fala**`, `**Fazer**`, `**Pedido ao agente**` e `**Ponte**`. Na fala e na ponte, cada frase é `- English.` com `  *Português.*` embaixo. Texto entre `[colchetes]` é campo em branco. Linha que o comando não entende reprova com o número dela, para nada sumir da página. O tempo de cada cena é a fala em inglês a 157,5 palavras por minuto.

## Onde as notas ficam

O Lavish bloqueia o armazenamento do navegador dentro da página. Por isso cada nota vai para o guarda-notas, um servidor pequeno na porta 4389 (só na máquina e no Tailscale), que grava em `/home/factory/video-dados/revisao-de-roteiro/`. Na VPS ele é o serviço de usuário `guarda-notas-do-roteiro`, que roda de uma cópia de `scripts/video/revisar_roteiro/guarda.py` em `~/.local/share/guarda-notas-do-roteiro/`: mudou o arquivo, copie de novo e rode `systemctl --user restart guarda-notas-do-roteiro`.

Sem o guarda-notas, a página continua funcionando, as notas sobrevivem a recarregar e o topo avisa "Envie antes de fechar esta aba". Se ele estiver fora do ar na abertura, o topo diz que as notas salvas não abriram e a página tenta de novo.

O que está sendo escrito já é nota, guardada a cada letra. Antes de enviar, a página junta as notas dos outros aparelhos; só diz "Enviado" depois que o Lavish confirma, e sem confirmação mostra o texto para copiar.

A nota guarda a frase inteira. Se o roteiro muda no mesmo arquivo e a frase já não é a mesma, a página diz "A frase mudou" e a nota vai no envio com `trecho_mudou` e a frase original, sem passar para outra; a cena aprovada que mudou perde a aprovação e diz isso.
