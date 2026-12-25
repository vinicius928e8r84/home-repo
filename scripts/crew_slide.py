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
VIDEO_MAX = 80_000_000
PEDACO = 1 << 20
IMAGENS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
TIPOS = {"gasto": "gastar", "publicar": "publicar", "merge": "juntar ao código principal", "sem-volta": "algo que não volta atrás"}
VIDEOS = {".mp4": "video/mp4", ".webm": "video/webm"}
MIDIAS = dict(IMAGENS, **VIDEOS)
COMPARAVEIS = ("imagem", "video", "texto")
SESSAO = re.compile(r"/session/([0-9a-f]{8,})")
VISUAIS = {"numeros": {"itens", "legenda"}, "placar": {"feito", "total", "precisa", "legenda"}, "imagem": {"arquivo"}}
DA_OPCAO = {"nome", "valor", "nota", "aprova", "nada", *COMPARAVEIS}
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


def copiar(origem, destino, teto):
    soma, total = hashlib.sha256(), 0
    with open(origem, "rb") as de, open(destino, "wb") as para:
        while pedaco := de.read(PEDACO):
            total += len(pedaco)
            if total > teto:
                return None
            soma.update(pedaco)
            para.write(pedaco)
    return soma.hexdigest()[:24]


def guardar_midia(caminho, tipos, teto):
    tipo = os.path.splitext(caminho)[1].lower()
    exigir(tipo in tipos, "o arquivo precisa ser %s, e veio %r" % (", ".join(tipos), caminho))
    os.makedirs(pasta(), exist_ok=True)
    provisorio = os.path.join(pasta(), "novo.%d" % os.getpid())
    try:
        nome = copiar(caminho, provisorio, teto)
        exigir(nome, "%s passa de %d bytes" % (caminho, teto))
        os.replace(provisorio, os.path.join(pasta(), nome + tipo))
    except OSError as e:
        recusar("não consegui ler %s: %s" % (caminho, e.strerror))
    finally:
        if os.path.exists(provisorio):
            os.remove(provisorio)
    return nome + tipo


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
        exigir(all(texto(v) for campo, v in o.items() if campo not in ("aprova", "nada")), "o que a opção mostra vai entre aspas, até número")
        exigir(o.get("aprova", True) is True and o.get("nada", True) is True, "aprova e nada são true ou não aparecem")
    nomes = [o["nome"] for o in opcoes]
    exigir(len(set(nomes)) == len(nomes), "há opções com o mesmo nome")
    tipos = [[c for c in COMPARAVEIS if c in o] for o in opcoes]
    exigir(all(t == tipos[0] for t in tipos) and len(tipos[0]) <= 1, "para comparar, todas as opções levam o mesmo tipo: imagem, video ou texto")
    exigir(s.get("recomendada") in nomes and "motivo" in s, "falta a recomendada (uma das opções) com o motivo")
    exigir("se_errar" in s, "falta o se_errar: dá para voltar atrás?")


def conferir_aprovacao(s):
    aprova = any(o.get("aprova") for o in s["opcoes"])
    marcas = [("aprova" in o) + ("nada" in o) for o in s["opcoes"]]
    exigir("tipo" not in s or s["tipo"] in TIPOS, "tipo é um de %s" % ", ".join(TIPOS))
    exigir(aprova == ("tipo" in s) == ("efeito" in s), "quem gasta, publica, junta ou não volta atrás diz o tipo, o efeito e qual opção tem \"aprova\": true")
    exigir(all(m == ("tipo" in s) for m in marcas), "com tipo, cada opção leva \"aprova\": true (faz) ou \"nada\": true (não faz nada); sem tipo, nenhuma leva")


def conferir_visual(s):
    visual = s.get("visual")
    if visual is None:
        exigir("pagina" in s or any(c in s["opcoes"][0] for c in COMPARAVEIS), "falta o que mostra a diferença: visual, ou imagem, video ou texto em cada opção")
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
    exigir(not ("pagina" in s and "tipo" in s), "página do Lavish não aprova nada; o que gasta, publica, junta ou não volta atrás é slide com opções")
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
        for campo, tipos, teto in (("imagem", IMAGENS, IMAGEM_MAX), ("video", VIDEOS, VIDEO_MAX)):
            if campo in o:
                o[campo] = guardar_midia(os.path.join(os.path.dirname(caminho), o[campo]), tipos, teto)
    if s.get("visual", {}).get("tipo") == "imagem":
        s["visual"]["arquivo"] = guardar_midia(os.path.join(os.path.dirname(caminho), s["visual"]["arquivo"]), IMAGENS, IMAGEM_MAX)
    s["titulo"] = s.pop("pergunta")
    return s
