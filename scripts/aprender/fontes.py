import difflib
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.aprender import atualizada, barrar
from scripts.coletor import dia as coletor
from scripts.coletor import filtro, guarda, ia, segredo

TETO = 4000
PARECIDO = 0.8
TRECHO_RECONHECIVEL = 40
MENOR_PARTE_DE_NOME = 4
DIAS = 30
DO_DIA = ("fala", "escolha")
EU_POSTEI = ("post", "fio", "citacao", "resposta")
EDITOU = "você trocou"
MARCADO = re.compile(r"^\*\*(\d\d:\d\d)\*\* \(.*\)\n((?:>.*\n?)+)", re.M)


@dataclass(frozen=True)
class Leitura:
    pasta: Path
    videos: Path
    barra: Path
    agora: datetime
    dias: int = DIAS
    zap: bool = False
    intimo: bool = False
    sem: tuple = ()
    sessoes: Path | None = None


def _json(caminho, padrao):
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else padrao


def _linhas(caminho):
    if not caminho.exists():
        return []
    lidas = []
    for linha in caminho.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            lidas.append(json.loads(linha))
        except ValueError:
            continue
    return lidas


def nomes(pasta):
    arquivo = pasta / "terceiros.txt"
    inteiros = arquivo.read_text(encoding="utf-8").split("\n") if arquivo.exists() else []
    partes = [parte for nome in inteiros for parte in nome.split() if len(parte) >= MENOR_PARTE_DE_NOME]
    return [*inteiros, *(parte for parte in partes if not barrar.nao_e_nome(parte))]


def limpador(pasta):
    trocar = filtro.trocador(nomes(pasta))
    return lambda texto: trocar(segredo.sem_segredo(str(texto or ""))).strip()[:TETO]


def unidade(origem, grupo, data, dele, **textos):
    base = {"origem": origem, "grupo": grupo, "data": data, "dele": [t for t in dele if t], "proposto": "", "final": ""}
    return base | textos


def _trocas(antes, depois):
    velho, novo = antes.split(), depois.split()
    partes = difflib.SequenceMatcher(None, velho, novo, autojunk=False).get_opcodes()
    postos = [" ".join(novo[c:d]) for op, _, _, c, d in partes if op in ("replace", "insert")]
    if postos:
        return "edição dele", postos
    return "cortou", [" ".join(velho[a:b]) for op, a, b, _, _ in partes if op == "delete"]


def dos_posts(pasta):
    quando = {linha.get("post"): str(linha.get("quando", ""))[:10] for linha in _linhas(pasta / "posts/revisar/registro.jsonl")}
    for post in _json(pasta / "posts/revisar/posts.json", {"posts": []})["posts"]:
        versoes = {versao["n"]: versao for versao in post["versoes"]}
        aprovado = post["versoes"][-1]["texto"] if post["estado"] == "aprovado" else ""
        grupo, data = f"post:{post['id']}", quando.get(post["id"], "")
        for nota in post["comentarios"]:
            versao = versoes.get(nota["versao"], {})
            data = nota["quando"][:10]
            depois = aprovado or versoes.get(nota["versao"] + 1, {}).get("texto", "")
            proposto = nota.get("trecho") or versao.get("texto", "")
            yield unidade("post", grupo, data, [nota["comentario"]], proposto=proposto, final=depois)
        for antes, depois in zip(post["versoes"], post["versoes"][1:]):
            if depois.get("mudou", "").startswith(EDITOU):
                origem, dele = _trocas(antes["texto"], depois["texto"])
                yield unidade(origem, grupo, data, dele, proposto=antes["texto"], final=depois["texto"])


def _dia_de(milissegundos):
    return f"{datetime.fromtimestamp(milissegundos / 1000, UTC):%Y-%m-%d}" if milissegundos else ""


def _nota_do_roteiro(nota, finais):
    texto, trecho = nota.get("texto", ""), nota.get("trecho") or " ".join(p["texto"] for p in nota.get("pedacos", []))
    cortou = not texto and nota.get("tipo") == "cortar"
    data = _dia_de(nota.get("em"))
    dele = [trecho if cortou else texto]
    origem = "cortou" if cortou else "roteiro"
    return unidade(origem, f"roteiro:{data}", data, dele, proposto=trecho, final=finais.get(texto or trecho, ""))


def do_roteiro(videos):
    nova = videos / "revisao-do-v3"
    cartoes = _json(nova / "dados.json", {}).get("cartoes", [])
    paginas = {*videos.glob("revisao-do-v*/estado.json"), *videos.glob("*/revisao-do-v*/estado.json"), nova / "estado.json"}
    finais = {n.get("texto") or n.get("trecho"): c.get("mudou", "") for c in cartoes for n in c.get("notas", [])}
    for arquivo in [*sorted((videos / "revisao-de-roteiro").glob("*.json")), *sorted(paginas)]:
        dados = _json(arquivo, {})
        for nota in dados.get("notas", {}).values():
            if not nota.get("apagada"):
                yield _nota_do_roteiro(nota, finais if arquivo.parent.name == "revisao-de-roteiro" else {})
        for resposta in dados.get("respostas", {}).values():
            data = _dia_de(resposta.get("em"))
            yield unidade("roteiro", f"roteiro:{data}", data, [resposta.get("texto", "")], proposto=resposta.get("pergunta", ""))
    yield from _ditados(videos / "revisao-de-roteiro")
    yield from _transcritas(videos)


def dos_videos(videos):
    for arquivo in sorted(videos.glob("gravacao*/tomadas.json")):
        for sessao in _json(arquivo, {}).get("sessoes", []):
            nome = sessao["sessao"]
            palavras = _json(videos / "tomadas-p2-trabalho" / f"{nome}.json", {}).get("palavras", [])
            for trecho in sessao.get("fala_fora_do_roteiro", []):
                dito = " ".join(p["w"].strip() for p in palavras if trecho["inicio_s"] <= p["s"] < trecho["fim_s"])
                yield unidade("video", f"video:{nome[:10]}", nome[:10], [dito or trecho["comeca"]])


def _transcritas(videos):
    for arquivo in sorted(videos.glob("roteiro*/notas-do-dono.md")):
        data = _dia_de(arquivo.stat().st_mtime * 1000)
        for linha in arquivo.read_text(encoding="utf-8").split("\n"):
            if linha.startswith("- "):
                dito = " ".join(re.sub(r"\[[^\]]*\]", "", linha[2:]).split())
                yield unidade("ditado", f"roteiro:{data}", data, [dito])


def da_mesa(mesa):
    for linha in _linhas(mesa / "conversa-do-dono.jsonl"):
        if linha.get("tipo") == "mensagem" and not linha.get("de"):
            data = str(linha.get("hora", ""))[:10]
            yield unidade("chief", f"dia:{data}", data, [linha.get("texto", "")])
    for linha in _linhas(mesa / "respostas-do-dono.jsonl"):
        data = str(linha.get("hora", ""))[:10]
        nosso = filtro.dobrar(json.dumps([linha.get(c) for c in ("pergunta", "aprovou", "decisao")], ensure_ascii=False))
        dito = str(linha.get("resposta") or "")
        aceito = filtro.dobrar(dito) in nosso
        proposto = str(linha.get("pergunta") or "")
        yield unidade("resposta", f"dia:{data}", data, [dito], proposto=proposto, aceito=aceito)


def _ditados(pasta):
    for arquivo in sorted(pasta.glob("*.md")):
        data = _dia_de(arquivo.stat().st_mtime * 1000)
        for paragrafo in arquivo.read_text(encoding="utf-8").split("\n\n"):
            if len(paragrafo.strip()) >= 40 and not paragrafo.lstrip().startswith("#"):
                yield unidade("ditado", f"roteiro:{data}", data, [paragrafo.strip()])


def da_barra(arquivo):
    for nota in _linhas(arquivo):
        if not isinstance(nota, dict) or nota.get("tipo") != "nota":
            continue
        data = str(nota.get("hora", ""))[:10]
        trecho = (nota.get("ponto") or {}).get("trecho", "")[:300]
        yield unidade("barra", f"dia:{data}", data, [nota.get("texto", "")], proposto=f"{nota.get('titulo', '')}: {trecho}")


def _ultimos_dias(leitura):
    hoje = atualizada.dia_do_dono(leitura.pasta, leitura.agora)
    return [str(hoje - timedelta(days=atras)) for atras in range(1, leitura.dias + 1)]


def _das_sessoes(leitura):
    achadas = leitura.sessoes.glob("*/*.jsonl") if leitura.sessoes else ()
    caminhos, leram = {f"ia:{caminho.stem}": caminho for caminho in achadas}, {}

    def passar(registro):
        identidade = str(registro.get("id", ""))
        if not identidade.startswith("ia:"):
            return registro
        sessao = identidade.rsplit(":", 1)[0]
        caminho = caminhos.get(sessao)
        if caminho and "worktrees" in caminho.parent.name:
            if sessao not in leram:
                leram[sessao] = ia.leu_whatsapp(caminho)
            return None if leram[sessao] else registro
        texto = barrar.digitado(registro.get("texto", ""))
        return registro | {"texto": texto, "conversa": sessao, "do_chief": True} if texto else None

    return passar


def _registros(leitura):
    tipos = (*DO_DIA, "zap", "zap_outro") if leitura.zap else DO_DIA
    passar = _das_sessoes(leitura)
    for dia in _ultimos_dias(leitura):
        for registro in _linhas(leitura.pasta / "filtrado" / f"{dia}.jsonl"):
            if registro.get("tipo") in tipos and (passado := passar(registro)):
                yield dia, passado


def _perto(leitura, lidos):
    zap = {barrar.chave(r): r for _, r in lidos if r["tipo"].startswith("zap")}
    if zap:
        desde = min(r["data"][:10] for r in zap.values())
        brutas = _linhas(leitura.pasta / "bruto/whatsapp.jsonl")
        zap |= {barrar.chave(r): r for r in brutas if r.get("data", "")[:10] >= desde and r.get("texto")}
    do_chief = [r for _, r in lidos if r.get("do_chief")]
    return barrar.perto_do_intimo([*zap.values(), *do_chief])


def do_dia(leitura):
    lidos = list(_registros(leitura))
    vizinhos = _perto(leitura, lidos)
    lidos = [(dia, registro) for dia, registro in lidos if not registro.get("intimo")]
    for dia, registro in lidos:
        tipo = registro["tipo"]
        if tipo == "zap_outro":
            continue
        dele = registro.get("comentarios", []) if tipo == "escolha" else [registro["texto"]]
        de_conversa = tipo == "zap" or registro.get("do_chief", False)
        perto = de_conversa and barrar.chave(registro) in vizinhos
        yield unidade(tipo, f"dia:{dia}", dia, dele, aceito=tipo == "escolha" and not dele, perto=perto, de_conversa=de_conversa)


def _letras(texto):
    return " ".join(re.findall(r"\w+", filtro.dobrar(texto)))


def _textos(valor):
    if isinstance(valor, list):
        return [texto for item in valor for texto in _textos(item)]
    if not isinstance(valor, dict):
        return []
    proprios = [valor["texto"]] if isinstance(valor.get("texto"), str) and not str(valor.get("mudou", "")).startswith(EDITOU) else []
    return proprios + [texto for chave, item in valor.items() if chave != "comentarios" for texto in _textos(item)]


def nossos(pasta):
    return [_letras(t) for arquivo in sorted(pasta.glob("posts/**/*.json")) for t in _textos(_json(arquivo, {}))]


def _quase_igual(palavras, outras):
    comparar = difflib.SequenceMatcher(None, palavras, outras, autojunk=False)
    return comparar.real_quick_ratio() >= PARECIDO and comparar.quick_ratio() >= PARECIDO and comparar.ratio() >= PARECIDO


def _e_nosso(texto, rascunhos):
    simples = _letras(texto)
    contido = len(simples) >= TRECHO_RECONHECIVEL
    return any((contido and simples in outro) or _quase_igual(simples.split(), outro.split()) for outro in rascunhos)


def postados(leitura):
    dias, rascunhos = _ultimos_dias(leitura), nossos(leitura.pasta)
    for post in _linhas(leitura.pasta / "catalogo.jsonl"):
        dia = post.get("data", "")[:10]
        if dia <= dias[0] and post.get("formato") in EU_POSTEI:
            aceito = _e_nosso(post["texto"], rascunhos)
            yield unidade("postou", f"dia:{dia}", dia, [post["texto"]], aceito=aceito)


def _marcados(pasta, dias):
    marcados = set()
    for dia in dias:
        arquivo = pasta / "autoconhecimento" / f"{dia}.md"
        texto = arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""
        marcados |= {(dia, hora, bloco.rstrip("\n")) for hora, bloco in MARCADO.findall(texto)}
    return marcados


def _ditos(fonte, registro):
    if fonte == "whatsapp":
        return [registro["texto"]] if registro.get("autor") == "eu" else []
    tipo, texto, comentarios = coletor.classificar(registro)
    return [texto, *comentarios] if tipo in DO_DIA else []


def _o_que_ele_escreveu(leitura):
    for fonte in ("ia", "lavish", *(["whatsapp"] if leitura.zap else [])):
        passar = _das_sessoes(leitura)
        for registro in _linhas(leitura.pasta / "bruto" / f"{fonte}.jsonl"):
            passado = passar(registro)
            if passado and (ditos := _ditos(fonte, passado)):
                yield passado, ditos


def intimas(leitura):
    marcados = _marcados(leitura.pasta, _ultimos_dias(leitura))
    arquivo = leitura.pasta / "fuso.txt"
    fuso = ZoneInfo(arquivo.read_text(encoding="utf-8").strip()) if arquivo.exists() else None
    terceiros = leitura.pasta / "terceiros.txt"
    trocar = filtro.trocador(terceiros.read_text(encoding="utf-8").split("\n") if terceiros.exists() else [])
    for registro, ditos in _o_que_ele_escreveu(leitura):
        quando = guarda.momento(registro["data"], fuso)
        dia, texto = f"{quando:%Y-%m-%d}", trocar(ditos[0])
        juntos = [texto, *(nota for nota in map(trocar, ditos[1:]) if nota not in texto)]
        if (dia, f"{quando:%H:%M}", coletor._citar("\n".join(juntos))) in marcados:
            yield unidade("intimo", f"dia:{dia}", dia, ditos)


def _preparar(brutas, limpar):
    vistos = set()
    for bruta in brutas:
        limpa = bruta | {campo: limpar(bruta[campo]) for campo in ("proposto", "final")}
        limpa["dele"] = [limpo for limpo in map(limpar, bruta["dele"]) if limpo]
        chave = filtro.dobrar(" ".join(limpa["dele"])), filtro.dobrar(limpa["proposto"])
        if not chave[0] or chave in vistos:
            continue
        vistos.add(chave)
        marca = json.dumps([limpa["origem"], limpa["grupo"], limpa["proposto"], limpa["dele"], limpa["final"]], ensure_ascii=False)
        yield limpa | {"id": hashlib.sha256(marca.encode()).hexdigest()[:16]}


def _aberta(unidade_):
    return not barrar.tema_intimo("\n".join([*unidade_["dele"], unidade_["proposto"], unidade_["final"]]))


def _peneirar(bruta, barradas):
    origem, dele = bruta["origem"], []
    marca = barrar.NOSSO if bruta.pop("aceito", False) else barrar.PERTO if bruta.pop("perto", False) else ""
    if marca:
        barradas[(origem, marca)] += 1
        return bruta | {"dele": []}
    de_conversa = bruta.pop("de_conversa", False)
    for dito in bruta["dele"]:
        if motivo := barrar.motivo(dito, de_conversa=de_conversa):
            barradas[(origem, motivo)] += 1
        else:
            dele.append(dito)
    return bruta | {"dele": dele}


def triagem(leitura):
    barradas = Counter()
    revisoes = [*dos_posts(leitura.pasta), *do_roteiro(leitura.videos), *da_barra(leitura.barra)]
    faladas = [*da_mesa(leitura.barra.parent), *dos_videos(leitura.videos), *do_dia(leitura)]
    brutas = [*revisoes, *faladas, *postados(leitura)]
    peneiradas = [_peneirar(b, barradas) for b in brutas if b["grupo"] not in leitura.sem]
    abertas = []
    for limpa in _preparar(peneiradas, limpador(leitura.pasta)):
        if _aberta(limpa):
            abertas.append(limpa)
        else:
            barradas[(limpa["origem"], barrar.INTIMO)] += 1
    return abertas, barradas


def gerais(leitura):
    return triagem(leitura)[0]


def pessoais(leitura):
    if not leitura.intimo:
        return []
    serve = ("", barrar.INTIMO)
    brutas = [b | {"dele": [t for t in b["dele"] if barrar.motivo(t) in serve]} for b in intimas(leitura)]
    return list(_preparar(brutas, limpador(leitura.pasta)))
