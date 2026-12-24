import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

LEITURA = "texto-na-tela.json"
VARIAVEL = "VIDEO_NOMES_NA_TELA"
PADRAO = "~/.config/video/nomes-na-tela.json"
LER = Path(__file__).with_name("ler.py")
PARECIDOS = str.maketrans({"1": "i", "l": "i", "|": "i", "!": "i", "0": "o", " ": None})


class SemLeitura(Exception):
    pass


def configuracao():
    caminho = Path(os.environ.get(VARIAVEL) or PADRAO).expanduser()
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        nomes, python = [n for n in dados["nomes"] if simples(n)], dados.get("python") or sys.executable
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        raise SemLeitura(f"sem a lista de nomes em {caminho} ({type(erro).__name__}); ela é {{\"nomes\": [...], \"python\": \"o Python com rapidocr\"}} e fica fora do repositório") from erro
    if not nomes:
        raise SemLeitura(f"a lista de nomes em {caminho} está vazia")
    return nomes, python


def simples(texto):
    return texto.lower().translate(PARECIDOS)


def ler_gravacao(video, destino, python):
    destino = Path(destino)
    if destino.is_file():
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    feito = subprocess.run([python, str(LER), str(video), str(tmp)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if feito.returncode:
        tmp.unlink(missing_ok=True)
        raise SemLeitura(f"não li a tela de {Path(video).name}: {(feito.stderr.strip().splitlines() or ['sem mensagem'])[-1]}")
    tmp.rename(destino)
    return True


def onde_aparece(leitura, nomes):
    linhas = json.loads(Path(leitura).read_text(encoding="utf-8"))
    alvos = [simples(n) for n in nomes]
    return [linha for linha in linhas if any(a in simples(linha["texto"]) for a in alvos)]


def coberto(caixa, tampas):
    return any(t[0] <= caixa[0] and t[1] <= caixa[1] and caixa[2] <= t[2] and caixa[3] <= t[3] for t in tampas)


def usa_o_mapa_pronto(P, t):
    return P.telas[t["tela"]].get("zoom") == "dono" and bool(P.cenas[t["cena"]].get("mapa")) and not t["sem_mapa_pronto"]


def descrever(linha):
    return f"{linha['de']:.0f} a {linha['ate']:.0f} s, caixa {linha['caixa']}"


def descobertos(P, t, fonte, nomes):
    from scripts.video.montar.geo import pintar_de

    tampas = pintar_de(P, fonte.video)
    return [linha for linha in onde_aparece(fonte.pasta / LEITURA, nomes)
            if linha["de"] < t["fim"] and t["inicio"] < linha["ate"] and not coberto(linha["caixa"], tampas)]


def achados_da_parte(P):
    nomes, _ = configuracao()
    achados, sem = [], set()
    for t in P.trechos:
        fonte = P.fontes[t["fonte"]]
        if usa_o_mapa_pronto(P, t):
            continue
        if not (fonte.pasta / LEITURA).is_file():
            sem.add(fonte.nome)
            continue
        achados += [f"trecho {t['i'] + 1}: o nome aparece sem cobertura em {fonte.nome}, {descrever(a)}" for a in descobertos(P, t, fonte, nomes)]
    if sem:
        achados.append(f"gravações com a tela ainda não lida: {len(sem)} ({', '.join(sorted(sem))}); rode nome-na-tela com a gravação e --pasta")
    return achados


def ler_as_que_chegaram(fontes, dizer):
    if not fontes:
        return
    try:
        nomes, python = configuracao()
    except SemLeitura as erro:
        dizer(f"aviso: nome na tela não procurado: {erro}")
        return
    for f in fontes:
        try:
            ler_gravacao(f.video, f.pasta / LEITURA, python)
            achadas = onde_aparece(f.pasta / LEITURA, nomes)
        except (SemLeitura, OSError, ValueError) as erro:
            dizer(f"aviso: nome na tela não procurado: {erro}")
            continue
        for linha in achadas:
            dizer(f"aviso: o nome aparece em {f.nome}, {descrever(linha)}; cubra com pintar ou não use o trecho")


def main(argv):
    p = argparse.ArgumentParser(prog="nome-na-tela", description="lê a tela de uma gravação uma vez e diz onde aparece um nome da lista local; só avisa")
    p.add_argument("videos", nargs="+")
    p.add_argument("--pasta", required=True, help="onde guardar a leitura; a pasta de trabalho/fontes da montagem serve")
    args = p.parse_args(argv)
    try:
        nomes, python = configuracao()
        for video in args.videos:
            leitura = Path(args.pasta) / Path(video).stem.replace(" ", "_") / LEITURA
            ler_gravacao(video, leitura, python)
            achadas = onde_aparece(leitura, nomes)
            sys.stdout.write("".join(f"{Path(video).name}: {descrever(a)}\n" for a in achadas) or f"{Path(video).name}: nenhum nome da lista\n")
    except (SemLeitura, OSError, ValueError) as erro:
        sys.stderr.write(f"nome-na-tela: {erro}\n")
        return 2
    return 0
