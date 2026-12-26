import json
from datetime import timedelta

from scripts.posts_x import fila, item, pacote_tela, redes_falsas

TITULOS = ("I let robots water my plants for a month", "My plants have a robot gardener now", "30 days, 12 plants, zero watering")
DESCRICAO = "00:00 The dry balcony\n00:20 Building the robot\n00:50 One month later\n\nEvery part is in the pinned comment.\n\n#plants"
FALAS = (
    (0, "This balcony used to be a desert."), (8, "I forget to water everything."), (20, "So I built a small robot."),
    (31, "It has a pump and a sensor."), (42, "The first test flooded the floor."), (50, "One month later, this is the balcony."), (72, "Only one plant died."),
)
DURACAO = 90
CURTO = {"titulo": "The robot flooded my balcony #Shorts", "texto": "It had one job.\n\n#plants"}
OUTRO = {"titulo": "A tomato, 30 days in 20 seconds #Shorts", "texto": "Nobody watered it but the robot."}


def _legenda():
    fins = [comeco for comeco, _ in FALAS[1:]] + [DURACAO]
    return "\n".join(f"{n}\n00:{a // 60:02}:{a % 60:02},000 --> 00:{b // 60:02}:{b % 60:02},000\n{escrito}\n" for n, ((a, escrito), b) in enumerate(zip(FALAS, fins, strict=True), 1))


def longo(pasta, video, capa, titulos=TITULOS):
    pasta.mkdir()
    pares = [{"titulo": titulo, "miniatura": f"capa-{n}.png"} for n, titulo in enumerate(titulos)]
    dados = {"video": "v.mp4", "descricao": "d.txt", "legenda": "l.srt", "canal": "UCexemplo", "privacidade": "unlisted"}
    dados |= {"para_criancas": False, "duracao_s": DURACAO, "pares": pares} | pares[0]
    corpos = {"v.mp4": video + pasta.name.encode(), "d.txt": DESCRICAO.encode(), "l.srt": _legenda().encode(), "p.json": json.dumps(dados).encode()}
    for arquivo, corpo in (corpos | {f"capa-{n}.png": capa(n, False) for n in range(len(titulos))}).items():
        (pasta / arquivo).write_bytes(corpo)
    return {"pacote": str(pasta / "p.json"), "redes": {"youtube": {}}}


def curto(arquivo, video, capas, escrito=CURTO):
    raiz, nome = arquivo.parent, arquivo.stem
    arquivo.write_bytes(video + nome.encode())
    for n, capa in enumerate(capas):
        (raiz / f"{nome}-{n}.png").write_bytes(capa)
    guardadas = [str(raiz / f"{nome}-{n}.png") for n in range(len(capas))]
    return {"anexo": str(arquivo), "redes": {"youtube": escrito}, "capas": guardadas}


def incluir(pasta, pedido, quando, agora):
    estado = fila.ler(pasta)
    with redes_falsas.video_medido():
        novo = item.incluir(estado, pedido | {"origem": "aberta", "quando": quando.isoformat()}, pasta, agora)
    fila.gravar(estado, pasta)
    return novo[0]["id"]


def montar(raiz, agora, capa, video=None):
    pasta = raiz / "persona/posts"
    pasta.mkdir(parents=True)
    video = video or (pacote_tela.TELAS / "exemplo.mp4").read_bytes()
    amanha = (agora + timedelta(days=1)).replace(hour=12, minute=30, second=0, microsecond=0)
    incluir(pasta, longo(raiz / "longo", video, capa), amanha, agora)
    incluir(pasta, curto(raiz / "dois.mp4", video, [capa(n, True) for n in range(3)]), amanha + timedelta(days=1), agora)
    incluir(pasta, curto(raiz / "tres.mp4", video, [], OUTRO), amanha + timedelta(days=2), agora)
    (pasta / "LIGADO-youtube").touch()
    return pasta
