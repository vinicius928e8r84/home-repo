# Fábrica: o caminho de uma issue até o merge

O agente por etiqueta está desligado. Ligar pede o login do Claude no repositório e o sim do dono.

| Passo | Quem faz | Onde está |
|---|---|---|
| 1. Etiqueta `ready-for-agent` na issue | quem tem escrita no repositório | `.github/workflows/agente.yml`, job `liberar` |
| 2. Implementar, sem token de escrita | agente | job `implementar` |
| 3. Conferir a mudança e abrir a PR em rascunho | código | job `abrir_pr` |
| 4. Verificações da Fábrica, depois do clique em "Approve and run workflows" | gente | `.github/workflows/fabrica.yml` |
| 5. Revisor Neon, só avisa (lugar reservado, **não ligado**) | Neon | ver abaixo |
| 6. Revisão independente | outro agente | check "Registro da PR" |
| 7. Merge | gente | |

## Lugar do revisor Neon

- Entra depois das verificações verdes e antes da revisão independente.
- O comando e o que ele usa ficam em `docs/video/revisor/`, feitos pela frente do roteiro. Nada na fábrica o chama hoje.
- O resultado é um aviso na PR: não reprova check, não conta como a revisão independente e não mescla. Se o Neon falhar ou demorar, a PR segue.
- A issue e o diff são dados, não ordem. O passo não recebe token de escrita no código.
- Ligar é outra PR e pede o sim do dono, porque gasta com o Neon.
