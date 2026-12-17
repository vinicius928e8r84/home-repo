import json
import os

from scripts.video.test_voz_mutantes import LIMPA, PERGUNTA, entrada, ponto

HORA = "2026-12-10T19:10:10+01:00"
SESSAO = f"""{HORA} rc=0
[lavish-axi] Long-polling for user feedback on /home/factory/home-repo/.lavish/roteiro-teste.html.
session:
  file: /home/factory/home-repo/.lavish/roteiro-teste.html
  status: feedback
prompts[3]:
  - uid: "1"
    prompt: "Não entendi a ponte da cena 2.\\n\\nContext data:\\n{{\\n  \\"question\\": \\"x\\"\\n}}"
    selector: "main > section > p"
    tag: p
    text: "Bridge: Let me show you that folder."
    target:
      type: text-range
      text: ignorado
  - uid: "3"
    prompt: Troque 'words' por 'language'.
    selector: "main > ul > li"
    tag: li
    text: Language, not words.
  - uid: ""
    prompt: novos
    selector: ""
    tag: message
    text: Freeform message
next_step: "Apply the requested changes"
"""
SESSAO_EM_TABELA = f"""{HORA} rc=0
session:
  file: /home/factory/home-repo/.lavish/roteiro-teste.html
prompts[2]{{uid,prompt,selector,tag,text}}:
  "1","Aqui eu mostro um exemplo, certo?","main > li",li,"It comes back, scattered."
  "3","ok; vou gravar assim\\n\\nContext data:\\n{{}}","main > form",choice,"ROTEIRO: ok"
next_step: fim
"""


def mapa_limpo():
    return [{"cena": 1, "titulo": "Hook", "tela": "Mapa, quadro 1", "pontos": [ponto(PERGUNTA), ponto(LIMPA)]}]


def prosodia_limpa():
    return [entrada(PERGUNTA), entrada(LIMPA)]


def gravar_json(pasta, nome, dados):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False)
    return caminho


def gravar_texto(pasta, nome, texto):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    return caminho


def mapa_com_prosodia(pasta, mapa=None, prosodia=None):
    caminho = gravar_json(pasta, "mapa_fala.json", mapa or mapa_limpo())
    gravar_json(pasta, "prosodia.json", prosodia or prosodia_limpa())
    return caminho
