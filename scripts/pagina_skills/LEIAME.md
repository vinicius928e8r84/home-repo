# Página das skills

Página que entrega as skills de um vídeo em troca do email, e o código que põe o email na lista.

```
python -m scripts.pagina_skills.servidor --porta 4517 --dados ~/pagina-skills-dados --foto <arquivo.jpg> --lista-falsa
```

Abra `/skills`. Tudo da página fica embaixo desse caminho, para ela caber num site que já existe. A pasta de dados fica fora de qualquer repo, e o servidor recusa uma pasta dentro de um.

A foto fica fora do repo, que é público: `--foto` diz onde ela está, e o servidor não abre sem ela.

## Antes de publicar

- As skills `module-boundaries` e `mutation-testing` precisam estar na `main`. Sem isso, o comando, os links e a frase "Both skills are in my public repo" são falsos.
- Teste uma inscrição com a conta de verdade do Kit: o Kit falso só imita a documentação.
- O `noindex` só vai na lista falsa. A página pública pode aparecer na busca.
- Veja se a resposta aos emails chega numa caixa do Vinicius. A página promete apagar o email de quem pedir: pare o servidor, apague no Kit e no `kit.db`, e só então ligue de novo.
- No formulário do Kit, "Send confirmation email" fica desligado e "Auto-confirm new subscribers" ligado.

## Como um email anda

1. A página manda o email, o nome da página e a origem (`?from=youtube`).
2. `recepcao.py` confere a armadilha, o email e o limite por visitante (10 envios por hora).
3. `guarda.py` grava no disco antes de falar com a lista. Se não gravar, a pessoa vê o erro e tenta de novo.
4. A pessoa recebe as skills na hora, sem esperar a lista.
5. O servidor põe o email na lista logo depois, por `lista.py`. Se o serviço falhar, o email fica na espera e ele tenta de novo a cada minuto.

Quem já está na lista recebe a mesma resposta de quem é novo. Assim ninguém descobre pela página se o email de outra pessoa está lá.

## Ligar e desligar

Um comando faz tudo. Ele guarda o endereço uma vez, em `ajustes.json`, na pasta de dados:

```
python -m scripts.pagina_skills.publicar preparar --dados <pasta> --foto <arquivo.jpg> --endereco https://site.com
```

| Ação | O que faz |
| --- | --- |
| `preparar` | sobe o servidor e o vigia só em 127.0.0.1 |
| `ligar` | põe `/skills` no ar pelo nginx; se faltar algo, diz o quê e não liga |
| `desligar` | tira do ar; o servidor segue mandando ao Kit o que falta |
| `parar` | para o servidor e o vigia, com a página fora do ar |
| `estado` | diz se está no ar, quantos emails esperam e o que falta |

Se o domínio já tem um site neste nginx, `ligar` só acrescenta uma linha `include` nele. Se não tem, cria o site e pede o certificado. Se o nginx recusar, os arquivos voltam ao que eram. O domínio precisa apontar para o servidor pela Cloudflare: é dela que vem o IP do visitante para o limite.

Rode sempre do clone principal, onde o chief trabalha. O comando recusa um worktree, que some na limpeza, e outro clone, de onde o vigia não acha o chief.

Aponte o DNS para o servidor só na hora de `ligar`, e tire o registro depois de `desligar`: sem a página, o nginx responde por esse domínio com o primeiro site dele. O `www` não é atendido; se criar, redirecione na Cloudflare.

A cada 5 minutos, `vigia.py` avisa o chief se um email espera há mais de 15 minutos, se entraram mais de 300 emails em uma hora ou se a página não responde, no servidor ou no endereço público. O aviso não traz email nenhum.

## Uma confirmação só

Quem manda o email já está inscrito: recebe as skills na própria página e não precisa clicar em nada no email. O Kit não manda email de confirmação.

`/skills/confirmed` ficou sem uso, porque só um email de confirmação levava até lá. A rota continua no ar com as skills.

Sem a confirmação, qualquer pessoa pode inscrever o email de outra, ou um email digitado errado. O link de sair de cada email e o limite por visitante são o que sobra contra isso.

## Ligar o Kit

A chave da API v4 entra pela página de `chave.py`, só na tailnet. Ela confere a chave no Kit e a guarda em `ajustes.json`, que só o dono do servidor lê. A chave precisa de duas permissões: "Add and update subscribers" e "View forms".

O formulário do Kit se chama `skills`; o servidor acha o número dele pelo nome. A API não cria formulário nem muda o email de confirmação: isso é feito no site do Kit.

Sem a chave, a página funciona igual e os emails esperam no `kit.db`. Quando a chave chega, eles vão sozinhos.

São duas chamadas por email: criar a pessoa, que entra como `active` (o padrão do Kit), e pôr no formulário. A origem vai no `referrer`, como `utm_source`. Pela documentação, a API não muda o estado de quem já existe: quem estava `inactive` continua assim. Não provamos o que o Kit faz com quem saiu da lista e se inscreve de novo.

Email que o Kit diz ser inválido sai da espera. Qualquer outra falha deixa o email na espera. O envio leva até 50 por vez, em ordem sorteada para um email travado não segurar os outros. Ele espera 1,1 segundo entre um email e outro, porque o Kit aceita 120 chamadas por minuto. Se o Kit pedir para esperar (429) ou não responder, o servidor para e volta no minuto seguinte.

`kit_falso.py` imita as duas chamadas para os testes. `KIT_API_URL` aponta o servidor para ele.

Para outro serviço, escreva uma classe com `adicionar(inscricao)` e `ritmo_s` (a pausa entre dois emails) e troque em `ligacao.py`. Repetir a mesma pessoa não duplica. As falhas são as de `lista.py`: `EmailRecusadoError` tira o email da espera, `ListaForaError` deixa na espera e `ListaParadaError` também para o lote. O servidor registra só o tipo da exceção, porque o texto dela pode trazer o email.

## A lista falsa

Os emails do Kit ficam em `kit.db`. A lista falsa tem o seu próprio banco, `falsa.db`, para os emails de teste não chegarem ao Kit. Ela grava em `lista-falsa.json` e não manda email. Para simular o serviço fora, crie o arquivo `servico-fora` na pasta de dados; apague-o para o serviço voltar.

## Outra página, outro vídeo

- Outro vídeo ou post com as mesmas skills: mude só o fim do link, `?from=<nome>` (letras minúsculas, números e hífen).
- Outras skills: uma entrada nova em `catalogo.json`. O texto de `web/pagina.html` fala destas duas skills e precisa de uma versão para as novas.
