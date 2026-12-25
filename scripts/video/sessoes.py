import functools
import glob
import json
import os
import re
import subprocess
import tempfile
from types import SimpleNamespace

from scripts.video import audio, inventario, transcricao
from scripts.video.candidatas_entrada import ler_roteiro

PC = "windows-pc"
PASTA_NO_PC = "Videos/software-factory-v3"
RAIZ_DOS_DADOS = os.path.expanduser("~/video-dados")
SESSAO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})_\d{2}-\d{2}(_\d+)?$")
LACUNA = re.compile(r"\([^)]*\)")
JANELA_S = 90
LIMIAR = 0.6
COMO = "rode: python -m scripts.video inventario-pc <roteiro> --desde AAAA-MM-DD --saida <inventario.json>, ou passe --sem-inventario"


class ErroDeInventario(Exception):
    pass


def listar_no_pc(desde, executar=subprocess.run):
    comando = ["ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", PC, "dir /b /ad " + PASTA_NO_PC.replace("/", "\\")]
    resposta = executar(comando, capture_output=True, text=True, check=False, timeout=60)
    if resposta.returncode != 0:
        raise ErroDeInventario(f"não consegui listar as sessões do OBS no PC ({PC}): {resposta.stderr.strip()[:200]}")
    nomes = (n.strip() for n in resposta.stdout.splitlines())
    return sorted(n for n in nomes if SESSAO.match(n) and n[:10] >= desde)


def listar_na_vps(dados):
    achadas = {}
    for pasta in sorted(glob.glob(os.path.join(dados, "gravacao-*", "*"))):
        if os.path.isdir(pasta) and SESSAO.match(os.path.basename(pasta)):
            achadas.setdefault(os.path.basename(pasta), pasta)
    return achadas


def copiar_do_pc(nome, destino, executar=subprocess.run):
    os.makedirs(destino, exist_ok=True)
    comando = ["scp", "-r", "-q", "-o", "BatchMode=yes", f"{PC}:{PASTA_NO_PC}/{nome}", destino + "/"]
    pasta = os.path.join(destino, nome)
    return pasta if executar(comando, capture_output=True, text=True, check=False).returncode == 0 and os.path.isdir(pasta) else None


def palavras_de(texto):
    return {p for p in re.findall(r"[a-z']+", LACUNA.sub(" ", texto.lower())) if len(p.strip("'")) >= 4}


def assinaturas(frases, cenas=None):
    por_cena = {}
    for f in frases:
        if cenas is None or f["cena"] in cenas:
            dessa = por_cena.setdefault(f["cena"], [])
            palavras = palavras_de(f["frase"])
            if len(dessa) < 3 and len(palavras) >= 3:
                dessa.append(palavras)
    return por_cena


def cenas_dos_trechos(trechos, assinadas):
    ditas = [palavras_de(t) for t in trechos]
    return sorted(c for c, frases in assinadas.items() if any(len(f & d) / len(f) >= LIMIAR for f in frases for d in ditas))


def escutar(arquivo, motor, inicio):
    with tempfile.TemporaryDirectory(prefix="video-sessoes-") as tmp:
        wav = audio.extrair(arquivo, os.path.join(tmp, "voz.wav"), 1, (inicio, inicio + JANELA_S))
        return " ".join(p["palavra"] for p in transcricao.transcrever(motor(), wav))


def examinar(sessao, assinadas, motor, antiga):
    nome, pasta = sessao
    originais, _ = inventario.listar(pasta)
    if not originais:
        return {"pasta": nome, "duracao_s": None, "cenas": [], "janelas": [], "erro": "sem sf-v3*.mp4"}
    arquivo = os.path.join(pasta, originais[0])
    janelas = list(antiga.get("janelas") or ([antiga["trecho"]] if antiga.get("trecho") else []))
    duracao = antiga.get("duracao_s") or inventario.sondar(arquivo)["duracao_s"]
    cenas = cenas_dos_trechos(janelas, assinadas)
    while not cenas and (not janelas or len(janelas) * JANELA_S < (duracao or 0)):
        janelas.append(escutar(arquivo, motor, len(janelas) * JANELA_S))
        cenas = cenas_dos_trechos(janelas, assinadas)
    return {"pasta": nome, "duracao_s": duracao, "cenas": cenas, "janelas": janelas, "erro": None}


def guardadas(saida):
    try:
        with open(saida, encoding="utf-8") as arquivo:
            return {s["pasta"]: s for s in json.load(arquivo)["sessoes"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def inventariar(args, cenas=None, ganchos=None):
    ganchos = ganchos or SimpleNamespace(listar_pc=listar_no_pc, copiar_pc=copiar_do_pc, motor=None)
    assinadas = assinaturas(ler_roteiro(args.roteiro), cenas)
    no_pc, na_vps = ganchos.listar_pc(args.desde), listar_na_vps(args.dados)
    for nome in [n for n in no_pc if n not in na_vps and not args.sem_copiar]:
        na_vps[nome] = ganchos.copiar_pc(nome, os.path.join(args.dados, f"gravacao-pc-{nome[8:10]}{nome[5:7]}")) or na_vps.get(nome)
    antigas = guardadas(args.saida)
    motor = ganchos.motor or functools.cache(lambda: transcricao.carregar_modelo(transcricao.THREADS, "int8"))
    sessoes = [examinar((n, na_vps[n]), assinadas, motor, antigas.get(n, {})) for n in no_pc if na_vps.get(n)]
    achadas = {str(c): [s["pasta"] for s in sessoes if c in s["cenas"]] for c in sorted(assinadas)}
    return {
        "desde": args.desde, "pc_mais_recente": no_pc[-1] if no_pc else None, "faltando_na_vps": [n for n in no_pc if not na_vps.get(n)],
        "sessoes": sessoes, "cenas": achadas, "desconhecidas": [s["pasta"] for s in sessoes if not s["cenas"]],
        "cenas_sem_gravacao": [int(c) for c, v in achadas.items() if not v],
    }


def resumo(inv):
    faltando = ", ".join(inv["faltando_na_vps"]) or "nenhuma"
    linhas = [f"Sessões do OBS no PC desde {inv['desde']}: {len(inv['sessoes'])} na VPS, {len(inv['faltando_na_vps'])} faltando"]
    linhas += [f"cena {c}: {', '.join(v) or 'NENHUMA GRAVAÇÃO'}" for c, v in inv["cenas"].items()]
    linhas.append("desconhecidas (aquecimento ou teste): " + (", ".join(inv["desconhecidas"]) or "nenhuma"))
    linhas += [f"erro: cena {c}: nenhuma gravação encontrada; pastas do PC fora da VPS: {faltando}" for c in inv["cenas_sem_gravacao"]]
    return "\n".join(linhas)


def escrever(inv, saida):
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(inv, arquivo, ensure_ascii=False, indent=2)


def recusa_da_trava(caminho, frases, listar_pc=listar_no_pc):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            inv = json.load(arquivo)
        cenas, mais_recente, desde = {int(c): v for c, v in inv["cenas"].items()}, inv["pc_mais_recente"], inv["desde"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return f"sem inventário das gravações em {caminho}: {COMO}"
    sem = sorted({f["cena"] for f in frases if not cenas.get(f["cena"])})
    if sem:
        return f"o inventário {caminho} não cobre a cena {sem[0]} deste roteiro: {COMO}"
    try:
        agora = listar_pc(desde)
    except ErroDeInventario as erro:
        return f"{erro}; sem ver o PC não dá para saber se o inventário está em dia: passe --sem-inventario"
    if agora and agora[-1] > (mais_recente or ""):
        return f"o PC tem a sessão {agora[-1]}, mais nova que o inventário ({mais_recente}): {COMO}"
    return None
