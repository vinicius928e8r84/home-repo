import hashlib
import json
import os
import shutil
from pathlib import Path

from scripts.video.revisar import curta
from scripts.video.revisar.entrada import ErroDeRevisao

PAGINA = Path(__file__).resolve().parent / "pagina"
MODELO = "index.html"
CHEIA = "cheia.html"
VIDEO = "video"
ANTES = "antes"
MARCA_DOS_DADOS = "__DADOS__"
MARCA_DO_TITULO = "__TITULO__"
MARCA_DO_ITEM = "__ITEM__"
MARCA_DA_CURTA = "__CURTA__"


def item_do_voto(arquivo):
    return f"Video review of {arquivo}"


def chave(nome, notas):
    base = json.dumps([nome, notas], sort_keys=True, ensure_ascii=False)
    return f"revisar:{nome}:{hashlib.sha256(base.encode('utf-8')).hexdigest()[:12]}"


def montar_dados(video, antes, conteudo):
    nome = Path(video["arquivo"]).stem
    notas = conteudo.get("notas", [])
    return {
        "nome": nome,
        "arquivo": Path(video["arquivo"]).name,
        "item": item_do_voto(Path(video["arquivo"]).name),
        "video": {"src": VIDEO + Path(video["arquivo"]).suffix, **{c: video[c] for c in ("fps", "largura", "altura", "duracao", "quadros")}},
        "antes": {"src": ANTES + Path(antes).suffix, "arquivo": Path(antes).name} if antes else None,
        "cenas": conteudo["cenas"],
        "palavras": conteudo["palavras"],
        "fonte_das_palavras": conteudo.get("fonte_das_palavras", "conferir"),
        "notas": notas,
        "sem_lugar": conteudo.get("sem_lugar", []),
        "notas_arquivo": conteudo.get("notas_arquivo"),
        "conferir": conteudo.get("conferir"),
        "rascunho": bool(conteudo.get("rascunho")),
        "chave": chave(nome, notas),
    }


def no_script(dados):
    return json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def no_atributo(texto):
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;").replace("'", "&#39;")


def pagina(dados):
    modelo = (PAGINA / MODELO).read_text(encoding="utf-8")
    item = no_atributo(json.dumps([dados["item"]], ensure_ascii=False))
    return modelo.replace(MARCA_DO_TITULO, no_atributo(dados["arquivo"])).replace(MARCA_DO_ITEM, item).replace(MARCA_DA_CURTA, curta.html(dados)).replace(MARCA_DOS_DADOS, no_script(dados))


def ligar(origem, destino):
    origem, destino = Path(origem), Path(destino)
    if destino.exists() and os.path.samefile(origem, destino):
        return "ja ligado"
    if destino.exists() or destino.is_symlink():
        destino.unlink()
    try:
        os.link(origem, destino)
        return "ligado"
    except OSError:
        shutil.copy2(origem, destino)
        return "copiado"


def escrever(pasta, dados, video, antes=None):
    pasta = Path(pasta)
    if not Path(video).is_file() or (antes and not Path(antes).is_file()):
        raise ErroDeRevisao(f"o vídeo {video if not Path(video).is_file() else antes} não existe")
    pasta.mkdir(parents=True, exist_ok=True)
    feitos = {dados["video"]["src"]: ligar(video, pasta / dados["video"]["src"])}
    if antes:
        feitos[dados["antes"]["src"]] = ligar(antes, pasta / dados["antes"]["src"])
    for peca in sorted(PAGINA.iterdir()):
        if peca.name != MODELO and peca.is_file():
            shutil.copyfile(peca, pasta / peca.name)
    for nome in (MODELO, CHEIA):
        (pasta / nome).write_text(pagina(dados), encoding="utf-8")
    return pasta / MODELO, feitos
