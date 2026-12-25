import json
import re
import unicodedata
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import fila, sininho_pagina, site
from scripts.posts_x.site import TelaDiferente

PRIVADO = Path.home() / ".local/state/posts-x/sininho"
LIGADO = site.LIGADO_DO_SININHO
PALAVRAS = "sininho-palavras.txt"
AJUSTES = "sininho.json"
ESTADO = "estado.json"
LIDO = "lido.json"
PARADA = "parada.txt"
PENDENTES = "pendentes.json"
PADRAO = {
    "leituras_por_dia": 4,
    "horas_entre_leituras": 3,
    "avisos_por_dia": 5,
    "horas_entre_avisos": 1,
    "silencio": ["22:00", "08:00"],
}
LEITURAS_POR_DIA = 6
HORAS_ENTRE_LEITURAS = 2
AVISOS_POR_DIA = 5
HORAS_ENTRE_AVISOS = 1
IDADE = timedelta(minutes=30)
FOLGA_DO_RELOGIO = timedelta(minutes=5)
RESPOSTAS = 30
DIA = timedelta(days=1)
GUARDA = timedelta(days=7)
MARCAS = 50


class Desligar(RuntimeError):
    pass


def _json(arquivo, vazio):
    if not arquivo.exists():
        return vazio
    return json.loads(arquivo.read_text(encoding="utf-8"))


def _gravar(arquivo, dados):
    guarda.trocar(arquivo, json.dumps(dados, ensure_ascii=False))


def _simples(texto):
    sem_acento = (letra for letra in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(letra))
    return " ".join("".join(sem_acento).casefold().split())


def ler_ajustes(pasta):
    try:
        lidos = _json(pasta / AJUSTES, {})
        if lidos.keys() - PADRAO.keys():
            raise ValueError
        dados = PADRAO | lidos
        inicio, fim = map(time.fromisoformat, dados["silencio"])
        return {
            "leituras": (min(LEITURAS_POR_DIA, dados["leituras_por_dia"]), max(HORAS_ENTRE_LEITURAS, dados["horas_entre_leituras"])),
            "avisos": (min(AVISOS_POR_DIA, dados["avisos_por_dia"]), max(HORAS_ENTRE_AVISOS, dados["horas_entre_avisos"])),
            "silencio": (inicio, fim),
        }
    except (ValueError, TypeError, AttributeError):
        raise Desligar(f"não entendi o {AJUSTES}") from None


def ler_palavras(pasta):
    arquivo = pasta / PALAVRAS
    linhas = arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []
    palavras = [" ".join(linha.split()) for linha in linhas if linha.strip()]
    if not palavras:
        raise Desligar(f"a lista de palavras está vazia: escreva uma por linha em {arquivo}")
    return palavras


def ler_estado(privado):
    try:
        estado = {"leituras": [], "avisos": [], "avisados": {}} | _json(privado / ESTADO, {})
        for marca in (*estado["leituras"], *estado["avisos"], *estado["avisados"].values()):
            datetime.fromisoformat(marca)
        return estado
    except (ValueError, TypeError, AttributeError):
        raise Desligar(f"não consegui ler o contador em {privado / ESTADO}") from None


def _cabe(marcas, limite, agora):
    teto, horas = limite
    idades = [agora - datetime.fromisoformat(marca) for marca in marcas]
    return sum(idade < DIA for idade in idades) < teto and all(idade >= timedelta(hours=horas) for idade in idades)


def _em_silencio(silencio, hora):
    inicio, fim = silencio
    return inicio <= hora < fim if inicio <= fim else hora >= inicio or hora < fim


def _pode_avisar(estado, ajustes, agora, zona):
    return not _em_silencio(ajustes["silencio"], agora.astimezone(zona).time()) and _cabe(estado["avisos"], ajustes["avisos"], agora)


def _assuntos(texto, palavras):
    texto = _simples(texto)
    return [palavra for palavra in palavras if re.search(rf"(?<!\w){re.escape(_simples(palavra))}(?!\w)", texto)]


def _vale(post, estado, agora):
    idade = agora - guarda.momento(post["quando"])
    poucas = post["respostas"] is None or post["respostas"] <= RESPOSTAS
    return -FOLGA_DO_RELOGIO <= idade <= IDADE and poucas and post["numero"] not in estado["avisados"]


def _aviso(post, assuntos, agora):
    minutos = max(0, int((agora - guarda.momento(post["quando"])).total_seconds() // 60))
    endereco = f"https://x.com/{post['conta']}/status/{post['numero']}"
    return f"vale responder: @{post['conta']} postou há {minutos} min sobre {', '.join(assuntos)}. {endereco} (quem responde é você)"


def _escolher(posts, palavras, estado, agora):
    for post in sorted(posts, key=lambda p: guarda.momento(p["quando"]), reverse=True):
        assuntos = _assuntos(post["texto"], palavras)
        if assuntos and _vale(post, estado, agora):
            estado["avisos"] = [*estado["avisos"], agora.isoformat()][-MARCAS:]
            estado["avisados"][post["numero"]] = agora.isoformat()
            return [_aviso(post, assuntos, agora)]
    return []


def _recente(marca, agora):
    return timedelta(0) <= agora - datetime.fromisoformat(marca) < GUARDA


def _limpar(privado, agora):
    try:
        lidos = _json(privado / LIDO, [])
        ficam = [lido for lido in lidos if _recente(lido["lido_em"], agora)]
        if ficam != lidos:
            _gravar(privado / LIDO, ficam)
    except (ValueError, TypeError, KeyError):
        (privado / LIDO).unlink()
    try:
        estado = ler_estado(privado)
    except Desligar:
        return
    ficam = {numero: marca for numero, marca in estado["avisados"].items() if _recente(marca, agora)}
    if ficam != estado["avisados"]:
        _gravar(privado / ESTADO, estado | {"avisados": ficam})


def _ativo(pasta):
    return (pasta / LIGADO).exists() and not any((pasta / nome).exists() for nome in ("PARAR", site.PARADO))


def _rodada(pasta, privado, relogio, ler):
    ajustes, palavras, estado, zona = ler_ajustes(pasta), ler_palavras(pasta), ler_estado(privado), fila.fuso(pasta)
    agora = relogio()
    if not _cabe(estado["leituras"], ajustes["leituras"], agora) or not _pode_avisar(estado, ajustes, agora, zona):
        return []
    estado["leituras"] = [*estado["leituras"], agora.isoformat()][-MARCAS:]
    _gravar(privado / ESTADO, estado)
    leitura = ler()
    agora = relogio()
    _gravar(privado / LIDO, [*_json(privado / LIDO, []), {"lido_em": agora.isoformat(), **leitura}])
    if not _ativo(pasta) or not _pode_avisar(estado, ajustes, agora, zona):
        return []
    avisos = _escolher(leitura["posts"], palavras, estado, agora)
    if avisos:
        _gravar(privado / PENDENTES, [*_json(privado / PENDENTES, []), *avisos])
    _gravar(privado / ESTADO, estado)
    return avisos


def _parar(pasta, privado, erro):
    motivo = str(erro) if isinstance(erro, (Desligar, TelaDiferente)) else type(erro).__name__
    do_x = not isinstance(erro, Desligar)
    volta = f"crie {pasta / LIGADO}"
    if do_x:
        volta = f"o envio pelo site parou junto, apague {pasta / site.PARADO} e {volta}"
    try:
        guarda.trocar(privado / PARADA, f"desliguei a leitura do sininho do X: {motivo}. Não tento de novo; para voltar, {volta}")
    finally:
        if do_x:
            site.parar(pasta, motivo)
        (pasta / LIGADO).unlink(missing_ok=True)


def _rodada_ou_parada(pasta, privado, relogio, ler):
    try:
        return _rodada(pasta, privado, relogio, ler)
    except Exception as erro:
        _parar(pasta, privado, erro)
        return []


def agora_mesmo():
    return datetime.now(timezone.utc)


def rodar(pasta=None, privado=None, relogio=None, ler=None):
    pasta, privado = pasta or fila.PASTA, privado or PRIVADO
    relogio, ler = relogio or agora_mesmo, ler or sininho_pagina.ler
    with guarda.tranca(privado):
        _limpar(privado, relogio())
        if not _ativo(pasta):
            return []
        try:
            with guarda.tranca(pasta / "rodada", esperar=False), guarda.tranca(pasta, esperar=False):
                return _rodada_ou_parada(pasta, privado, relogio, ler)
        except BlockingIOError:
            return []


def entregar_avisos(avisar, privado=None):
    privado = privado or PRIVADO
    with guarda.tranca(privado):
        pendentes = _json(privado / PENDENTES, [])
        faltam = [aviso for aviso in pendentes if not avisar(aviso)]
        if faltam != pendentes:
            _gravar(privado / PENDENTES, faltam)


def entregar_parada(avisar, privado=None):
    arquivo = (privado or PRIVADO) / PARADA
    if arquivo.exists() and avisar(arquivo.read_text(encoding="utf-8")):
        arquivo.unlink()


def resumo():
    estado, agora = ler_estado(PRIVADO), agora_mesmo()
    lidas = sum(agora - datetime.fromisoformat(marca) < DIA for marca in estado["leituras"])
    situacao = "ligado" if _ativo(fila.PASTA) else f"desligado (liga com o arquivo {fila.PASTA / LIGADO}, sem o PARAR e o {site.PARADO})"
    linhas = [f"{situacao}; {lidas} de {ler_ajustes(fila.PASTA)['leituras'][0]} leituras nas últimas 24 h"]
    for ultima in _json(PRIVADO / LIDO, [])[-1:]:
        quantos = f"{len(ultima['posts'])} posts de conta com sino e {ultima['sem_link']} avisos sem link"
        linhas.append(f"última leitura, {ultima['lido_em'][:16]}: {quantos}")
    return "\n".join(linhas)
