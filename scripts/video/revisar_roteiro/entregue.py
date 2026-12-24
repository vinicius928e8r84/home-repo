import json
import re
from pathlib import Path

from scripts.video.revisar.entrada import ErroDeRevisao
from scripts.video.revisar.feedback import BLOCO, arquivo_de_estado, caminho_exato
from scripts.video.revisar_roteiro import ler, uniao
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

ETIQUETA = "script-review"
INICIO = "# Notas do dono"
ENTRE_ASPAS = re.compile(r'"(?:[^"\\]|\\.)*"')


def pacote_do_texto(texto):
    inteiro = f"\n{texto or ''}"
    bloco = BLOCO.search(inteiro, max(inteiro.rfind("\n```json\n"), 0))
    try:
        pacote = json.loads(bloco.group(1)) if bloco else None
    except ValueError as erro:
        raise ErroDeRoteiro(f"o bloco json das notas não abre: {erro}") from erro
    if not isinstance(pacote, dict) or not isinstance(pacote.get("notas"), list) or not isinstance(pacote.get("aprovadas"), list):
        raise ErroDeRoteiro("o texto não tem o bloco json com notas e aprovadas que a página manda")
    if pacote.get("total") != len(pacote["notas"]):
        raise ErroDeRoteiro(f"chegaram {len(pacote['notas'])} notas de {pacote.get('total')}: o envio veio cortado")
    return pacote


def do_texto(texto):
    if BLOCO.search(texto):
        return [texto]
    return [json.loads(t) for t in ENTRE_ASPAS.findall(texto) if INICIO in t and "```json" in t] or [texto]


def do_lavish(pagina):
    caminho = arquivo_de_estado()
    try:
        estado = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError, ErroDeRevisao) as erro:
        raise ErroDeRoteiro(f"não li o estado do Lavish em {caminho}: {erro}") from erro
    achados = []
    for sessao in sorted(estado.get("sessions", {}).values(), key=lambda s: str(s.get("updated_at", ""))):
        if caminho_exato(sessao.get("file", "")) == caminho_exato(pagina):
            achados += [p["prompt"] for p in sessao.get("prompts", []) if p.get("tag") == ETIQUETA]
    if not achados:
        raise ErroDeRoteiro(f"o Lavish não tem notas enviadas da página {caminho_exato(pagina)}")
    return achados


def pacote_deste(texto, arquivo):
    pacote = pacote_do_texto(texto)
    if pacote.get("roteiro") != arquivo:
        raise ErroDeRoteiro(f"as notas são do roteiro {pacote.get('roteiro')}, não de {arquivo}")
    return pacote


def ja_guardados(bruto):
    return json.loads(bruto.read_text(encoding="utf-8"))["envios"] if bruto.is_file() else []


def escrever_json(alvo, dados):
    alvo.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def contas(pacotes, disco, pacote, trocadas):
    apagadas = sum(1 for n in disco.get("notas", {}).values() if n.get("apagada"))
    por_envio = " + ".join(str(len(p["notas"])) for p in pacotes)
    linhas = [f"{len(pacotes)} envios ({por_envio} notas); guarda-notas: {len(disco.get('notas', {})) - apagadas} notas e {apagadas} apagadas; juntas: {pacote['total']}"]
    return linhas + [f'ficou de fora, porque o guarda-notas tem outro texto no mesmo trecho: "{n["texto"]}" em "{" ".join(p["texto"] for p in n["pedacos"])}"' for n in trocadas]


def guardar(roteiro, textos, disco):
    roteiro = Path(roteiro)
    alvo = roteiro.with_name(f"notas-{roteiro.stem}.json")
    bruto = alvo.with_name(f"{alvo.stem}-bruto.json")
    envios = list(dict.fromkeys([*ja_guardados(bruto), *textos]))
    pacotes = [pacote_deste(t, roteiro.name) for t in envios]
    escrever_json(bruto, {"envios": envios, "disco": disco})
    lido = ler.ler(roteiro)
    pacote, trocadas = uniao.unir(pacotes, disco, lido)
    pacote = {"roteiro": roteiro.name, **pacote}
    escrever_json(alvo, pacote)
    alvo.with_suffix(".md").write_text(uniao.markdown(pacote, lido), encoding="utf-8")
    return alvo, contas(pacotes, disco, pacote, trocadas)
