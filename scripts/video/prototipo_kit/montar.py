from __future__ import annotations

import argparse
import difflib
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from PIL import Image

from scripts import pessoal
from scripts.video.prototipo_kit import divisao, marcas
from scripts.video.prototipo_kit.termos import forma, termos

AQUI = Path(__file__).resolve().parent
TREINO = Path.home() / "video-dados/treino-v2"
MAPA = Path("/tmp/protos-web/mapas-todas/record")
TELA = (1920, 1080)
FUNDO_DO_MAPA = "#0c0c0c"
SAIDA = Path("/tmp/protos-web/kit-bloco-d")
QUADROS = Path.home() / "video-dados/mapas-estilo-astra/p2/quadros"
VOZ_DO_KIT = Path.home() / "video-dados/kit-voz"
FONTES = ("fraunces-latin-wght-normal.woff2", "inter-latin-wght-normal.woff2", "jetbrains-mono-latin-wght-normal.woff2")
PALAVRAS_POR_LINHA = 5
FOLGA_S = {"longa": 0.6, "curta": 0.3, None: 0.3}
TERMOS_MAX = 3
MAPA_COMPLETO = {"tudo": "1", "foco": "1"}
COBRIR = {"min": 3, "max": 6, "letras": 48}


class KitInvalido(ValueError):
    pass


def formas(texto: str) -> list[str]:
    return [f for f in (forma(p) for p in texto.split()) if f]


def diferencas(treino: str, kit: str) -> list[dict]:
    a, b = formas(treino), formas(kit)
    saida = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            saida.append({"treino": " ".join(a[i1:i2]), "kit": " ".join(b[j1:j2])})
    return saida


def frase_do_kit(frase: dict, modelo: dict) -> dict:
    linhas = [marcas.linha(texto) for texto in frase["linhas"]]
    for texto, itens in zip(frase["linhas"], linhas):
        if len(marcas.palavras(itens)) > PALAVRAS_POR_LINHA:
            raise KitInvalido(f"{frase['id']}: a linha {texto!r} passa de {PALAVRAS_POR_LINHA} palavras")
    letras = [sum(len(forma(p)) for p in marcas.palavras(itens)) for itens in linhas]
    ultima = [i.get("pausa") for i in linhas[-1] if "pausa" in i]
    segundos = [round(modelo["duracao"] * n / sum(letras), 2) for n in letras]
    segundos[-1] = round(segundos[-1] + FOLGA_S[ultima[-1] if ultima else None], 2)
    return {
        "id": frase["id"],
        "linhas": linhas,
        "cortes": divisao.cortes(frase["linhas"]),
        "segundos": segundos,
        "difere": diferencas(modelo["texto"], marcas.simples(frase["linhas"])),
    }


def modelo_do_kit(ponto: dict, ritmo: float) -> dict:
    for campo in ("titulo", "ideia"):
        if not ponto.get(campo):
            raise KitInvalido(f"{ponto['id']}: ponto com o texto do kit precisa de {campo}")
    textos = [(f["id"], marcas.simples(f["linhas"])) for f in ponto["frases"]]
    frases = [{"id": i, "texto": t, "duracao": round(len(t.split()) * ritmo, 2)} for i, t in textos]
    return {"id": ponto["id"], "titulo": ponto["titulo"], "ideia": ponto["ideia"], "frases": frases}


def ponto_do_kit(ponto: dict, modelo: dict) -> dict:
    ids = [f["id"] for f in modelo["frases"]]
    if [f["id"] for f in ponto["frases"]] != ids:
        raise KitInvalido(f"{ponto['id']}: as frases do kit não são as do treino ({', '.join(ids)})")
    texto = " ".join(formas(" ".join(f["texto"] for f in modelo["frases"])))
    for ancora in ponto["ancoras"]:
        if ponto.get("texto_do_kit"):
            fora = [f for f in formas(ancora) if f not in texto.split()]
            if fora:
                raise KitInvalido(f"{ponto['id']}: a deixa {ancora!r} tem palavra que não está na fala ({', '.join(fora)})")
        elif f" {' '.join(formas(ancora))} " not in f" {texto} ":
            raise KitInvalido(f"{ponto['id']}: a âncora {ancora!r} não está no texto do treino")
    frases = [frase_do_kit(f, m) for f, m in zip(ponto["frases"], modelo["frases"])]
    saida = {k: v for k, v in ponto.items() if k != "frases"}
    saida.update(
        titulo=ponto.get("titulo") or modelo["titulo"],
        ideia=ponto.get("ideia") or modelo["ideia"],
        instrucao=modelo.get("instrucao") or "",
        reserva=modelo.get("reserva") or "",
        frases=frases,
        segundos=round(sum(s for f in frases for s in f["segundos"]), 1),
    )
    return saida


def caixa(camada: Image.Image, onde: str) -> list[int]:
    borda = camada.getchannel("A").getbbox()
    if borda is None:
        raise KitInvalido(f"{onde}: a camada do mapa está vazia")
    escala = TELA[0] / camada.width
    x, y, ate_x, ate_y = (round(v * escala) for v in borda)
    return [x, y, ate_x - x, ate_y - y]


def imagem_do_mapa(camadas: list[Image.Image]) -> bytes:
    quadro = Image.new("RGBA", camadas[0].size, FUNDO_DO_MAPA)
    for camada in camadas:
        quadro.alpha_composite(camada)
    saida = io.BytesIO()
    quadro.convert("RGB").resize(TELA).save(saida, "PNG")
    return saida.getvalue()


def pecas_do_mapa(pasta: Path) -> dict[int, dict]:
    achadas = {}
    for pagina in sorted(pasta.glob("p*-c*.html")):
        achado = re.search(r"^const CENA = (\{.*\});$", pagina.read_text("utf-8"), re.MULTILINE)
        if not achado:
            raise KitInvalido(f"{pagina}: sem os passos da cena do mapa")
        dados = json.loads(achado.group(1))
        passos = dados["passos"]
        camadas = [Image.open(pasta / p["arquivo"]).convert("RGBA") for p in passos]
        achadas[int(dados["chave"].rsplit("-c", 1)[1])] = {
            "pagina": pagina.name,
            "inicio": passos[0]["nome"],
            "largura": TELA[0],
            "altura": TELA[1],
            "pecas": [{"nome": p["nome"], "caixas": [caixa(c, p["arquivo"])]} for p, c in zip(passos[1:], camadas[1:])],
            "imagem": imagem_do_mapa(camadas),
        }
    return achadas


def deixas(pontos: list[dict]) -> dict[int, dict]:
    saida = {}
    linhas = [(n, itens) for n, ponto in enumerate(pontos, 1) for frase in ponto["frases"] for itens in frase["linhas"]]
    for n, itens in linhas:
        for item in (i for i in itens if "peca" in i):
            saida[item["peca"]] = {"ponto": n, "deixa": " ".join(marcas.palavras(itens))}
    return saida


def listar(ponto: str | list[str]) -> list[str]:
    return [ponto] if isinstance(ponto, str) else ponto


def cobrir_da_cena(cena: dict) -> list[dict]:
    itens = cena.get("cobrir", [])
    nome = f"cena {cena['cena']}"
    if not COBRIR["min"] <= len(itens) <= COBRIR["max"]:
        raise KitInvalido(f"{nome}: a lista do que cobrir na passada livre tem {len(itens)} itens; são de {COBRIR['min']} a {COBRIR['max']}")
    if len({i["id"] for i in itens}) != len(itens):
        raise KitInvalido(f"{nome}: há id repetido na lista do que cobrir")
    pontos = [p["id"] for p in cena["pontos"]]
    for item in itens:
        for ponto in listar(item["ponto"]):
            if ponto not in pontos:
                raise KitInvalido(f"{item['id']}: o ponto {ponto!r} não é desta cena")
        if not 0 < len(item["texto"]) <= COBRIR["letras"]:
            raise KitInvalido(f"{item['id']}: o texto tem {len(item['texto'])} letras; cabe na faixa com até {COBRIR['letras']}")
    sem = [p for p in pontos if p not in {q for i in itens for q in listar(i["ponto"])}]
    if sem:
        raise KitInvalido(f"{nome}: nenhum item do que cobrir vem de {', '.join(sem)}")
    return [{k: i[k] for k in ("id", "ponto", "texto")} for i in itens]


def cena_do_kit(cena: dict, modelo: dict, apoio: tuple[list[dict], dict], mapa: dict | None) -> dict:
    tentativas, extras = apoio
    proprios = {p["id"] for p in cena["pontos"] if p.get("texto_do_kit")}
    do_treino = [p for p in modelo["pontos"] if p["id"] not in proprios]
    ids = [p["id"] for p in do_treino]
    if [p["id"] for p in cena["pontos"] if p["id"] not in proprios] != ids:
        raise KitInvalido(f"cena {cena['cena']}: os pontos do kit não são os do treino ({', '.join(ids)})")
    falas = [f for p in do_treino for f in p["frases"]]
    falas = falas or [f for p in modelo["pontos"] for f in p["frases"]]
    ritmo = sum(f["duracao"] for f in falas) / sum(len(f["texto"].split()) for f in falas)
    modelos = {p["id"]: p for p in do_treino}
    pares = [(p, modelos.get(p["id"]) or modelo_do_kit(p, ritmo)) for p in cena["pontos"]]
    pontos = [ponto_do_kit(p, m) for p, m in pares]
    frases = [f for _, m in pares for f in m["frases"]]
    palavras = sum(len(f["texto"].split()) for f in frases)
    segundos = sum(f["duracao"] for f in frases)
    saida = {k: v for k, v in cena.items() if k not in ("pontos", "termos_do_kit")}
    saida.update(
        titulo=cena.get("titulo") or modelo["titulo"],
        tela=cena.get("tela") or modelo["tela"],
        pontos=pontos,
        cobrir=cobrir_da_cena(cena),
        termos=termos({**modelo, "pontos": do_treino}, tentativas, extras, TERMOS_MAX - len(cena.get("termos_do_kit", []))) + cena.get("termos_do_kit", []),
        palavras=palavras,
        segundos=round(segundos, 1),
        ppm_modelo=round(palavras / segundos * 60),
        primeira=frases[0]["id"],
    )
    if cena["figura"] == "mapa":
        if mapa is None:
            raise KitInvalido(f"cena {cena['cena']}: não há página do mapa desta cena")
        entra = deixas(pontos)
        saida["mapa"] = {
            "imagem": f"mapa/cena-{cena['cena']}.png",
            "pagina": mapa["pagina"],
            "inicio": mapa["inicio"],
            "largura": mapa["largura"],
            "altura": mapa["altura"],
            "pecas": [{"nome": p["nome"], "caixas": p["caixas"], **entra.get(n, {})} for n, p in enumerate(mapa["pecas"], 1)],
        }
    return saida


def link_do_mapa(url: str) -> str:
    if not url:
        return url
    partes = urlsplit(url)
    consulta = {**dict(parse_qsl(partes.query, keep_blank_values=True)), **MAPA_COMPLETO}
    return urlunsplit(partes._replace(query=urlencode(consulta)))


def ler_kit(caminho: Path) -> dict:
    host = pessoal.dado("host", "{host}")
    base = json.loads(caminho.read_text("utf-8").replace("{host}", host))
    base["cenas"] = [json.loads((caminho.parent / c).read_text("utf-8")) if isinstance(c, str) else c for c in base["cenas"]]
    return base


def kit(base: dict, treino: dict, tentativas: list[dict], mapas: dict[int, dict]) -> dict:
    modelos = {c["cena"]: c for c in treino["cenas"]}
    saida = {k: v for k, v in base.items() if k not in ("cenas", "classes", "dicas")}
    saida["voz"] = treino.get("voz", "")
    saida["mapas"] = link_do_mapa(os.environ.get("KIT_MAPAS") or saida.get("mapas", ""))
    saida["classes"] = [{**c, "exemplo": marcas.linha(c["exemplo"])} for c in base["classes"]]
    saida["cenas"] = []
    for cena in base["cenas"]:
        if cena["cena"] not in modelos:
            raise KitInvalido(f"cena {cena['cena']}: não está no dados.json do treino")
        saida["cenas"].append(cena_do_kit(cena, modelos[cena["cena"]], (tentativas, base.get("dicas", {})), mapas.get(cena["cena"])))
    return saida


def ler_quadros(pasta: Path) -> dict[int, dict]:
    indice = pasta / "quadros.json"
    if not indice.is_file():
        return {}
    achados = {}
    for chave, cena in json.loads(indice.read_text("utf-8")).items():
        for quadro in cena["quadros"]:
            if not (pasta / quadro["arquivo"]).is_file():
                raise KitInvalido(f"cena {chave}: falta o quadro {quadro['arquivo']} em {pasta}")
        achados[int(chave)] = cena
    return achados


def juntar_quadros(pronto: dict, pasta: Path | None) -> None:
    achados = ler_quadros(pasta) if pasta else {}
    for cena in pronto["cenas"]:
        if cena["cena"] in achados:
            cena["quadros"] = achados.pop(cena["cena"])["quadros"]
    pronto["so_quadros"] = [{"cena": n, "titulo": c["nome"], "quadros": c["quadros"]} for n, c in sorted(achados.items())]


def copiar_quadros(pronto: dict, pasta: Path | None, saida: Path) -> None:
    for cena in [*pronto["cenas"], *pronto["so_quadros"]]:
        for quadro in cena.get("quadros", []):
            destino = saida / "quadros" / quadro["arquivo"]
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(pasta / quadro["arquivo"], destino)


def montar(saida: Path, treino: Path, mapas_e_quadros: tuple[Path, Path | None], base: Path) -> dict:
    mapa, quadros = mapas_e_quadros
    tentativas = [json.loads(linha) for linha in (treino / "tentativas.jsonl").read_text("utf-8").splitlines() if linha.strip()]
    mapas = pecas_do_mapa(mapa)
    base_do_kit = ler_kit(base)
    if "{host}" in json.dumps(base_do_kit):
        raise KitInvalido(f'falta "host" em {pessoal.pasta() / "config.json"}: o endereço desta máquina na rede privada')
    pronto = kit(base_do_kit, json.loads((treino / "dados.json").read_text("utf-8")), tentativas, mapas)
    juntar_quadros(pronto, quadros)
    for pasta in ("fontes", "voz", "mapa", "quadros"):
        (saida / pasta).mkdir(parents=True, exist_ok=True)
    for arquivo in (AQUI / "web").iterdir():
        shutil.copyfile(arquivo, saida / arquivo.name)
    for nome in FONTES:
        shutil.copyfile(treino / "fontes" / nome, saida / "fontes" / nome)
    for cena in pronto["cenas"]:
        for termo in cena["termos"]:
            origem = treino / termo["audio"]
            shutil.copyfile(origem if origem.exists() else VOZ_DO_KIT / Path(termo["audio"]).name, saida / termo["audio"])
        if "mapa" in cena:
            (saida / cena["mapa"]["imagem"]).write_bytes(mapas[cena["cena"]]["imagem"])
    copiar_quadros(pronto, quadros, saida)
    texto = json.dumps(pronto, ensure_ascii=False, separators=(",", ":"))
    (saida / "dados.js").write_text(f"window.KIT = {texto};\n", "utf-8")
    listas = [{k: c[k] for k in ("cena", "titulo", "cobrir")} for c in pronto["cenas"]]
    (saida / "cobrir.json").write_text(json.dumps({"bloco": pronto["bloco"], "cenas": listas}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return pronto


def main(args: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="python -m scripts.video.prototipo_kit.montar", description="Monta a página do kit de gravação do bloco D (protótipo descartável).")
    leitor.add_argument("--saida", type=Path, default=SAIDA)
    leitor.add_argument("--treino", type=Path, default=TREINO)
    leitor.add_argument("--mapa", type=Path, default=MAPA)
    leitor.add_argument("--kit", type=Path, default=AQUI / "bloco_d.json")
    leitor.add_argument("--quadros", type=Path, default=QUADROS, help="pasta de `render.py --quadros` do Astra; sem ela o kit mostra o mapa do tldraw")
    opcoes = leitor.parse_args(args)
    try:
        pronto = montar(opcoes.saida, opcoes.treino, (opcoes.mapa, opcoes.quadros), opcoes.kit)
    except (KitInvalido, marcas.MarcaInvalida, OSError) as erro:
        sys.stderr.write(f"kit não montado: {erro}\n")
        return 1
    for cena in pronto["cenas"]:
        nomes = ", ".join(t["palavra"] for t in cena["termos"])
        sys.stdout.write(f"cena {cena['cena']}: {len(cena['pontos'])} pontos, {cena['palavras']} palavras, termos: {nomes}\n")
    sys.stdout.write(f"kit em {opcoes.saida}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
