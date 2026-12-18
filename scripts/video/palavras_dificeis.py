import argparse
import json
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher

from scripts.freios import saida_utf8
from scripts.video import rascunho_notas, voz
from scripts.video.voz_texto import Achado, palavras

LIMITE_DE_ERROS = 2
ACERTO_MINIMO = 0.6
TAXA_MINIMA_DE_ERRO = 0.2
GRAVACAO_MINIMA = 3
LETRAS_MINIMAS = 3
HOMOFONAS = (
    {"wait", "weight"}, {"way", "weigh", "whey"}, {"there", "their", "they're"}, {"to", "too", "two"}, {"for", "four", "fore"},
    {"write", "right", "rite"}, {"know", "no"}, {"new", "knew"}, {"see", "sea"}, {"by", "buy", "bye"}, {"here", "hear"},
    {"one", "won"}, {"would", "wood"}, {"which", "witch"}, {"whole", "hole"}, {"role", "roll"}, {"site", "sight", "cite"},
    {"its", "it's"}, {"your", "you're"}, {"scene", "seen"}, {"peace", "piece"}, {"plain", "plane"},
    {"main", "mane"}, {"made", "maid"}, {"sale", "sail"}, {"week", "weak"}, {"read", "red"}, {"son", "sun"}, {"hour", "our"},
)
OUVIDO = re.compile(r"Heard as (.+?) (\d+) of (\d+) times")
REGRA = "palavra-que-erro-tem-dica"
USO = """Lista as palavras que o dono erra e confere se o mapa de fala dá a dica de cada uma.

Fontes: as tentativas do treino (--tentativas, jsonl; estados clara, fraca, trocada, faltou), as contagens "Heard as X n of m times" das dicas
(--dicas, o dados.json do treino), e gravações (--gravacao ESPERADO OUVIDO: o texto que ele devia dizer e o que foi dito, em texto, JSON ou áudio;
áudio vai ao Whisper, carregado só então, sob systemd-run com teto de 4 GB, nice 19 e 2 threads).
Antes de contar, o treino ignora a frase inteira "faltou" (ele a pulou), a sequência de "faltou" no fim da tomada e a troca por homófono (wait/weight).
Palavra difícil (valores de partida): trocada ou faltou em 2 tentativas ou mais e em pelo menos 20% delas (para "the" e "and" não entrarem
por um fim de tomada cortado), ou menos de 60% de acerto em 3 vezes ou mais na gravação.
Com --mapa, toda palavra da lista dita num ponto do mapa de fala precisa de um item em "en.say" desse ponto com "respell" e "saida_segura".
Sai com 0 sem acusação e com 1 quando há alguma."""


def forma(texto):
    return re.sub(r"[^a-z']", "", texto.lower().replace("’", "'"))


def _item():
    return {"treino": 0, "erros_treino": 0, "gravacao": 0, "erros_gravacao": 0, "ditos": []}


def _dito(item, texto):
    if texto and texto not in item["ditos"]:
        item["ditos"].append(texto)


def ler_tentativas(caminhos):
    linhas = []
    for caminho in caminhos:
        with open(caminho, encoding="utf-8") as arquivo:
            linhas += [json.loads(linha) for linha in arquivo if linha.strip()]
    return linhas


def homofonas(a, b):
    return any({forma(a), forma(b)} <= grupo for grupo in HOMOFONAS)


def _sem_pulos(palavras_da_tomada):
    fim = len(palavras_da_tomada)
    while fim and palavras_da_tomada[fim - 1]["estado"] == "faltou":
        fim -= 1
    por_frase = defaultdict(list)
    for palavra in palavras_da_tomada[:fim]:
        por_frase[palavra.get("frase")].append(palavra)
    return [p for grupo in por_frase.values() if not all(p["estado"] == "faltou" for p in grupo) for p in grupo]


def _erro(palavra):
    if palavra["estado"] == "trocada":
        return not homofonas(palavra["t"], palavra.get("dito") or "")
    return palavra["estado"] == "faltou"


def contar_tentativas(tentativas, contagem):
    for tentativa in tentativas:
        for palavra in _sem_pulos(tentativa.get("palavras", [])):
            item = contagem[forma(palavra["t"])]
            item["treino"] += 1
            if _erro(palavra):
                item["erros_treino"] += 1
                _dito(item, palavra.get("dito") if palavra["estado"] == "trocada" else "")
    return contagem


def _com_dicas(dados):
    if isinstance(dados, dict):
        if "word" in dados and "tip" in dados:
            yield dados
        for valor in dados.values():
            yield from _com_dicas(valor)
    elif isinstance(dados, list):
        for valor in dados:
            yield from _com_dicas(valor)


def contar_dicas(dados, contagem):
    vistas = set()
    for dica in _com_dicas(dados):
        achado = OUVIDO.search(dica["tip"])
        if achado and (forma(dica["word"]), achado.group(0)) not in vistas:
            vistas.add((forma(dica["word"]), achado.group(0)))
            item = contagem[forma(dica["word"])]
            item["gravacao"] += int(achado.group(3))
            item["erros_gravacao"] += int(achado.group(2))
            _dito(item, achado.group(1))
    return contagem


def contar_gravacao(esperado, ouvido, contagem):
    previstas, ditas = palavras(esperado), palavras(ouvido)
    for operacao, a, b, c, d in SequenceMatcher(None, previstas, ditas, autojunk=False).get_opcodes():
        for posicao in range(a, b):
            item = contagem[forma(previstas[posicao])]
            item["gravacao"] += 1
            if operacao != "equal":
                item["erros_gravacao"] += 1
                _dito(item, ditas[c + posicao - a] if operacao == "replace" and b - a == d - c else "")
    return contagem


def nova_contagem():
    return defaultdict(_item)


def _acerto(item):
    return 1 - item["erros_gravacao"] / item["gravacao"] if item["gravacao"] else None


def motivos(item):
    achados = []
    if item["erros_treino"] >= LIMITE_DE_ERROS and item["erros_treino"] / item["treino"] >= TAXA_MINIMA_DE_ERRO:
        achados.append(f"trocada ou faltou em {item['erros_treino']} de {item['treino']} tentativas do treino")
    acerto = _acerto(item)
    if item["gravacao"] >= GRAVACAO_MINIMA and acerto < ACERTO_MINIMO:
        achados.append(f"{acerto:.0%} de acerto em {item['gravacao']} vezes na gravação")
    return achados


def lista(contagem):
    saida = [
        {"palavra": palavra, "motivos": motivos(item), "ditos": item["ditos"], **item}
        for palavra, item in contagem.items()
        if len(palavra) >= LETRAS_MINIMAS and motivos(item)
    ]
    return sorted(saida, key=lambda i: (-(i["erros_treino"] + i["erros_gravacao"]), i["palavra"]))


def _dicas_do_ponto(ponto):
    cobertas = set()
    for termo in (ponto.get("en") or {}).get("say") or []:
        if isinstance(termo, dict) and termo.get("respell") and str(termo.get("saida_segura") or "").strip():
            cobertas |= {forma(p) for p in str(termo.get("word") or "").split()}
    return cobertas


def conferir_mapa(mapa, dificeis):
    achados = []
    for onde, ponto in voz.pontos_do_mapa(mapa):
        ditas = {forma(p) for frase in voz.frases_do_ponto(ponto) for p in palavras(frase)}
        cobertas = _dicas_do_ponto(ponto)
        for item in dificeis:
            if item["palavra"] in ditas and item["palavra"] not in cobertas:
                achados.append(Achado(onde, REGRA, f"'{item['palavra']}' ({'; '.join(item['motivos'])}) não tem item em en.say com respell e saida_segura"))
    return achados


def _ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def montar(argumentos):
    contagem = contar_tentativas(ler_tentativas(argumentos.tentativas), nova_contagem())
    for caminho in argumentos.dicas:
        contagem = contar_dicas(_ler_json(caminho), contagem)
    for esperado, ouvido in argumentos.gravacao:
        contagem = contar_gravacao(rascunho_notas.ler_texto(esperado), rascunho_notas.ler_texto(ouvido), contagem)
    return lista(contagem)


def relatorio(dificeis, achados):
    linhas = [f"{len(dificeis)} palavras difíceis"]
    linhas += [f"  {i['palavra']}: {'; '.join(i['motivos'])}" + (f"; ouvido como {', '.join(i['ditos'])}" if i["ditos"] else "") for i in dificeis]
    linhas.append(f"ACUSAÇÕES: {len(achados)}")
    return linhas + [f"  {a.onde}: [{a.regra}] {a.detalhe}" for a in achados]


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="palavras_dificeis", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("--tentativas", action="append", default=[], help="tentativas.jsonl do treino (repetível)")
    analisador.add_argument("--dicas", action="append", default=[], help="dados.json do treino, com as dicas e o 'Heard as' (repetível)")
    analisador.add_argument("--gravacao", action="append", nargs=2, default=[], metavar=("ESPERADO", "OUVIDO"), help="texto esperado e o que foi dito (repetível)")
    analisador.add_argument("--mapa", help="mapa_fala.json da parte, conferido contra a lista")
    analisador.add_argument("--saida", help="grava a lista em JSON")
    argumentos = analisador.parse_args(argv)
    try:
        dificeis = montar(argumentos)
    except (OSError, ValueError, rascunho_notas.ErroDeNotas) as erro:
        sys.stderr.write(f"palavras_dificeis: {erro}\n")
        return 2
    if argumentos.saida:
        with open(argumentos.saida, "w", encoding="utf-8") as arquivo:
            json.dump({"palavras": dificeis}, arquivo, ensure_ascii=False, indent=1)
    achados = conferir_mapa(_ler_json(argumentos.mapa), dificeis) if argumentos.mapa else []
    sys.stdout.write("\n".join(relatorio(dificeis, achados)) + "\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
