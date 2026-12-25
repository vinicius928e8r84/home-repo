import glob
import hashlib
import json
import os

Fail = None
crew = None

VOLTA_ATRAS = 8_000_000
ZERO = dict(chief_leu_at=None, andamento_at=None, feita_at=None)
PASSOS = (("chief_leu_at", "Chief leu"), ("andamento_at", "Em andamento"), ("feita_at", "Feita"))
LEITURA = dict(caminho=None, ate=0, entraram=set(), lidos={})


def codigo(*partes):
    return hashlib.sha256("|".join(map(str, partes)).encode("utf-8")).hexdigest()[:10]


def marca(cod):
    return "recibo " + cod


def passos(d, salva_em):
    return [dict(nome="Salva", quando=salva_em)] + [dict(nome=nome, quando=d[campo]) for campo, nome in PASSOS if d.get(campo)]


def conversa_do_chief():
    estado = crew.file_state(crew.module("crew_chief").arquivo("json")) or {}
    achadas = glob.glob(os.path.join(estado["agente"], "sessions", "*", "*_chief.jsonl")) if estado.get("agente") else []
    return max(achadas, key=os.path.getmtime, default=None)


def linhas_novas():
    caminho = conversa_do_chief()
    if not caminho:
        return []
    tamanho = os.path.getsize(caminho)
    if LEITURA["caminho"] != caminho or tamanho < LEITURA["ate"]:
        LEITURA.update(caminho=caminho, ate=max(0, tamanho - VOLTA_ATRAS))
    with open(caminho, "rb") as f:
        f.seek(LEITURA["ate"])
        inteiras = f.read(tamanho - LEITURA["ate"]).rpartition(b"\n")
    LEITURA["ate"] += len(inteiras[0]) + len(inteiras[1])
    return inteiras[0].split(b"\n")


def entrada_de(linha):
    try:
        lida = json.loads(linha)
    except ValueError:
        return {}
    return lida if isinstance(lida, dict) else {}


def respondeu(entrada):
    fala = entrada.get("message") or {}
    return fala.get("role") == "assistant" and fala.get("stopReason") not in ("error", "aborted")


def chegou(entrada):
    fala = entrada.get("message") or {}
    return entrada.get("content") if entrada.get("type") == "custom_message" else fala.get("content") if fala.get("role") == "user" else None


def ler(esperados):
    for linha in linhas_novas():
        entrada = entrada_de(linha)
        texto = json.dumps(chegou(entrada) or "", ensure_ascii=False)
        LEITURA["entraram"] |= {c for c in esperados if marca(c) in texto}
        if respondeu(entrada):
            LEITURA["lidos"].update({c: entrada.get("timestamp") for c in LEITURA["entraram"]})
            LEITURA["entraram"] = set()
    return {c: LEITURA["lidos"][c] for c in esperados if c in LEITURA["lidos"]}
