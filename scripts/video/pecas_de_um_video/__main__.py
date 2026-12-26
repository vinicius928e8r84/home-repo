import argparse
import json
import sys
from pathlib import Path

from scripts.video.montar.base import ErroDeMontagem, dizer
from scripts.video.pecas_de_um_video import escolher, falado, legenda, quadro, render, sincronia, textos
from scripts.video.pecas_de_um_video.falado import ErroDePecas

EXIGIDOS = ("titulo", "resumo", "autor", "licenca", "endereco")
AJUDA = """Um vídeo longo vira de 3 a 5 cortes verticais com legenda e os textos de 6 redes. Nada é publicado.

Na primeira vez o comando escreve escolha.json na pasta de saída. Corrija nele o início, o fim, o título ou o resumo e rode de novo o mesmo comando:
a sua escolha é respeitada, e um trecho que quebra uma regra é recusado com o motivo."""


def _gravar(caminho, dados):
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ler_ficha(caminho):
    ficha = json.loads(Path(caminho).read_text(encoding="utf-8"))
    faltam = [c for c in EXIGIDOS if not str(ficha.get(c, "")).strip()]
    if faltam:
        raise ErroDePecas(f"{caminho}: falta preencher {', '.join(faltam)}")
    return {"idioma": "en", "hashtags": [], "link": ficha["endereco"], **ficha}


def _palavras(args, ficha):
    guardada = args.saida / "transcricao.json"
    origem = args.transcricao or (guardada if guardada.is_file() else None)
    palavras = falado.ler(origem) if origem else falado.ouvir(args.video, ficha["idioma"])
    guardada.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in palavras) + "\n]\n", encoding="utf-8")
    return palavras


def nova_escolha(fs, idioma, quantos):
    postos, reservas = escolher.escolher(fs, idioma, quantos)
    cortes = []
    for k, c in enumerate(postos, 1):
        cortes.append({
            "nome": f"corte-{k}", "inicio": c["inicio"], "fim": c["fim"], "titulo": textos.encurtar(c["abre"], 80), "resumo": textos.encurtar(c["fecha"], 180),
            "hashtags": [], "destaques": [], "centro": None, "textos_revisados": False,
            "nota": c["nota"], "motivos": c["motivos"], "abre": c["abre"], "fecha": c["fecha"],
        })
    return {"cortes": cortes, "reservas": reservas}


def _escolha(args, fs, ficha):
    arquivo = args.saida / "escolha.json"
    if args.escolha:
        dados = json.loads(args.escolha.read_text(encoding="utf-8"))
    elif arquivo.is_file() and not args.escolher_de_novo:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    else:
        dados = nova_escolha(fs, ficha["idioma"], args.quantos)
    minimo, maximo = escolher.REGRAS["cortes_minimo"], escolher.REGRAS["cortes_maximo"]
    if not minimo <= len(dados["cortes"]) <= maximo:
        raise ErroDePecas(f"escolha.json tem {len(dados['cortes'])} cortes; precisa ter de {minimo} a {maximo}")
    return dados


def planejar(dados, fs, idioma):
    achados, janelas = [], []
    for c in dados["cortes"]:
        i, j, ruins = escolher.encaixar(fs, c, idioma)
        achados += [f"{c['nome']}: {r}" for r in ruins]
        if j < i:
            continue
        c.update({"inicio": round(fs[i]["inicio"], 2), "fim": round(fs[j]["fim"], 2), "abre": fs[i]["texto"], "fecha": fs[j]["texto"]})
        janelas.append((escolher.janela(fs, i, j), [p for f in fs[i:j + 1] for p in f["palavras"]]))
    ordem = sorted(dados["cortes"], key=lambda c: c["inicio"])
    achados += [f"{a['nome']} e {b['nome']} repetem o mesmo pedaço" for a, b in zip(ordem, ordem[1:]) if b["inicio"] < a["fim"]]
    if achados:
        raise ErroDePecas("a escolha quebra as regras:\n- " + "\n- ".join(achados))
    return janelas


def cortar(args, dados, janelas):
    sonda = quadro.sondar(args.video)
    kbps = render.taxa(sum(b - a for (a, b), _ in janelas), args.teto_mb)
    relatorio, prontos = [], []
    for c, ((inicio, fim), palavras) in zip(dados["cortes"], janelas):
        achados = quadro.rostos(args.video, inicio, fim, sonda) if c.get("centro") is None else None
        lugar = quadro.enquadrar(achados, sonda, c.get("centro"))
        ass, _ = legenda.montar(palavras, inicio, fim, c.get("destaques", []))
        destino = args.saida / "cortes" / f"{c['nome']}.mp4"
        destino.parent.mkdir(parents=True, exist_ok=True)
        caixa_do_corte = quadro.recorte(sonda["largura"], sonda["altura"], lugar["centro"])
        render.gravar(args.video, destino, {"janela": (inicio, fim), "caixa": caixa_do_corte, "ass": ass, "kbps": kbps})
        medida, ruins = render.conferir(destino, escolher.REGRAS)
        caixa = render.lugar_da_legenda(ass, fim - inicio)
        parte = sincronia.fala_no_silencio(palavras, sincronia.silencios(args.video, inicio, fim))
        ruins += render.fora_da_area(caixa) + sincronia.problemas(parte)
        if lugar["fora"]:
            ruins.append(f"rosto cortado em {lugar['fora']} de {lugar['rostos']} segundos medidos")
        relatorio.append({"corte": c["nome"], **medida, "legenda_px": caixa, "legenda_no_silencio": parte, "enquadramento": lugar, "problemas": ruins})
        prontos.append((destino, medida["duracao_s"]))
        dizer(f"{c['nome']}: {medida['duracao_s']} s, {medida['mb']} MB, {medida['som_lufs']} LUFS, {lugar['modo']}" + "".join(f"\n  ATENÇÃO: {r}" for r in ruins), flush=True)
    render.folha(prontos, args.saida / "folha.jpg")
    return relatorio


def rodar(args):
    args.saida.mkdir(parents=True, exist_ok=True)
    ficha = ler_ficha(args.ficha)
    fs = escolher.frases(_palavras(args, ficha))
    dados = _escolha(args, fs, ficha)
    janelas = planejar(dados, fs, ficha["idioma"])
    _gravar(args.saida / "escolha.json", dados)
    _, ruins = textos.escrever(ficha, dados["cortes"], args.saida / "textos")
    for r in ruins:
        dizer(f"ATENÇÃO: {r}")
    sem_revisao = [c["nome"] for c in dados["cortes"] if not c.get("textos_revisados")]
    if sem_revisao:
        dizer(f"título e resumo ainda são a fala crua em {', '.join(sem_revisao)}: melhore em escolha.json e rode de novo com --so-textos")
    if args.so_textos:
        return 1 if ruins else 0
    relatorio = cortar(args, dados, janelas)
    _gravar(args.saida / "conferencia.json", {"cortes": relatorio, "textos": ruins})
    return 1 if ruins or any(c["problemas"] for c in relatorio) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.video.pecas_de_um_video", description=AJUDA, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="o vídeo longo")
    parser.add_argument("--ficha", type=Path, required=True, help="título, resumo, autor, licença, endereço e hashtags do vídeo (.json)")
    parser.add_argument("--saida", type=Path, required=True, help="a pasta onde tudo é escrito")
    parser.add_argument("--transcricao", type=Path, help="a fala com tempos (.srt, .vtt ou .json); sem ela, o Whisper pequeno ouve o vídeo")
    parser.add_argument("--escolha", type=Path, help="usa os trechos deste arquivo")
    parser.add_argument("--quantos", type=int, default=4, help="de 3 a 5 cortes (padrão 4)")
    parser.add_argument("--escolher-de-novo", action="store_true", help="joga fora o escolha.json da pasta e escolhe outra vez")
    parser.add_argument("--so-textos", action="store_true", help="refaz só os textos, sem gravar vídeo")
    parser.add_argument("--teto-mb", type=float, default=60, help="tamanho máximo dos cortes somados (padrão 60)")
    args = parser.parse_args(argv)
    try:
        return rodar(args)
    except (ErroDePecas, ErroDeMontagem, OSError, ValueError) as erro:
        sys.stderr.write(f"parei: {erro}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
