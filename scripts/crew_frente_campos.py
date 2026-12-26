import datetime
import re
import unicodedata

Fail = None
crew = None

CAMPOS = (("passo", "próximo passo"), ("responsavel", "responsável"), ("hora", "hora"), ("pronto", "condição de pronto"))
ROTULOS = {"proximo passo": "passo", "responsavel": "responsavel", "hora": "hora", "pronto quando": "pronto"}
LINHA = re.compile(r"^\s*(?:[-*]\s+)?\**([^:*]{4,20}?)\**\s*:\s*\**\s*(.*?)\s*$")


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.strip().casefold()) if not unicodedata.combining(c))


def ler(*corpos):
    campos = {}
    for linha in "\n".join(corpo or "" for corpo in corpos).splitlines():
        achado = LINHA.match(linha)
        chave = ROTULOS.get(sem_acento(achado.group(1))) if achado else None
        if chave:
            campos[chave] = achado.group(2)
    return campos


def instante(hora):
    try:
        return datetime.datetime.fromisoformat(hora).astimezone()
    except ValueError:
        return None


def em_lista(nomes):
    return " e ".join(filter(None, [", ".join(nomes[:-1]), nomes[-1]]))


def faltas(campos):
    return [nome for chave, nome in CAMPOS if not campos.get(chave)]


def problemas(frente):
    campos = frente.get("campos")
    if not campos or not (frente["aberta"] or frente.get("continuacoes")):
        return []
    achados = [("falta " + nome, "falta " + nome) for nome in faltas(campos)]
    hora = campos.get("hora")
    if hora and not instante(hora):
        achados.append(("hora ilegível " + hora, "não entendi a hora «%s»: escreva AAAA-MM-DD HH:MM" % hora))
    elif hora and instante(hora) <= datetime.datetime.now().astimezone():
        achados.append(("hora vencida " + hora, "a hora venceu %s (%s)" % (crew.ago(instante(hora).isoformat()), hora)))
    return achados


def avisos(frente):
    return [texto for _, texto in problemas(frente)]


def linhas(v):
    campos = v["campos"]
    if campos is None:
        return []
    if not campos:
        return ["ficha antiga: sem %s" % em_lista(faltas(campos))]
    rotulos = (("responsável", "responsavel"), ("hora", "hora"), ("pronto quando", "pronto"))
    ditos = " · ".join("%s: %s" % (rotulo, campos[chave]) for rotulo, chave in rotulos if campos.get(chave))
    return ([ditos] if ditos else []) + ["aviso: %s" % texto for texto in v["avisos"]]


def itens():
    return {"frente %s#%d %s" % (f["repo"], f["numero"], chave): "Frente «%s» (%s#%d): %s. Corrija no texto da issue%s" % (
        f["titulo"], f["repo"], f["numero"], texto, " " + f["url"] if f.get("url") else "")
        for f in crew.module("crew_frentes").todas() for chave, texto in problemas(f)}
