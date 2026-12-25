import argparse
import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

LEITURA = "texto-na-tela.json"
VARIAVEL = "VIDEO_NOMES_NA_TELA"
PADRAO = "~/.config/video/nomes-na-tela.json"
LER = Path(__file__).with_name("ler.py")
PARECIDOS = str.maketrans({"1": "i", "l": "i", "|": "i", "!": "i", "0": "o"})
FOLGA_S = 1.0
LIMITE_S = 2 * 3600


class SemLeitura(Exception):
    pass


def configuracao():
    caminho = Path(os.environ.get(VARIAVEL) or PADRAO).expanduser()
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        nomes, python = [n for n in dados["nomes"] if simples(n)], dados.get("python") or sys.executable
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        raise SemLeitura(f"sem a lista de nomes ({type(erro).__name__}); ela fica em {PADRAO} ou no caminho de {VARIAVEL}, fora do repositório: {{\"nomes\": [...], \"python\": \"o Python com rapidocr\"}}") from None
    if not nomes:
        raise SemLeitura(f"a lista de nomes está vazia; ela fica em {PADRAO} ou no caminho de {VARIAVEL}")
    return nomes, python


def simples(texto):
    trocado = unicodedata.normalize("NFKD", texto.lower().translate(PARECIDOS))
    return "".join(c for c in trocado if c.isalnum())


def motivo(erro):
    if isinstance(erro, SemLeitura):
        return str(erro)
    return " ".join(filter(None, (type(erro).__name__, getattr(erro, "strerror", None))))


def carimbo(video):
    visto = Path(video).stat()
    return [visto.st_size, visto.st_mtime_ns]


def linhas_lidas(video, leitura):
    try:
        guardado = json.loads(Path(leitura).read_text(encoding="utf-8"))
        if guardado["video"] != carimbo(video):
            return None
        return [{"texto": str(a["texto"]), "caixa": [int(v) for v in a["caixa"]], "de": float(a["de"]), "ate": float(a["ate"])} for a in guardado["linhas"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _rodar_leitor(video, tmp, python):
    cmd = [python, str(LER), str(video), str(tmp)]
    try:
        feito = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, umask=0o077, timeout=LIMITE_S)
    except subprocess.TimeoutExpired:
        raise SemLeitura(f"a leitura de {Path(video).name} passou de {LIMITE_S // 60} minutos e foi parada") from None
    except OSError as erro:
        raise SemLeitura(f"o Python do leitor, apontado na lista de nomes, não abre ({motivo(erro)})") from None
    if feito.returncode:
        ultima = (feito.stderr.strip().splitlines() or ["sem mensagem"])[-1]
        if "/" in ultima or "\\" in ultima:
            ultima = "o leitor falhou com um erro que tem caminho de arquivo; não o mostro porque o caminho pode ter o nome"
        raise SemLeitura(f"não li a tela de {Path(video).name}: {ultima}")


def ler_gravacao(video, destino, python):
    destino = Path(destino)
    if linhas_lidas(video, destino) is not None:
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp, visto = destino.with_suffix(".tmp"), carimbo(video)
    try:
        _rodar_leitor(video, tmp, python)
        tmp.write_text(json.dumps({"video": visto, "linhas": json.loads(tmp.read_text(encoding="utf-8"))}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(destino)
    finally:
        tmp.unlink(missing_ok=True)
    if linhas_lidas(video, destino) is None:
        raise SemLeitura(f"a leitura de {Path(video).name} não serve: a gravação mudou durante a leitura ou o formato saiu errado")
    return True


def onde_aparece(linhas, nomes):
    alvos = [simples(n) for n in nomes]
    return [linha for linha in linhas if any(a in simples(linha["texto"]) for a in alvos)]


def coberto(caixa, tampas):
    return any(t[0] <= caixa[0] and t[1] <= caixa[1] and caixa[2] <= t[2] and caixa[3] <= t[3] for t in tampas)


def usa_o_mapa_pronto(P, t):
    return P.telas[t["tela"]].get("zoom") == "dono" and bool(P.cenas[t["cena"]].get("mapa")) and not t["sem_mapa_pronto"]


def descrever(linha):
    return f"{linha['de']:.0f} a {linha['ate']:.0f} s, caixa {linha['caixa']}"


def tampas_do_trecho(P, t, video):
    from scripts.video.montar.geo import geo_do, pintar_de

    tampas = pintar_de(P, video)
    if not tampas or P.telas[t["tela"]].get("zoom") != "dono":
        return [], None
    return tampas, (geo_do(P, t) or {}).get("dono")


def cruza(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def descobertos(P, t, linhas, video):
    tampas, dono = tampas_do_trecho(P, t, video)
    return [linha for linha in linhas if linha["de"] < t["fim"] + FOLGA_S and t["inicio"] - FOLGA_S < linha["ate"]
            and (not coberto(linha["caixa"], tampas) or dono and cruza(linha["caixa"], dono))]


def achados_da_parte(P):
    nomes, _ = configuracao()
    achados, sem, lidas = [], set(), {}
    for t in P.trechos:
        fonte = P.fontes[t["fonte"]]
        if usa_o_mapa_pronto(P, t):
            continue
        if fonte.nome not in lidas:
            linhas = linhas_lidas(fonte.video, fonte.pasta / LEITURA)
            lidas[fonte.nome] = None if linhas is None else onde_aparece(linhas, nomes)
        if lidas[fonte.nome] is None:
            sem.add(fonte.nome)
            continue
        achados += [f"trecho {t['i'] + 1}: o nome aparece sem cobertura em {fonte.nome}, {descrever(a)}" for a in descobertos(P, t, lidas[fonte.nome], fonte.video)]
    if sem:
        achados.append(f"gravações com a tela ainda não lida, ou trocadas depois da leitura: {len(sem)} ({', '.join(sorted(sem))}); rode nome-na-tela com a gravação e --pasta")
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
            achadas = onde_aparece(linhas_lidas(f.video, f.pasta / LEITURA), nomes)
        except (SemLeitura, OSError, ValueError, TypeError) as erro:
            dizer(f"aviso: nome na tela não procurado em {f.nome}: {motivo(erro)}")
            continue
        for linha in achadas:
            dizer(f"aviso: o nome aparece em {f.nome}, {descrever(linha)}; não use o trecho, ou cubra: o pintar só cobre em tela de zoom dono")


def main(argv):
    p = argparse.ArgumentParser(prog="nome-na-tela", description="lê a tela de uma gravação uma vez e diz onde aparece um nome da lista local; só avisa. A leitura é pesada (mais ou menos a duração da gravação): rode pela fila, com scripts/crew.py pesado")
    p.add_argument("videos", nargs="+")
    p.add_argument("--pasta", required=True, help="onde guardar a leitura; a pasta de trabalho/fontes da montagem serve")
    args = p.parse_args(argv)
    try:
        nomes, python = configuracao()
        for video in args.videos:
            leitura = Path(args.pasta) / Path(video).stem.replace(" ", "_") / LEITURA
            ler_gravacao(video, leitura, python)
            achadas = onde_aparece(linhas_lidas(video, leitura), nomes)
            sys.stdout.write("".join(f"{Path(video).name}: {descrever(a)}\n" for a in achadas) or f"{Path(video).name}: nenhum nome da lista\n")
    except (SemLeitura, OSError, ValueError, TypeError) as erro:
        sys.stderr.write(f"nome-na-tela: {motivo(erro)}\n")
        return 2
    return 0
