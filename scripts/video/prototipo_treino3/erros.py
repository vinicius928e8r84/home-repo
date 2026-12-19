from __future__ import annotations

from scripts.video.prototipo_kit.termos import forma, termos

SEM_LIMITE = 99


class SemDica(ValueError):
    pass


def erros_da_cena(modelo: dict, tentativas: list[dict], extras: dict, dificeis: frozenset[str]) -> list[dict]:
    achados = [t for t in termos(modelo, tentativas, extras, limite=SEM_LIMITE) if forma(t["palavra"]) in dificeis]
    sem = [t["palavra"] for t in achados if not t.get("respell")]
    if sem:
        raise SemDica(f"cena {modelo['cena']}: palavra que o dono erra sem dica de pronúncia ({', '.join(sem)}); escreva a dica em treino.json")
    return [
        {"forma": forma(t["palavra"]), "palavra": t["palavra"], "respell": t["respell"], "tip": t.get("tip") or "", "prova": t["prova"]}
        for t in achados
    ]


def onde(palavras: list[str], erros: list[dict]) -> dict[str, int]:
    formas = {e["forma"]: n for n, e in enumerate(erros)}
    return {str(i): formas[forma(p)] for i, p in enumerate(palavras) if forma(p) in formas}
