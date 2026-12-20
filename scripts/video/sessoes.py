import glob
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone

from scripts.video import audio, inventario, transcricao
from scripts.video.candidatas_entrada import ler_roteiro

PC = "windows-pc"
PASTA_NO_PC = "C:/Users/sadvi/Videos/software-factory-v3"
RAIZ_DOS_DADOS = "/home/factory/video-dados"
PADRAO_DA_SESSAO = re.compile(r"^(\d{4}-\d{2}-\d{2})_\d{2}-\d{2}(_\d+)?$")
SEGUNDOS_ESCUTADOS = 90
FRASES_POR_CENA = 3
PALAVRAS_MINIMAS_DA_FRASE = 3
COMPUTE_TYPE = "int8"
LIMIAR = 0.6
TAMANHO_MINIMO_DA_PALAVRA = 4


LACUNA = re.compile(r"\([^)]*\)")


class ErroDeInventario(Exception):
    pass


def listar_no_pc(desde, executar=subprocess.run):
    pasta = PASTA_NO_PC.replace("/", "\\")
    resposta = executar(
        ["ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", PC, f"dir /b /ad {pasta}"],
        capture_output=True, text=True, check=False, timeout=60,
    )
    if resposta.returncode != 0:
        raise ErroDeInventario(f"não consegui listar as sessões do OBS no PC ({PC}): {resposta.stderr.strip()[:200]}")
    nomes = [n.strip() for n in resposta.stdout.splitlines()]
    return sorted(n for n in nomes if PADRAO_DA_SESSAO.match(n) and PADRAO_DA_SESSAO.match(n).group(1) >= desde)


def listar_na_vps(dados):
    achadas = {}
    for pasta in sorted(glob.glob(os.path.join(dados, "gravacao-*", "*"))):
        if os.path.isdir(pasta) and PADRAO_DA_SESSAO.match(os.path.basename(pasta)):
            achadas.setdefault(os.path.basename(pasta), pasta)
    return achadas


def destino_da_copia(dados, nome):
    dia = PADRAO_DA_SESSAO.match(nome).group(1)
    return os.path.join(dados, f"gravacao-pc-{dia[8:10]}{dia[5:7]}")


def copiar_do_pc(nome, destino, executar=subprocess.run):
    os.makedirs(destino, exist_ok=True)
    resposta = executar(
        ["scp", "-r", "-q", "-o", "BatchMode=yes", f"{PC}:{PASTA_NO_PC}/{nome}", destino + "/"],
        capture_output=True, text=True, check=False,
    )
    return os.path.join(destino, nome) if resposta.returncode == 0 and os.path.isdir(os.path.join(destino, nome)) else None


def palavras_de(texto):
    return {p for p in re.findall(r"[a-z']+", texto.lower()) if len(p.strip("'")) >= TAMANHO_MINIMO_DA_PALAVRA}


def assinaturas(frases, cenas=None):
    por_cena = {}
    for f in frases:
        if cenas is not None and f["cena"] not in cenas:
            continue
        dessa = por_cena.setdefault(f["cena"], [])
        palavras = palavras_de(LACUNA.sub(" ", f["frase"]))
        if len(dessa) < FRASES_POR_CENA and len(palavras) >= PALAVRAS_MINIMAS_DA_FRASE:
            dessa.append(palavras)
    return por_cena


def cenas_do_trecho(texto, assinadas):
    ditas = palavras_de(texto)
    notas = {c: max((len(f & ditas) / len(f) for f in frases), default=0) for c, frases in assinadas.items()}
    return sorted(c for c, nota in notas.items() if nota >= LIMIAR), notas


def original_da_sessao(pasta):
    originais, _ = inventario.listar(pasta)
    return os.path.join(pasta, originais[0]) if originais else None


def escutar(arquivo, motor, inicio):
    with tempfile.TemporaryDirectory(prefix="video-sessoes-") as tmp:
        wav = audio.extrair(arquivo, os.path.join(tmp, "voz.wav"), 1, (inicio, inicio + SEGUNDOS_ESCUTADOS))
        palavras = transcricao.transcrever(motor, wav)
    return " ".join(p["palavra"] for p in palavras)


def cenas_das_janelas(janelas, assinadas):
    return sorted({c for janela in janelas for c in cenas_do_trecho(janela, assinadas)[0]})


def examinar(nome, pasta, assinadas, motor, antiga=None):
    arquivo = original_da_sessao(pasta)
    if arquivo is None:
        return {"pasta": nome, "arquivo": None, "duracao_s": None, "cenas": [], "janelas": [], "erro": "sem sf-v3*.mp4"}
    janelas = list(antiga["janelas"]) if antiga else []
    duracao = (antiga or {}).get("duracao_s") or inventario.sondar(arquivo)["duracao_s"]
    cenas = cenas_das_janelas(janelas, assinadas)
    while not cenas and (not janelas or len(janelas) * SEGUNDOS_ESCUTADOS < (duracao or 0)):
        janelas.append(escutar(arquivo, motor.obter(), len(janelas) * SEGUNDOS_ESCUTADOS))
        cenas = cenas_das_janelas(janelas, assinadas)
    return {"pasta": nome, "arquivo": os.path.basename(arquivo), "duracao_s": duracao, "cenas": cenas, "janelas": janelas, "erro": None}


class MotorTardio:
    def __init__(self, threads=transcricao.THREADS):
        self.threads, self.motor = threads, None

    def obter(self):
        if self.motor is None:
            self.motor = transcricao.carregar_modelo(self.threads, COMPUTE_TYPE)
        return self.motor


def guardadas(saida):
    try:
        with open(saida, encoding="utf-8") as arquivo:
            antigas = json.load(arquivo)["sessoes"]
        return {s["pasta"]: {**s, "janelas": s.get("janelas") or ([s["trecho"]] if s.get("trecho") else [])} for s in antigas}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def inventariar(roteiro, desde, dados, saida, cenas=None, copiar=True, listar_pc=listar_no_pc, copiar_pc=copiar_do_pc, motor=None):
    frases = ler_roteiro(roteiro)
    assinadas = assinaturas(frases, cenas)
    no_pc = listar_pc(desde)
    na_vps = listar_na_vps(dados)
    faltando = [n for n in no_pc if n not in na_vps]
    for nome in list(faltando):
        pasta = copiar_pc(nome, destino_da_copia(dados, nome)) if copiar else None
        if pasta:
            na_vps[nome] = pasta
            faltando.remove(nome)
    antigas = guardadas(saida)
    motor = motor or MotorTardio()
    sessoes = [examinar(n, na_vps[n], assinadas, motor, antigas.get(n)) for n in no_pc if n in na_vps]
    cenas = {c: [s["pasta"] for s in sessoes if c in s["cenas"]] for c in sorted(assinadas)}
    sem_gravacao = [c for c, achadas in cenas.items() if not achadas]
    return {
        "roteiro": os.path.abspath(roteiro), "desde": desde, "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pc_mais_recente": no_pc[-1] if no_pc else None, "no_pc": no_pc, "faltando_na_vps": faltando,
        "sessoes": sessoes, "cenas": {str(c): v for c, v in cenas.items()}, "cenas_sem_gravacao": sem_gravacao,
        "desconhecidas": [s["pasta"] for s in sessoes if not s["cenas"]], "ok": not sem_gravacao,
    }


def resumo(inv):
    linhas = [f"Sessões do OBS no PC desde {inv['desde']}: {len(inv['no_pc'])}; na VPS: {len(inv['sessoes'])}; faltando: {len(inv['faltando_na_vps'])}"]
    for cena, achadas in inv["cenas"].items():
        linhas.append(f"cena {cena}: {', '.join(achadas) if achadas else 'NENHUMA GRAVAÇÃO'}")
    if inv["desconhecidas"]:
        linhas.append("desconhecidas (aquecimento ou teste): " + ", ".join(inv["desconhecidas"]))
    for cena in inv["cenas_sem_gravacao"]:
        linhas.append(f"erro: cena {cena}: nenhuma gravação encontrada; pastas do PC fora da VPS: {', '.join(inv['faltando_na_vps']) or 'nenhuma'}")
    return "\n".join(linhas)


def escrever(inv, saida):
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(inv, arquivo, ensure_ascii=False, indent=2)


def recusa_da_trava(caminho, frases, listar_pc=listar_no_pc):
    como = "rode: python -m scripts.video inventario-pc <roteiro> --desde AAAA-MM-DD --saida <inventario.json>, ou passe --sem-inventario"
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            inv = json.load(arquivo)
        cenas = {int(c): achadas for c, achadas in inv["cenas"].items()}
        mais_recente = inv["pc_mais_recente"]
        desde = inv["desde"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return f"sem inventário das gravações em {caminho}: {como}"
    pedidas = {f["cena"] for f in frases}
    sem = sorted(c for c in pedidas if not cenas.get(c))
    if sem:
        return f"o inventário {caminho} não cobre a cena {sem[0]} deste roteiro: {como}"
    try:
        agora = listar_pc(desde)
    except ErroDeInventario as erro:
        return f"{erro}; sem ver o PC não dá para saber se o inventário está em dia: passe --sem-inventario"
    if agora and (mais_recente is None or agora[-1] > mais_recente):
        return f"o PC tem a sessão {agora[-1]}, mais nova que o inventário ({mais_recente}): {como}"
    return None
