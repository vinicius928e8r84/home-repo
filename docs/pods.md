# Pods: máquinas alugadas com agentes

Um comando liga máquinas da Runpod com o crew pronto, outro apaga tudo. O código está em `scripts/pods/`.

| Comando | O que faz |
|---|---|
| `ssh -t vps .local/bin/pods entrar` | Login do Claude, feito pelo dono, uma vez por ano. Vale para todos os pods. |
| `pods plano --pods 2` | Mostra custo, hora de morrer e saldo. Não cria nada. |
| `pods ligar [tarefas.json] --pods 2 --sim-do-dono` | Cria, instala, entrega o login e abre as tarefas. |
| `pods ver` | Custo até agora, hora de morrer e agentes trabalhando. |
| `pods desligar` | Salva e puxa os commits, apaga e confere na API que sumiu. |

Para abrir um agente à mão num pod ligado: `python scripts/crew.py spawn <repo> <tarefa> --host pod-1 ...`.

## Travas de gasto

O gasto é preço por hora vezes tempo de cada pod, somado desde o primeiro uso. O saldo da Runpod não entra na conta: ele pode subir no meio.

1. `pods-da-noite.timer` (1 minuto): puxa os commits 10 minutos antes da hora, ou a US$ 8,75, e apaga.
2. `pods-morte.timer` (20 segundos): às 09:00, ou a US$ 9, apaga sem esperar ninguém, mesmo com o primeiro travado.
3. `stopAt`: a própria Runpod para o pod 10 minutos depois da hora ou do teto, mesmo com a VPS fora do ar. Um pod parado assim não foi apagado: a primeira rodada da VPS que voltar o apaga.
4. Com 40 minutos sem agente trabalhando, tudo é apagado. Antes, a VPS salva e puxa tudo. Se não conseguir, a máquina fica ligada, o chief é avisado e a rodada seguinte tenta de novo, até a hora ou o limite de gasto.

## Na dúvida

- Um agente só é fechado depois que os commits e o relatório dele chegaram à VPS. `pods desligar --sem-puxar` e a trava de 20 segundos apagam sem esperar.
- Se a rodada cair no meio de uma abertura, a próxima procura o agente e o adota. Só reabre depois de 5 minutos sem achar nenhum.
- Um envio ao GitHub que falha é tentado de novo a cada rodada. Enquanto isso, os commits ficam na VPS, em `refs/pods/`.
- Ligar de novo depois de apagar mantém as tarefas que não rodaram. As que estavam no meio aparecem como `falhou` e não reabrem sozinhas.

Sem estoque, `ligar` desce uma escada: `cpu3c`, `cpu5c`, `cpu3g` e `cpu5g` de 16 núcleos, depois pares de 8 no lugar de cada máquina de 16. Só usa máquinas Secure. Cada degrau tem o preço lido na hora e é pulado se a soma de todos os pods puder passar de US$ 10.

Os dois relógios são do systemd e voltam depois de um reinício da VPS. O total acumulado fica em `~/.local/share/pods/estado.json`, no campo `gasto_anterior`; ao chegar perto de US$ 9, `ligar` recusa até alguém decidir zerá-lo.

## Login do Claude

`claude setup-token` cria um código de 1 ano ([documentação](https://code.claude.com/docs/en/authentication#generate-a-long-lived-token)). Ele fica na VPS em `~/.config/pods/claude-token`, com permissão 600. Ao ligar, vai pela entrada do ssh para o ambiente do servidor de agentes: não passa pelo painel da Runpod, linha de comando, imagem, log ou disco do pod. O Claude Code o lê de `CLAUDE_CODE_OAUTH_TOKEN`. O bash dos agentes não o recebe, mas um agente mal-intencionado no pod conseguiria lê-lo da memória dos processos do mesmo usuário.

## GitHub

O pod não tem login do GitHub. A VPS busca os commits em `refs/pods/`, envia a branch e abre a PR em rascunho. Ela segura o envio, e avisa, se houver segredo nos commits ou mudança em `.github/`.

## Ensaio sem gastar

O código se divide em `pods.py` (comandos), `base.py` (estado e gasto), `relogio.py` (systemd), `escada.py` (criar as máquinas), `trabalho.py` (tarefas), `entrega.py` (salvar, puxar, enviar e fechar), `pedidos.py` (ler as tarefas), `retomar.py` (tarefas da última vez) e `api.py` (Runpod). `scripts/pods/ensaio.py` imita a API da Runpod com um container local e a IA com um servidor de mentira. As variáveis `PODS_*` apontam tudo para uma pasta de teste.

`python scripts/pods/prova_achados.py` roda os testes da revisão da #495 com uma Runpod e um ssh de mentira. Depois desfaz cada conserto numa cópia e confere que o teste dele falha.
