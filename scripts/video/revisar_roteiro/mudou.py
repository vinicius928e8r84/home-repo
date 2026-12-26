import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from scripts.video.revisar_roteiro import comparar, ler
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

PERGUNTAS = "## Perguntas que só você responde"
TABELA = "## Notas por cena"
ALEM = "## O que foi além das notas"
PERGUNTA = re.compile(r"^\d+\. \*\*(.+?)\*\*\s*(.*)$")
NUMEROS = re.compile(r"\s*\((\d[\d, ea]*)\)$")
FAIXA = re.compile(r"(\d+)(?: a (\d+))?")
CAMPOS_DA_PERGUNTA = {"id", "pergunta", "motivo", "mostra", "opcoes"}


def secao(texto, titulo):
    if titulo not in texto:
        raise ErroDeRoteiro(f"o mudou.md não tem a seção {titulo!r}")
    return texto.split(titulo, 1)[1].split("\n## ", 1)[0].strip().splitlines()


def numeros(texto):
    achou = NUMEROS.search(texto)
    if not achou:
        raise ErroDeRoteiro(f"a linha {texto!r} não diz o número da nota")
    faixas = [(int(a), int(b or a)) for a, b in FAIXA.findall(achou.group(1))]
    return [n for a, b in faixas for n in range(a, b + 1)], NUMEROS.sub("", texto)


def linhas_da_tabela(texto):
    tabela = [linha for linha in secao(texto, TABELA) if linha.startswith("|")][2:]
    feitas = []
    for linha in tabela:
        _, pedido, mudou = (c.strip() for c in linha.strip("|").split("|"))
        quais, pedido = numeros(pedido)
        feitas.append({"notas": quais, "pedido": pedido, "mudou": mudou})
    return feitas


def notas_vivas(estado):
    vivas = [n for n in estado["notas"].values() if not n.get("apagada")]
    return {i: {"n": i, "tipo": n["tipo"], "texto": n["texto"], "trecho": " ".join(p["texto"] for p in n["pedacos"])} for i, n in enumerate(vivas, 1)}


def conferir_numeros(tabela, notas):
    citadas = [n for linha in tabela for n in linha["notas"]]
    errados = set(citadas) ^ set(notas)
    if errados or len(citadas) != len(set(citadas)):
        raise ErroDeRoteiro(f"as notas da tabela não batem com as guardadas: {sorted(errados) or 'há nota repetida'}")


def cartoes(tabela, notas, onde, roteiro):
    conferir_numeros(tabela, notas)
    itens = {item["id"]: cena["id"] for cena in roteiro["cenas"] for parte in cena["partes"] for item in parte["itens"]}
    feitos = []
    for linha in tabela:
        lugar = onde.get(str(linha["notas"][0]))
        if not lugar or any(i not in itens for i in lugar["itens"]):
            raise ErroDeRoteiro(f"não sei onde está o trecho novo da nota {linha['notas'][0]}")
        feitos.append({**linha, "notas": [notas[n] for n in linha["notas"]], "itens": lugar["itens"], "resposta": lugar.get("resposta", ""),
                       "cena": lugar.get("cena") or itens[lugar["itens"][0]]})
    return feitos


def conferir_perguntas(texto, perguntas):
    quantas = sum(1 for linha in secao(texto, PERGUNTAS) if PERGUNTA.match(linha))
    if quantas != len(perguntas):
        raise ErroDeRoteiro(f"o mudou.md tem {quantas} perguntas e a página teria {len(perguntas)}")
    for pergunta in perguntas:
        recomendadas = [o for o in pergunta.get("opcoes", []) if o.get("recomendada")]
        if not pergunta.keys() >= CAMPOS_DA_PERGUNTA or len(recomendadas) != 1:
            raise ErroDeRoteiro(f"a pergunta {pergunta.get('pergunta')!r} precisa de id, motivo, mostra e de uma opção recomendada")
    return perguntas


def alem(texto):
    return [{"nivel": 2 if linha.startswith("  ") else 1, "texto": linha.strip().removeprefix("- ")} for linha in secao(texto, ALEM) if linha.strip()]


def montar(arquivos, anterior):
    texto = Path(arquivos["mudou"]).read_text(encoding="utf-8")
    ajuste = json.loads(Path(arquivos["ajuste"]).read_text(encoding="utf-8"))
    estado = json.loads(Path(arquivos["notas"]).read_text(encoding="utf-8"))
    roteiro = ler.ler(arquivos["roteiro"])
    comparar.comparar(roteiro, ler.ler(arquivos["antes"]))
    feitos = cartoes(linhas_da_tabela(texto), notas_vivas(estado), ajuste["onde"], roteiro)
    com_nota = {c["cena"] for c in feitos}
    return {**roteiro, "versao": ler.resumo_sha([roteiro["cenas"], feitos, ajuste["perguntas"]]), "perguntas": conferir_perguntas(texto, ajuste["perguntas"]),
            "cartoes": feitos, "alem": alem(texto), "anterior": anterior,
            "sem_nota": [c["id"] for c in roteiro["cenas"] if c["id"] not in com_nota and c["estado"] != "igual"]}


def main(argv=None):
    p = argparse.ArgumentParser(description="Monta a página que abre no que mudou por causa das notas do dono")
    for nome, ajuda in (("roteiro", "a versão nova"), ("antes", "a versão que recebeu as notas"), ("mudou", "o mudou.md da versão nova"),
                        ("notas", "o JSON do guarda-notas da versão anterior"), ("ajuste", "JSON com as perguntas e onde está cada trecho novo"),
                        ("pasta", "onde gravar os dados da página"), ("anterior", "link da versão anterior")):
        p.add_argument("--" + nome, required=True, help=ajuda)
    a = vars(p.parse_args(argv))
    try:
        dados = montar(a, a["anterior"])
    except (ErroDeRoteiro, OSError) as e:
        sys.stderr.write(f"{e}\n")
        return 1
    pasta = Path(a["pasta"])
    pasta.mkdir(parents=True, exist_ok=True)
    novo = pasta / "dados.novo"
    novo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    shutil.move(novo, pasta / "dados.json")
    sys.stdout.write(f"{len(dados['cartoes'])} trechos em {pasta / 'dados.json'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
