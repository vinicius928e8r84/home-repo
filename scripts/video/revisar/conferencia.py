import re
from pathlib import Path

from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

FALHA = "falha"
AVISO = "aviso"
PADRAO = "conferir*.json"
SEM = "sem medida"
ENTRADA = re.compile(r"--(prosodia|soltas|aprovado)\b")


def achar(trabalho):
    return sorted(str(p) for p in Path(trabalho).glob(PADRAO)) if Path(trabalho).is_dir() else []


def itens_de(dados, caminho, estado):
    itens = dados.get("itens") if isinstance(dados, dict) else None
    if not isinstance(itens, list):
        raise ErroDeRevisao(f"{caminho} não é o JSON do conferir --saida (falta a lista de itens)")
    return [{"grupo": str(i.get("grupo", "")), "nome": str(i.get("nome", "")), "texto": str(i.get("texto", "")), "detalhes": [str(d) for d in i.get("detalhes") or []]}
            for i in itens if isinstance(i, dict) and i.get("estado") == estado]


def sem_entrada_de(dados):
    achados = []
    for i in dados["itens"]:
        casou = ENTRADA.search(str(i.get("texto", ""))) if isinstance(i, dict) and i.get("estado") == SEM else None
        if casou:
            achados.append({"campo": casou.group(1), "texto": f"{i.get('nome', '')}: {i.get('texto', '')}"})
    return achados


def _mais_velho(caminho, video):
    return Path(caminho).stat().st_mtime_ns < Path(video).stat().st_mtime_ns


def ler(caminhos, video):
    if not caminhos:
        return None
    falhas, avisos, medidos, sem_medida, sem_entrada = [], [], 0, 0, []
    for caminho in caminhos:
        dados = ler_json(caminho)
        do_video = Path(str(dados.get("video", ""))).name if isinstance(dados, dict) else ""
        if do_video != Path(video).name:
            raise ErroDeRevisao(f"{caminho} é a conferência de {do_video or 'outro vídeo'}, não de {Path(video).name}: rode o conferir neste vídeo")
        if _mais_velho(caminho, video):
            raise ErroDeRevisao(f"{caminho} é mais velho que {Path(video).name}: é a conferência de uma renderização anterior; rode o conferir de novo neste vídeo")
        falhas += itens_de(dados, caminho, FALHA)
        avisos += itens_de(dados, caminho, AVISO)
        sem_medida += len(itens_de(dados, caminho, SEM))
        medidos += len(dados["itens"])
        sem_entrada += sem_entrada_de(dados)
    return {"arquivos": [Path(c).name for c in caminhos], "medidos": medidos, "falhas": falhas, "avisos": avisos, "sem_medida": sem_medida, "sem_entrada": sem_entrada}
