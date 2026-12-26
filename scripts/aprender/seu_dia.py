import argparse
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from scripts.aprender import atualizada, banco, barrar, ditado, fontes, fora_do_post, modelo, perfil, regras
from scripts.coletor import guarda, ideias

CASA = Path.home()
DIAS = "seu-dia"
QUANTAS = 3
PEDIDAS = 5
MAIOR_POST = 280
ABERTOS = ("nova", "proposta")
NO_APP = "conversa privada"
JA_NA_FILA = "já está na fila"
FORMATOS = {
    "texto sem imagem": "uma coisa que aconteceu e se entende sem ver nada",
    "texto com imagem": "dois ou mais números ou resultados que o olho compara numa olhada",
    "vídeo de 8 a 15 s": "algo que se mexe ou muda: a tela, o antes virando o depois",
    "thread": "a prova só cabe numa segunda parte, e a primeira já vale sozinha",
    "artigo": "passo a passo ou comparação que a pessoa vai querer guardar",
}
PEDIDO = """Escreva um post para o X para cada ideia do material, na voz descrita em "perfil" e em "regras".
Escreva para UMA pessoa só, que tem aquele problema agora: imagine quem é e qual coisa quebrou no trabalho dela, e fale com ela por "you", no singular. Nunca com uma plateia: nada de "you guys", "everyone", "people", "developers" nem conselho que sirva para todo mundo.
A primeira linha fala do que acontece com essa pessoa, ou do que ele viveu com o problema dela. Se a ideia compara ferramentas ou IAs e o material traz os nomes, diga os nomes e qual ganhou.
Escolha em "formato" o que serve melhor à ideia, com estas palavras exatas. Em thread e artigo, "en" é a abertura.
FORMATOS_AQUI
Cada post em inglês, com no máximo 280 caracteres, e a tradução fiel em português.
Fatos só os que vierem em "ideia" ou "frase_dele"; nenhum dado, ferramenta ou experiência a mais.
Sem nome de pessoa, dado privado, link ou hashtag.
Não escreva sobre saúde, dinheiro, preço, salário, venda, cliente, contrato, chefe, família, relacionamento, sentimento nem assunto íntimo.
Se a ideia tocar num desses temas, ou se houver dúvida, não escreva o post dela: deixe o "n" dela fora da resposta.
Responda só com este JSON: {"posts": [{"n": 1, "formato": "texto sem imagem", "en": "...", "pt": "..."}]}
Material:
""".replace("FORMATOS_AQUI", "\n".join(f"- {nome}: {quando}" for nome, quando in FORMATOS.items()))


def _ler(arquivo):
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def _arquivos(pasta):
    return sorted((pasta / DIAS).glob("????-??-??.json"))


def _decididos(pasta):
    estados = {}
    for arquivo in _arquivos(pasta):
        dados = _ler(arquivo)
        estados |= {item["id"]: item["estado"] for item in [*dados.get("ideias", []), *dados.get("aprendi", [])]}
    return {numero for numero, estado in estados.items() if estado not in ABERTOS}


def _mostradas_como_ideia(pasta):
    return {item["id"] for arquivo in _arquivos(pasta) for item in _ler(arquivo).get("ideias", [])}


def _linhas(pasta):
    for arquivo in sorted((pasta / "bruto").glob("*.jsonl")):
        with arquivo.open(encoding="utf-8") as linhas:
            yield from linhas


def _registros(pasta, procurados):
    achados = {}
    for linha in _linhas(pasta):
        try:
            registro = json.loads(linha)
        except ValueError:
            continue
        for chave in {registro.get("id"), registro.get("link")} & procurados:
            achados.setdefault(chave, []).append(registro)
    return achados


def _ultima_data(provas):
    return max((p["data"][:10] for p in provas if p.get("data")), default="")


def _do_coletor(pasta):
    novas = [i for i in ideias.ler(pasta) if i["estado"] == "nova"]
    registros = _registros(pasta, {f for i in novas for f in i["fonte"]})
    for ideia in novas:
        fontes_dela = [r for f in ideia["fonte"] for r in registros.get(f, [])]
        data = _ultima_data(fontes_dela)
        yield {
            "id": ideia["id"],
            "formato": ideia["formato_sugerido"],
            "base": f"{ideia['assunto']}. {ideia['resumo']}",
            "de": "",
            "data": data or ideia["criada_em"][:10],
            "anotada": not data,
            "zap": _ultima_data([r for r in fontes_dela if r.get("fonte") == "whatsapp"]),
            "publica": ideia["privacidade"] == "publico",
        }


def _da_voz(pasta):
    for ideia in banco.ler(pasta):
        ultima = ideia["provas"][-1]
        zap = _ultima_data([p for p in ideia["provas"] if p["origem"] == "zap"])
        yield {"id": ideia["id"], "formato": ideia["formato"], "base": ideia["ideia"], "de": ultima["trecho"], "data": ultima["data"], "zap": zap}


def _livre(candidata, serve):
    return all(serve(t) and not fora_do_post.fora(t) for t in (candidata["base"], candidata["de"]) if t)


def _candidatas(pasta, serve):
    fora = _decididos(pasta) | _mostradas_como_ideia(pasta) | {i["id"] for i in ideias.ler(pasta) if i["estado"] != "nova"}
    todas = {}
    for candidata in [*_do_coletor(pasta), *_da_voz(pasta)]:
        if not _livre(candidata, serve):
            fora.add(candidata["id"])
        antes = todas.get(candidata["id"], {})
        todas[candidata["id"]] = candidata | {"zap": max(candidata["zap"], antes.get("zap", ""))}
    ordem = sorted(todas.values(), key=lambda c: (bool(c["de"]), c["data"], c.get("publica", False)), reverse=True)
    return [c for c in ordem if c["id"] not in fora]


def _voz(pasta, caminho):
    aceitas = [r["texto"] for r in regras.ler(pasta / "voz/regras.jsonl") if r["classe"] == "voz" and r.get("perfil") == "aceita"]
    return {"perfil": caminho.read_text(encoding="utf-8") if caminho.exists() else "", "regras": aceitas}


def _redigir(escolhidas, voz, perguntar):
    material = voz | {"ideias": [{"n": n, "ideia": c["base"], "frase_dele": c["de"]} for n, c in enumerate(escolhidas, 1)]}
    resposta = perguntar(PEDIDO + json.dumps(material, ensure_ascii=False))
    lida = json.loads(resposta[resposta.find("{") : resposta.rfind("}") + 1])
    posts = lida.get("posts") if isinstance(lida, dict) else None
    if not isinstance(posts, list):
        raise ValueError("o modelo não respondeu no formato pedido")
    return {p["n"]: p for p in posts if isinstance(p, dict) and isinstance(p.get("n"), int)}


def _posts(escolhidas, escritos, serve):
    prontos = []
    for n, candidata in enumerate(escolhidas, 1):
        escrito = escritos.get(n, {})
        textos = {lingua: str(escrito.get(lingua, "")).strip() for lingua in ("en", "pt")}
        if len(textos["en"]) <= MAIOR_POST and all(t and serve(t) and not fora_do_post.fora(t) and not regras.LINK.search(t) for t in textos.values()):
            item = {campo: candidata[campo] for campo in ("id", "formato", "de", "data")}
            item |= {campo: candidata[campo] for campo in ("zap", "anotada") if candidata.get(campo)}
            if escrito.get("formato") in tuple(FORMATOS):
                item |= {"formato": escrito["formato"], "porque_formato": FORMATOS[escrito["formato"]]}
            prontos.append(item | textos | {"estado": "nova"})
    return prontos[:QUANTAS]


def _mostradas(pasta):
    return {item["id"] for arquivo in _arquivos(pasta) for item in _ler(arquivo).get("aprendi", [])}


def _prova(regra, ditos):
    ditadas = [p for p in regra["provas"] if p["origem"] == ditado.ORIGEM]
    if not ditadas:
        return max(regra["provas"], key=lambda p: p["data"])
    vivas = [p for p in ditadas if any(p["trecho"] in dito for dito in ditos)]
    return min(vivas, key=lambda p: len(p["trecho"]), default=None)


def _ditos(pasta):
    try:
        return [" ".join(" ".join(u["dele"]).split()) for u in ditado.unidades(pasta, fontes.limpador(pasta))]
    except barrar.SemListas:
        return []


def _aprendizados(pasta, serve):
    fora, mostradas = _decididos(pasta), _mostradas(pasta)
    ditos = _ditos(pasta)
    livres = [
        (r, prova) for r in regras.ler(pasta / "voz/regras.jsonl")
        if r["id"] not in fora and not r.get("perfil") and r["classe"] in ("voz", "pensa") and regras.estado(r) != "conflito"
        and (prova := _prova(r, ditos))
    ]
    livres.sort(
        key=lambda par: (par[0]["id"] not in mostradas, par[1]["origem"] == ditado.ORIGEM, par[1]["data"], par[0]["vezes"]),
        reverse=True,
    )
    itens = []
    for regra, prova in livres:
        if serve(regra["texto"]) and serve(prova["trecho"]):
            tipo = "voz" if regra["classe"] == "voz" else "trabalho"
            itens.append({"id": regra["id"], "tipo": tipo, "regra": regra["texto"], "frase": prova["trecho"], "data": prova["data"], "estado": "proposta"})
    um_de_cada = [next((i for i in itens if i["tipo"] == tipo), None) for tipo in ("voz", "trabalho")]
    primeiros = [i for i in um_de_cada if i]
    return [*primeiros, *(i for i in itens if i not in primeiros)][:QUANTAS]


def _guardar_no_dia(pasta, dia, chave, itens):
    with guarda.tranca(pasta / DIAS):
        arquivo = pasta / DIAS / f"{dia}.json"
        dados = _ler(arquivo)
        dados = {"dia": dia} | dados | {chave: dados.get(chave) or itens}
        guarda.trocar(arquivo, json.dumps(dados, ensure_ascii=False, indent=1))
    return dados[chave]


def propor(pasta, dia):
    barrar.carregar(pasta)
    serve = partial(banco.serve, limpar=fontes.limpador(pasta))
    return _guardar_no_dia(pasta, dia, "aprendi", _aprendizados(pasta, serve)), serve


def montar(pasta, caminho_do_perfil, dia, perguntar):
    aprendi, serve = propor(pasta, dia)
    posts = _ler(pasta / DIAS / f"{dia}.json").get("ideias")
    if not posts and (escolhidas := _candidatas(pasta, serve)[:PEDIDAS]):
        escritos = _redigir(escolhidas, _voz(pasta, caminho_do_perfil), perguntar)
        posts = _guardar_no_dia(pasta, dia, "ideias", _posts(escolhidas, escritos, serve))
    return f"{dia}: {len(posts or [])} posts prontos e {len(aprendi)} propostas de regra"


def _no_banco(pasta, numero, estado):
    if any(i["id"] == numero for i in ideias.ler(pasta)):
        ideias.mudar_estado(pasta, numero, estado)


def _guardar(opcoes, item):
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as pedido:
        json.dump([{"partes": [item["en"]], "origem": NO_APP}], pedido, ensure_ascii=False)
        pedido.flush()
        comando = [sys.executable, "-m", "scripts.posts_x", "incluir", pedido.name]
        feito = subprocess.run(comando, cwd=opcoes.app, capture_output=True, text=True, timeout=120, check=False)
    if feito.returncode and JA_NA_FILA not in feito.stderr:
        raise ValueError("o app não aceitou o rascunho")
    _no_banco(opcoes.pasta, item["id"], "rascunho")
    return "guardada", "Guardado no app como rascunho. Nada foi publicado nem agendado."


def _descartar(opcoes, item):
    _no_banco(opcoes.pasta, item["id"], "descartada")
    return "descartada", "Descartado."


def _responder(opcoes, item, aceitar):
    arquivo = opcoes.pasta / "voz/regras.jsonl"
    todas = regras.ler(arquivo)
    if aceitar and item["tipo"] == "voz":
        perfil.acrescentar(opcoes.perfil, item["regra"])
    marca = "aceita" if aceitar else "recusada"
    for regra in todas:
        if regra["id"] == item["id"]:
            regra["perfil"] = marca
    regras.gravar(arquivo, todas)
    return ("sim", "Regra aceita.") if aceitar else ("nao", "Regra recusada.")


ACOES = {
    "guardar": ("ideias", _guardar),
    "descartar": ("ideias", _descartar),
    "sim": ("aprendi", partial(_responder, aceitar=True)),
    "nao": ("aprendi", partial(_responder, aceitar=False)),
}


def agir(opcoes, acao, numero):
    chave, fazer = ACOES[acao]
    with guarda.tranca(opcoes.pasta / DIAS):
        for arquivo in reversed(_arquivos(opcoes.pasta)):
            dados = _ler(arquivo)
            if item := next((i for i in dados.get(chave, []) if i["id"] == numero), None):
                break
        else:
            raise ValueError("Não achei esse item.")
        if item["estado"] not in ABERTOS:
            return "Esse item já foi respondido."
        item["estado"], frase = fazer(opcoes, item)
        guarda.trocar(arquivo, json.dumps(dados, ensure_ascii=False, indent=1))
    return frase


def argumentos(lista):
    analisador = argparse.ArgumentParser(prog="python -m scripts.aprender.seu_dia")
    analisador.add_argument("acao", choices=["montar", *ACOES])
    analisador.add_argument("id", nargs="?", default="")
    analisador.add_argument("--pasta", type=Path, default=CASA / "video-dados/persona")
    analisador.add_argument("--perfil", type=Path, default=CASA / "pessoal/voz/perfil.md")
    analisador.add_argument("--app", type=Path, default=CASA / "worktrees/home-repo-x-clique")
    return analisador.parse_args(lista)


def main(lista=None, perguntar_modelo=modelo.perguntar):
    opcoes = argumentos(lista)
    try:
        if opcoes.acao == "montar":
            dia = str(atualizada.dia_do_dono(opcoes.pasta, datetime.now(UTC)))
            print(montar(opcoes.pasta, opcoes.perfil, dia, partial(perguntar_modelo, opcoes.pasta / DIAS, dia)))
        else:
            print(agir(opcoes, opcoes.acao, opcoes.id))
    except (ValueError, OSError, subprocess.SubprocessError) as erro:
        print(str(erro) if isinstance(erro, ValueError | modelo.Falha) else f"Não deu certo ({type(erro).__name__}).")
        return 1
    except barrar.SemListas as erro:
        print(str(erro))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
