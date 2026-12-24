import datetime
import hashlib
import json
import os
import re

Fail = None
crew = None

PALAVRAS_DA_PERGUNTA = 12
PALAVRAS_DO_MOTIVO = 8
IMAGEM_MAX = 3_000_000
IMAGENS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
TIPOS = {"gasto": "gastar", "publicar": "publicar", "merge": "juntar ao código principal", "sem-volta": "algo que não volta atrás"}
SESSAO = re.compile(r"/session/([0-9a-f]{8,})")
VISUAIS = {"numeros": {"itens", "legenda"}, "placar": {"feito", "total", "precisa", "legenda"}, "imagem": {"arquivo"}}
DA_OPCAO = {"nome", "valor", "nota", "imagem", "aprova"}
TEXTOS = ("pergunta", "recomendada", "motivo", "se_errar", "saber", "prazo", "trava", "tipo", "efeito", "pagina")
CAMPOS = set(TEXTOS) | {"opcoes", "visual"}


def recusar(motivo):
    raise Fail("ask", "slide: " + motivo)


def exigir(certo, motivo):
    if not certo:
        recusar(motivo)


def texto(valor):
    return isinstance(valor, str) and bool(valor.strip())


def pasta():
    return os.path.join(crew.STATE, "_decisoes", "midia")


def guardar_imagem(caminho):
    tipo = os.path.splitext(caminho)[1].lower() if texto(caminho) else ""
    exigir(tipo in IMAGENS, "a imagem precisa ser png, jpg ou webp, e veio %r" % caminho)
    try:
        with open(caminho, "rb") as f:
            dados = f.read(IMAGEM_MAX + 1)
    except OSError as e:
        recusar("não consegui ler a imagem %s: %s" % (caminho, e.strerror))
    exigir(len(dados) <= IMAGEM_MAX, "a imagem %s passa de %d bytes" % (caminho, IMAGEM_MAX))
    nome = hashlib.sha256(dados).hexdigest()[:24] + tipo
    os.makedirs(pasta(), exist_ok=True)
    provisorio = os.path.join(pasta(), "%s.%d" % (nome, os.getpid()))
    with open(provisorio, "wb") as f:
        f.write(dados)
    os.replace(provisorio, os.path.join(pasta(), nome))
    return nome


def conferir_textos(s):
    for campo in TEXTOS:
        exigir(campo not in s or texto(s[campo]), "%s precisa ser um texto" % campo)
    exigir("pergunta" in s, "falta a pergunta")
    for campo, teto in (("pergunta", PALAVRAS_DA_PERGUNTA), ("motivo", PALAVRAS_DO_MOTIVO)):
        palavras = len(s.get(campo, "").split())
        exigir(palavras <= teto, "%s tem %d palavras e o teto é %d" % (campo, palavras, teto))


def conferir_opcoes(s):
    opcoes = s.get("opcoes")
    exigir(isinstance(opcoes, list) and len(opcoes) in (2, 3), "são 2 ou 3 opções")
    for o in opcoes:
        exigir(isinstance(o, dict) and texto(o.get("nome")) and set(o) <= DA_OPCAO, "cada opção tem nome e, se quiser, %s" % ", ".join(sorted(DA_OPCAO - {"nome"})))
        exigir(all(texto(v) for campo, v in o.items() if campo != "aprova"), "o que a opção mostra vai entre aspas, até número")
        exigir(o.get("aprova", True) is True, "aprova é true ou não aparece")
    nomes = [o["nome"] for o in opcoes]
    exigir(len(set(nomes)) == len(nomes), "há opções com o mesmo nome")
    exigir(sum("imagem" in o for o in opcoes) in (0, len(opcoes)), "ou todas as opções têm imagem, ou nenhuma")
    exigir(s.get("recomendada") in nomes and "motivo" in s, "falta a recomendada (uma das opções) com o motivo")
    exigir("se_errar" in s, "falta o se_errar: dá para voltar atrás?")


def conferir_aprovacao(s):
    aprova = any(o.get("aprova") for o in s["opcoes"])
    exigir("tipo" not in s or s["tipo"] in TIPOS, "tipo é um de %s" % ", ".join(TIPOS))
    exigir(aprova == ("tipo" in s) == ("efeito" in s), "quem gasta, publica, junta ou não volta atrás diz o tipo, o efeito e qual opção tem \"aprova\": true")


def conferir_visual(s):
    visual = s.get("visual")
    if visual is None:
        exigir("pagina" in s or "imagem" in s["opcoes"][0], "falta o que mostra a diferença: visual, ou uma imagem por opção")
        return
    exigir(isinstance(visual, dict) and visual.get("tipo") in VISUAIS and set(visual) - {"tipo"} == VISUAIS[visual["tipo"]], "visual é um de %s" % json.dumps({k: sorted(v) for k, v in VISUAIS.items()}))
    exigir(texto(visual.get("legenda", "-")), "a legenda precisa ser um texto")
    if visual["tipo"] == "numeros":
        itens = visual["itens"]
        exigir(isinstance(itens, list) and len(itens) in (1, 2) and all(isinstance(i, dict) and set(i) == {"valor", "nome"} and all(map(texto, i.values())) for i in itens), "numeros leva 1 ou 2 itens com valor e nome, entre aspas")
    if visual["tipo"] == "placar":
        numeros = [visual[k] for k in ("feito", "precisa", "total")]
        exigir(all(type(n) is int for n in numeros) and 0 <= min(numeros) and max(numeros) == visual["total"] <= 20, "placar leva números inteiros, com total até 20")


def conferir_prazo(prazo):
    try:
        return datetime.datetime.fromisoformat(prazo).astimezone().isoformat(timespec="minutes")
    except ValueError:
        return recusar("prazo precisa ser AAAA-MM-DDTHH:MM, e veio %r" % prazo)


def conferir(s):
    exigir(isinstance(s, dict) and set(s) <= CAMPOS, "os campos são %s" % ", ".join(sorted(CAMPOS)))
    conferir_textos(s)
    exigir("pagina" not in s or SESSAO.search(s["pagina"]), "pagina precisa ser o endereço de uma sessão do Lavish (.../session/<chave>)")
    if "pagina" in s and "opcoes" not in s:
        return
    conferir_opcoes(s)
    conferir_aprovacao(s)
    conferir_visual(s)


def preparar(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError) as e:
        recusar("não consegui ler %s: %s" % (caminho, e))
    conferir(s)
    if "prazo" in s:
        s["prazo"] = conferir_prazo(s["prazo"])
    for o in s.get("opcoes", []):
        if "imagem" in o:
            o["imagem"] = guardar_imagem(os.path.join(os.path.dirname(caminho), o["imagem"]))
    if s.get("visual", {}).get("tipo") == "imagem":
        s["visual"]["arquivo"] = guardar_imagem(os.path.join(os.path.dirname(caminho), s["visual"]["arquivo"]))
    s["titulo"] = s.pop("pergunta")
    return s
