import json
from datetime import datetime, timedelta

from scripts.posts_x import fila, item, pacote_tela, redes_falsas

CORTE = {"titulo": "A sink on the space station #Shorts", "texto": "No gravity, no sink.\n\nSo how do they wash their hands?\n\n#space"}
OUTRO = {"titulo": "", "texto": "Ice cream in space does not melt.\n\nIt crumbles."}
DO_X = ["I thought this was fake\n\nSo I tested it", "Here is the test"]
LONGO = {"titulo": "How astronauts live for six months", "descricao": "00:00 Intro\n00:20 Food\n00:40 Sleep\n\nEvery source is in the pinned comment."}
LEGENDA = "1\n00:00:00,000 --> 00:00:02,000\nThis is how they live\n"
LIGADAS = ("api", "facebook", "instagram", "tiktok")


def _longo(raiz, video):
    dados = {"video": "v.mp4", "descricao": "d.txt", "miniatura": "m.png", "legenda": "l.srt", "titulo": LONGO["titulo"]}
    dados |= {"canal": "UCexemplo", "privacidade": "unlisted", "para_criancas": False, "duracao_s": 2}
    capa = (pacote_tela.TELAS / "exemplo.png").read_bytes()
    corpos = {"v.mp4": video + b"longo", "d.txt": LONGO["descricao"].encode(), "m.png": capa, "l.srt": LEGENDA.encode()}
    for nome, corpo in (corpos | {"p.json": json.dumps(dados).encode()}).items():
        (raiz / nome).write_bytes(corpo)
    return {"pacote": str(raiz / "p.json"), "redes": {"youtube": {}}}


def _corte(raiz, nome, video, redes):
    (raiz / nome).write_bytes(video)
    return {"anexo": str(raiz / nome), "redes": redes}


def montar(raiz, agora=None):
    agora = agora or datetime.now().astimezone()
    pasta = raiz / "persona/posts"
    pasta.mkdir(parents=True)
    video = (pacote_tela.TELAS / "exemplo.mp4").read_bytes()
    amanha = (agora + timedelta(days=1)).replace(hour=12, minute=30, second=0, microsecond=0)
    pedidos = [
        (agora - timedelta(minutes=5), _corte(raiz, "um.mp4", video, {"youtube": CORTE, "facebook": CORTE})),
        (amanha, _corte(raiz, "dois.mp4", video + b"dois", {"instagram": OUTRO, "tiktok": OUTRO, "linkedin": OUTRO})),
        (amanha + timedelta(days=2), _longo(raiz, video)),
    ]
    estado = fila.ler(pasta)
    for quando, pedido in pedidos:
        with redes_falsas.video_medido():
            item.incluir(estado, pedido | {"origem": "aberta", "quando": quando.isoformat()}, pasta, agora)
    do_x = {"origem": "aberta", "quando": (amanha + timedelta(days=1)).isoformat(), "partes": DO_X, "anexo": str(pacote_tela.TELAS / "exemplo.png")}
    fila.incluir(estado, do_x, pasta, agora)
    fila.gravar(estado, pasta)
    for nome in LIGADAS:
        (pasta / f"LIGADO-{nome}").touch()
    return pasta
