import os
import shutil


def pasta_anterior(P):
    de = (P.cfg.get("versao") or {}).get("de")
    return P.trab.parent / de / "clipes" if de else None


def herdar(P, arq):
    anterior = pasta_anterior(P)
    if anterior is None or not (anterior / arq.name).is_file():
        return False
    try:
        os.link(anterior / arq.name, arq)
    except OSError:
        shutil.copy2(anterior / arq.name, arq)
    return True
