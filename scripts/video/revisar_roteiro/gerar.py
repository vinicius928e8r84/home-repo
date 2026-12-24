import json
from pathlib import Path

from scripts.video.revisar.gerar import no_atributo, no_script
from scripts.video.revisar_roteiro import comparar, guarda, ler
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

PAGINA = Path(__file__).resolve().parent / "pagina"
ROTEIROS = ("base.js", "texto.js", "notas.js", "guardar.js", "cenas.js", "escolha.js", "lista.js", "enviar.js", "inicio.js")


def item_do_voto(nome):
    return f"Revisão do roteiro {nome}"


def chave(caminho):
    caminho = Path(caminho).resolve()
    return f"{ler.apelido(caminho.stem)}-{ler.resumo_sha(str(caminho))}"


def abrir_json(caminho, o_que):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ErroDeRoteiro(f"não li {o_que} em {caminho}: {erro}") from erro


def montar(roteiro, antes=None, resposta=(None, None), escolhidos=None):
    notas, feitos = resposta
    if (notas or feitos) and not antes:
        raise ErroDeRoteiro("--notas e --feitos são da rodada seguinte: passe também --antes, o roteiro que recebeu as notas")
    novo = ler.ler(roteiro)
    dados = {"saiu": [], "pedidos": [], "aprovadas": [], "comparado": bool(antes)}
    if antes:
        velho = ler.ler(antes)
        dados["saiu"] = comparar.comparar(novo, velho)
        if notas:
            pacote = abrir_json(notas, "as notas")
            respostas = abrir_json(feitos, "o que foi feito das notas") if feitos else {}
            dados["pedidos"], dados["aprovadas"] = comparar.rodada_anterior(novo, velho, pacote, respostas)
    if escolhidos:
        comparar.escolhidos(novo, abrir_json(escolhidos, "os trechos escolhidos")["trechos"])
    return {**novo, **dados, "arquivo": Path(roteiro).name, "nome": Path(roteiro).stem, "chave": chave(roteiro),
            "guarda": guarda.porta_padrao(), "item": item_do_voto(Path(roteiro).stem)}


def pagina(dados):
    html = (PAGINA / "index.html").read_text(encoding="utf-8")
    partes = {
        "__TITULO__": no_atributo(dados["titulo"] or dados["nome"]),
        "__ITEM__": no_atributo(json.dumps([dados["item"]], ensure_ascii=False)),
        "__ESTILO__": (PAGINA / "estilo.css").read_text(encoding="utf-8"),
        "__CODIGO__": "\n".join(f"(() => {{\n{(PAGINA / nome).read_text(encoding='utf-8')}}})();" for nome in ROTEIROS),
        "__DADOS__": no_script(dados),
    }
    for marca, valor in partes.items():
        html = html.replace(marca, valor)
    return html


def escrever(pasta, dados):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = pasta / "index.html"
    alvo.write_text(pagina(dados), encoding="utf-8")
    return alvo
