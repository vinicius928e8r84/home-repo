import os
import re
from datetime import datetime, timedelta, timezone

from scripts.video import registro
from scripts.video.observa import sessoes

LACUNA_S = 30 * 60
CAUDA_S = 90
DONO = "dono"
PRESENCA = "presenca"
NOME_DO_ORIGINAL = re.compile(r"(\d{4}-\d\d-\d\d) (\d\d)-(\d\d)-(\d\d)")


def instante(texto):
    try:
        momento = datetime.fromisoformat(str(texto))
    except ValueError:
        return None
    return momento if momento.tzinfo else None


def intervalos_de_pontos(momentos):
    if not momentos:
        return []
    momentos = sorted(momentos)
    achados, comeco, anterior = [], momentos[0], momentos[0]
    for momento in momentos[1:]:
        if (momento - anterior).total_seconds() > LACUNA_S:
            achados.append((comeco, anterior + timedelta(seconds=CAUDA_S)))
            comeco = momento
        anterior = momento
    return achados + [(comeco, anterior + timedelta(seconds=CAUDA_S))]


def pontos_do_arquivo(caminho, campo):
    return [m for m in (instante(linha.get(campo)) for linha in sessoes.ler_jsonl(caminho)) if m]


def intervalos_de_originais(originais, fuso_h):
    fuso = timezone(timedelta(hours=fuso_h))
    achados = []
    for sessao in originais.get("sessoes", []):
        for arquivo in sessao.get("arquivos", []):
            achou = NOME_DO_ORIGINAL.search(str(arquivo.get("arquivo")))
            duracao = arquivo.get("duracao_s")
            if achou and isinstance(duracao, (int, float)) and duracao > 0:
                inicio = datetime.strptime(f"{achou.group(1)} {achou.group(2)}:{achou.group(3)}:{achou.group(4)}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=fuso)
                achados.append((inicio, inicio + timedelta(seconds=duracao)))
    return sorted(achados)


def linha_de(intervalo, etapa, fonte, identidade):
    (inicio, fim), (serie, parte) = intervalo, identidade
    return {"quando": inicio.isoformat(timespec="seconds"), "serie": serie, "parte": parte, "etapa": etapa, "tipo": PRESENCA, "quem": DONO,
            "ferramenta": registro.FERRAMENTA, "fonte": fonte, "horas": round((fim - inicio).total_seconds() / 3600, 4)}


def gravar(pasta, etapa, fonte, intervalos):
    serie, parte = registro.serie_e_parte(pasta)
    if serie is None:
        return {"gravadas": 0, "repetidas": 0, "erros": [f"{pasta} não se chama parte-<n> dentro da série"]}
    existentes = {(l.get("quando"), l.get("etapa"), l.get("fonte")) for l in sessoes.ler_jsonl(os.path.join(pasta, registro.ARQUIVO)) if l.get("tipo") == PRESENCA}
    gravadas, repetidas, erros = 0, 0, []
    for intervalo in intervalos:
        linha = linha_de(intervalo, etapa, fonte, (serie, parte))
        if (linha["quando"], etapa, fonte) in existentes:
            repetidas += 1
            continue
        problemas = registro.anexar(pasta, linha)
        erros += problemas
        gravadas += 0 if problemas else 1
    return {"gravadas": gravadas, "repetidas": repetidas, "erros": erros}


def horas_por_etapa(linhas):
    por_etapa = {}
    for linha in linhas:
        if linha.get("quem") == DONO and linha.get("tipo") == PRESENCA and linha.get("etapa") and isinstance(linha.get("horas"), (int, float)):
            por_etapa[linha["etapa"]] = por_etapa.get(linha["etapa"], 0) + linha["horas"]
    return {etapa: round(horas, 3) for etapa, horas in por_etapa.items()}
