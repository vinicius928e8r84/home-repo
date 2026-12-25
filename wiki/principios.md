# Princípios do home-repo

Do dono, 2026-12-24. Valem para tudo o que entra aqui.

1. O recurso mais escasso é a atenção do dono; depois o tempo; depois os tokens. Toda mudança diz quanto poupa da atenção dele.
2. Código determinístico sempre que der; modelo só onde há julgamento: o código junta, mede e confere, o modelo escolhe e escreve.
3. Leve e limpo (Bitter Lesson): não ensine ao modelo o que ele já faz bem nem prenda o passo a passo. Fica o objetivo, o contexto que só o dono tem, as ferramentas e os checks que provam o resultado. Regra velha, repetida ou sem uso sai.
4. A janela de contexto do chief e dos workers é protegida: todos na smart zone, compactando perto de 150 mil tokens.
5. Cada vez mais personalizado: o que o dono já decidiu não se pergunta de novo.
6. O repositório é público e só tem o core. O pessoal mora num repositório privado à parte (`scripts/pessoal.py`). No `config.json` dele: `nome` (como o dono assina recados) e `host` (endereço desta máquina na rede privada).
