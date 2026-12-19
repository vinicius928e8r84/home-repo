from pathlib import Path

from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

FALHA = "falha"
PADRAO = "conferir*.json"


def achar(trabalho):
    return sorted(str(p) for p in Path(trabalho).glob(PADRAO)) if Path(trabalho).is_dir() else []


def falhas_de(dados, caminho):
    itens = dados.get("itens") if isinstance(dados, dict) else None
    if not isinstance(itens, list):
        raise ErroDeRevisao(f"{caminho} não é o JSON do conferir --saida (falta a lista de itens)")
    return [{"grupo": str(i.get("grupo", "")), "nome": str(i.get("nome", "")), "texto": str(i.get("texto", "")), "detalhes": [str(d) for d in i.get("detalhes") or []]}
            for i in itens if isinstance(i, dict) and i.get("estado") == FALHA]


def ler(caminhos, video):
    if not caminhos:
        return None
    falhas, medidos = [], 0
    for caminho in caminhos:
        dados = ler_json(caminho)
        do_video = Path(str(dados.get("video", ""))).name if isinstance(dados, dict) else ""
        if do_video != Path(video).name:
            raise ErroDeRevisao(f"{caminho} é a conferência de {do_video or 'outro vídeo'}, não de {Path(video).name}: rode o conferir neste vídeo")
        falhas += falhas_de(dados, caminho)
        medidos += len(dados["itens"])
    return {"arquivos": [Path(c).name for c in caminhos], "medidos": medidos, "falhas": falhas}
