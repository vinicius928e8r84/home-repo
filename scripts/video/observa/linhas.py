import os

from scripts.video import registro
from scripts.video.observa import cota, sessoes

QUEM = "agente"


def quando_de(sessao):
    momento = cota.instante_utc(sessao.get("fim")) or cota.instante_utc(sessao.get("aberto"))
    return momento.isoformat(timespec="seconds") if momento else None


def linha_de(sessao, serie, partes_da_cota):
    custo = sessao["custo"]
    linha = {"quando": quando_de(sessao), "serie": serie, "parte": sessao["parte"], "etapa": sessao["etapa"], "tipo": "sessao",
             "quem": QUEM, "ferramenta": registro.FERRAMENTA, "worker": sessao["worker"], "modelo": sessao["modelo"],
             "aberto": sessao["aberto"], "horas": sessao["horas"], "tokens": sessao["tokens"], "preco": custo["preco"]}
    for campo in ("entrada", "saida", "cache_lido", "cache_escrito"):
        linha[campo] = sessao[campo]
    if custo["usd"] is not None:
        linha["custo_usd"], linha["custo_brl"] = custo["usd"], custo["brl"]
    if id(sessao) in partes_da_cota:
        linha["cota_7d_pct"] = partes_da_cota[id(sessao)]
    return linha


def ja_gravadas(pasta):
    return {(l.get("worker"), l.get("aberto")) for l in sessoes.ler_jsonl(os.path.join(pasta, registro.ARQUIVO)) if l.get("tipo") == "sessao"}


def gravar(pasta_da_serie, achadas, partes_da_cota, simular=False):
    serie = os.path.basename(os.path.normpath(pasta_da_serie))
    gravadas, repetidas, erros = 0, 0, []
    for sessao in achadas:
        if sessao["destino"] != sessoes.PARTE:
            continue
        pasta = os.path.join(pasta_da_serie, f"parte-{sessao['parte']}")
        if (sessao["worker"], sessao["aberto"]) in ja_gravadas(pasta):
            repetidas += 1
            continue
        linha = linha_de(sessao, serie, partes_da_cota)
        problemas = registro.validar(linha) if simular else registro.anexar(pasta, linha)
        erros += [f"{sessao['worker']}: {p}" for p in problemas]
        gravadas += 0 if problemas else 1
    return {"gravadas": gravadas, "repetidas": repetidas, "erros": erros}
