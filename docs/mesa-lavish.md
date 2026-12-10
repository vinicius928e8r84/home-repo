# O vigia e o lavish-axi da Mesa

O vigia de cada máquina chama o `lavish-axi` para ouvir a Mesa. Sem o programa instalado, cada chamada cai no `npx -y lavish-axi@0.1.99`, que gasta de 2 a 3 segundos de processador só para resolver o pacote. Com o programa instalado, a chamada custa de 0,2 a 0,8 segundo.

## Instalar (uma vez por máquina)

- **VPS:** o `scripts/vps-setup.sh` instala em `~/.local/bin` e pode ser rodado de novo sem efeito colateral.
- **PC:** `npm install -g lavish-axi@0.1.99`. O programa vai para `%APPDATA%\npm`, que já está no PATH.
- **Outra máquina:** o mesmo comando do PC, com o npm dela.

A versão tem de ser a de `VERSAO_DO_LAVISH` em `scripts/time_mesa.py`. O vigia usa o programa que achar no PATH e só cai no `npx` se ele faltar.

## Quando o vigia chama o lavish-axi

O vigia lê o `state.json` da própria Mesa (`state/crew/_mesa/lavish/`) a cada volta e só faz o `poll` quando:

- a sessão da Mesa não existe, ou não está aberta (precisa abrir ou reabrir);
- a sessão tem resposta do dono esperando (`pending_prompts` maior que zero);
- passaram 15 voltas sem poll (`RODADAS_ENTRE_POLLS`), como rede de segurança caso o `state.json` fique velho.
