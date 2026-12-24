import json
import re
from pathlib import Path

from scripts.video.revisar.entrada import ErroDeRevisao
from scripts.video.revisar.feedback import BLOCO, arquivo_de_estado, caminho_exato
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

ETIQUETA = "script-review"
INICIO = "# Notas do dono"
ENTRE_ASPAS = re.compile(r'"(?:[^"\\]|\\.)*"')


def pacote_do_texto(texto):
    blocos = BLOCO.findall(texto or "")
    try:
        pacote = json.loads(blocos[-1]) if blocos else None
    except ValueError as erro:
        raise ErroDeRoteiro(f"o bloco json das notas não abre: {erro}") from erro
    if not isinstance(pacote, dict) or not isinstance(pacote.get("notas"), list) or not isinstance(pacote.get("aprovadas"), list):
        raise ErroDeRoteiro("o texto não tem o bloco json com notas e aprovadas que a página manda")
    if pacote.get("total") != len(pacote["notas"]):
        raise ErroDeRoteiro(f"chegaram {len(pacote['notas'])} notas de {pacote.get('total')}: o envio veio cortado")
    return pacote


def do_poll(texto):
    if BLOCO.search(texto):
        return texto
    achados = [json.loads(t) for t in ENTRE_ASPAS.findall(texto) if INICIO in t and "```json" in t]
    return achados[-1] if achados else texto


def para_o_escritor(texto):
    return texto[max(0, texto.find(INICIO)):].split("```json")[0].strip() + "\n"


def do_lavish(pagina, arquivo):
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
    pacote = pacote_do_texto(achados[-1])
    if pacote.get("roteiro") != arquivo:
        raise ErroDeRoteiro(f"as notas são do roteiro {pacote.get('roteiro')}, não de {arquivo}")
    return achados[-1]


def guardar(roteiro, texto):
    roteiro = Path(roteiro)
    texto = do_poll(texto)
    pacote = pacote_do_texto(texto)
    if pacote.get("roteiro") != roteiro.name:
        raise ErroDeRoteiro(f"as notas são do roteiro {pacote.get('roteiro')}, não de {roteiro.name}")
    alvo = roteiro.with_name(f"notas-{roteiro.stem}.json")
    alvo.write_text(json.dumps(pacote, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    alvo.with_suffix(".md").write_text(para_o_escritor(texto), encoding="utf-8")
    return alvo
