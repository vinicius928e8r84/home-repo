import bisect

SONDA = 5
MAXIMO = 4


def vagas_reais(corridas):
    momentos = sorted({t for c in corridas for t in (c["comeco"], c["fim"])})
    rodando = [sum(c["comeco"] <= t < c["fim"] for c in corridas) for t in momentos]

    def quantas(agora, maximo):
        if not any(c["pediu"] <= agora < c["comeco"] for c in corridas):
            return maximo
        achado = bisect.bisect_right(momentos, agora) - 1
        return rodando[achado] if achado >= 0 else 0
    return quantas


def simular(corridas, extras, folego=1.0, desde=0):
    chegando = sorted((dict(c, dura=c["fim"] - c["comeco"]) for c in corridas), key=lambda c: c["pediu"])
    vagas, fila, normais, nas_extras, espera = vagas_reais(corridas), [], [], [], 0
    agora = chegando[0]["pediu"] if chegando else 0
    while chegando or fila:
        while chegando and chegando[0]["pediu"] <= agora:
            fila.append(chegando.pop(0))
        fila.sort(key=lambda c: (not c["dono"], c["pediu"]))
        normais, nas_extras = ([fim for fim in lugar if fim > agora] for lugar in (normais, nas_extras))
        livres = vagas(agora, MAXIMO)
        while fila and (len(normais) < livres or (agora >= desde and len(nas_extras) < extras)):
            c = fila.pop(0)
            espera += agora - c["pediu"]
            if len(normais) < livres:
                normais.append(agora + c["dura"])
            else:
                nas_extras.append(agora + c["dura"] * folego)
        agora += SONDA
    return espera


def por_maquina(corridas, extras, folego=1.0, desde=0):
    return sum(simular([c for c in corridas if c["maquina"] == maquina], extras, folego, desde) for maquina in {c["maquina"] for c in corridas})
