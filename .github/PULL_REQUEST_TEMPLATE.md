## Summary

## Evidence

## Merge Danger

**Door:**

**Blast Radius:**

**Atenção:**

**Categoria:**

Closes https://github.com/OWNER/REPO/issues/N

<!--
O check "Registro da PR" (.github/workflows/registro-da-pr.yml, scripts/freios/registro_da_pr.py) confere, no head exato da PR.
O que está em comentário de HTML, em bloco de código ou em citação (>) não conta.

1. Atenção: uma linha "Atenção: BAIXA", "Atenção: MÉDIA" ou "Atenção: ALTA" (o valor sozinho na linha).
   ALTA é obrigatória se a PR mexe em scripts/freios/, scripts/fabrica/, .githooks/, .github/, scripts/crew.py, .pi/, model_routing.json, repos.json,
   AGENTS.md, CLAUDE.md ou .agents/skills/ (CAMINHOS_SENSIVEIS em scripts/freios/registro_da_pr.py), e exige a seção "Prova real" (item 5).

2. Categoria: uma única linha "Categoria: <valor>", com um dos valores da lista em scripts/freios/categorias.json
   (sem diferença de caixa nem acento). Vale para as PRs abertas depois que essa lista chegou à base.

3. Issue: uma linha "Closes <URL completa da issue>" por issue (https://github.com/<dono>/<repo>/issues/<N>;
   o número solto não fecha nada), ou "Sem issue" sozinho na linha. Troque a linha Closes de cima por uma dessas.

4. Revisão independente: um comentário de revisão da PR, de quem pode escrever no repositório, com as linhas

   Veredito: CLEAN
   Head: <SHA inteiro do head, 40 caracteres: git rev-parse HEAD>
   Autor: <quem escreveu a mudança>
   Revisor: <quem revisou; não é o autor nem quem abriu a PR>
   Risco: <BAIXA, MÉDIA ou ALTA: o risco que o revisor viu>

   Vale o registro mais recente com o head exato. Um commit novo muda o head e pede registro novo, não revisão nova:
   cada PR tem uma revisão; depois do conserto o chief confere sozinho e registra o head novo. Se o revisor registrar
   Risco: ALTA, a PR conta como ALTA mesmo com o corpo dizendo BAIXA ou MÉDIA. Publicar ou editar o registro, como
   comentário ou como revisão, roda o check de novo sozinho; para publicá-lo com o head lido do GitHub:
   python -m scripts.freios.registrar_na_pr revisao --pr <número> --head <SHA> --autor <quem> --revisor <quem> --risco baixa|media|alta --publicar

5. Prova real, com atenção ALTA: a seção abaixo, com uma única linha Head: com o SHA inteiro e uma explicação de pelo menos
   40 caracteres do que foi rodado de verdade e do que apareceu. NÃO COBERTO e BLOQUEADA invalidam a seção.

   ## Prova real

   PROVADO 100% REAL
   Head: <SHA inteiro do head>

   <o que você rodou e o que apareceu>

   python -m scripts.freios.registrar_na_pr prova --pr <número> --head <SHA> --cobertura total --nota <arquivo> --publicar
   escreve a seção com o head lido no GitHub.

O check confere o artefato e o SHA, não que a revisão ou a prova aconteceram.
-->
