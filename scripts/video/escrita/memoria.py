import json
import re
from pathlib import Path
from typing import NamedTuple

from scripts import pessoal
from scripts.video.escrita import leitura, medidas

CHAVE = "revisoes_da_copy"
SEM_REVISOES = "revisões: rodou sem as notas dele"
NAO_E_ESCRITA = frozenset({"conteudo", "prompt"})
FINAL_DE_VERBO = r"(?:s|es|d|ed|ing)"
MENOR_COM_VARIACAO = 4
MENOR_COM_PLURAL = 3
DATA = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d")
SECAO_DA_METAFORA = re.compile(r"^## Metáfora\s*$(.*?)(?=^## |\Z)", re.M | re.S)
CAMPO = re.compile(r"^- (?P<nome>Palavras|Última cena):[ \t]*(?P<valor>.*?)\s*$", re.M)


class ErroDaMemoria(Exception):
    pass


class Nota(NamedTuple):
    id: str
    trecho: str
    nota: str


class Metafora(NamedTuple):
    palavras: tuple = ()
    ultima_cena: str = ""


class Memoria(NamedTuple):
    notas: tuple = ()
    dele: tuple = ()
    expressoes: tuple = ()
    metafora: Metafora = Metafora()


def nu(texto):
    return " ".join(re.findall(r"[\w']+", texto.replace("’", "'").casefold()))


def _contem(texto, pedaco):
    return bool(pedaco) and f" {pedaco} " in f" {texto} "


def _variacoes(palavra):
    if len(palavra) < MENOR_COM_VARIACAO:
        return re.escape(palavra) + ("(?:s|es)?" if len(palavra) >= MENOR_COM_PLURAL else "")
    raiz, fim = re.escape(palavra[:-1]), re.escape(palavra[-1])
    formas = [rf"{raiz}{fim}{FINAL_DE_VERBO}?", rf"{raiz}{fim}{fim}(?:ed|ing)"]
    formas += [rf"{raiz}ing"] if palavra.endswith("e") else [rf"{raiz}ie[sd]"] if palavra.endswith("y") else []
    return f"(?:{'|'.join(formas)})"


def _varia(texto, dita):
    palavras = nu(dita).split()
    achada = re.search(rf"(?<![\w']){' '.join(map(_variacoes, palavras))}(?![\w'])", nu(texto)) if palavras else None
    return achada.group() if achada else ""


def _temas(par):
    tema = par.get("tema") or ()
    return {tema} if isinstance(tema, str) else set(tema)


def _criticada_depois(frase, data, pares):
    for par in pares:
        trocou = par.get("depois") and not _contem(nu(" ".join(par["depois"])), frase)
        if trocou and _contem(nu(par["trecho"]), frase) and DATA.match(data) and DATA.match(par.get("data", "")) and par["data"] > data:
            return True
    return False


def _frases_dele(aprovados, pares):
    ditadas = [{"texto": p["depois"], "data": p.get("data", "")} for p in pares if p.get("tipo_nota") == "diria" and "CRITICADO" not in p.get("situacao_do_depois", "")]
    for item in (*aprovados, *ditadas):
        if not str(item.get("obs", "")).startswith("VENCIDO"):
            yield from (texto for texto in item["texto"] if not _criticada_depois(nu(texto), item.get("data", ""), pares))


def _aprovada_depois(trecho, dele):
    return all(any(_contem(nu(texto), nu(frase)) for texto in dele) for frase in leitura.separar(trecho))


def _arquivos(apontado):
    caminho = Path(apontado).expanduser()
    if caminho.is_dir():
        return sorted(caminho.glob("*.json"))
    if not caminho.is_file():
        raise ErroDaMemoria(f"revisões: {apontado} não existe")
    return [caminho]


def _juntar(apontado):
    juntos = {"pares": [], "aprovados": [], "expressoes": []}
    for arquivo in _arquivos(apontado):
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        for chave, lista in juntos.items():
            lista += dados.get(chave, [])
    return juntos


def das_revisoes(apontado):
    try:
        juntos = _juntar(apontado)
        pares = juntos["pares"]
        dele = tuple(_frases_dele(juntos["aprovados"], pares))
        return Memoria(
            tuple(Nota(p["id"], p["trecho"], p["nota_do_dono"]) for p in pares if not _temas(p) & NAO_E_ESCRITA and not _aprovada_depois(p["trecho"], dele)),
            dele,
            tuple(e["expressao"] for e in juntos["expressoes"]),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        raise ErroDaMemoria(f"revisões: não deu para ler {apontado} ({type(erro).__name__})") from erro


def da_spec(texto):
    secao = SECAO_DA_METAFORA.search(texto)
    campos = {c["nome"]: c["valor"] for c in CAMPO.finditer(secao[1])} if secao else {}
    palavras = tuple(p.strip() for p in campos.get("Palavras", "").split(",") if p.strip())
    if bool(palavras) != bool(campos.get("Última cena")):
        raise ErroDaMemoria("spec: a seção Metáfora precisa das duas linhas, “- Palavras:” e “- Última cena:”")
    return Metafora(palavras, campos.get("Última cena", ""))


def carregar(revisoes=None, spec=None):
    configurado = pessoal.dado(CHAVE)
    caminho = revisoes or (pessoal.pasta() / Path(configurado).expanduser() if configurado else None)
    lida = das_revisoes(caminho) if caminho else Memoria()
    try:
        metafora = da_spec(Path(spec).expanduser().read_text(encoding="utf-8")) if spec else Metafora()
    except (OSError, UnicodeDecodeError) as erro:
        raise ErroDaMemoria(f"spec: não deu para ler {spec} ({type(erro).__name__})") from erro
    resumo = f"revisões: {len(lida.notas)} notas, {len(lida.dele)} frases dele, {len(lida.expressoes)} expressões" if caminho else f"{SEM_REVISOES} (a chave {CHAVE} não está configurada)"
    return lida._replace(metafora=metafora), resumo


def e_dele(memoria, frase, frases):
    pedaco = nu(frase)
    inteiras = {pedaco} | {nu(f.texto) for f in frases if _contem(nu(f.texto), pedaco)}
    ditas = {nu(parte) for texto in memoria.dele for parte in (texto, *leitura.separar(texto))}
    return bool(inteiras & ditas)


def _no_idioma(trecho, idioma):
    return nu(" ".join(f for f in leitura.separar(trecho) if medidas.idioma_do_texto(f) == idioma))


def nota_atendida(memoria, frases, idioma):
    nuas = [nu(f.texto) for f in frases]
    texto = " ".join(nuas)
    for nota in memoria.notas:
        trecho = _no_idioma(nota.trecho, idioma)
        if _contem(texto, trecho):
            antes = f" {texto} ".index(f" {trecho} ")
            fins = [len(" ".join(nuas[:n + 1])) for n in range(len(nuas))]
            yield next(n for n, fim in enumerate(fins) if fim > antes), f"trecho que ele criticou voltou igual (nota {nota.id})", f"a nota dele: “{nota.nota}”"


def expressao(memoria, frases, _idioma):
    for n, frase in enumerate(frases):
        for trocada in memoria.expressoes:
            if _varia(frase.texto, trocada):
                yield n, f"ele já trocou esta expressão: “{trocada}”", "diga de outro jeito"


def metafora_fora(memoria, frases, _idioma):
    palavras, ultima = memoria.metafora
    na_cena = [n for n, f in enumerate(frases) if ultima and ultima.casefold() in f.cena.casefold()]
    if palavras and frases and not na_cena:
        yield 0, f"a spec diz que a metáfora acaba na cena “{ultima}”, que o texto não tem", "corrija o nome da cena na spec"
    for n in range(na_cena[-1] + 1 if na_cena else len(frases), len(frases)):
        usadas = list(dict.fromkeys(filter(None, (_varia(frases[n].texto, p) for p in palavras))))
        if usadas:
            yield n, f"a metáfora voltou: {', '.join(usadas)}", "fale da coisa em si"


DA_MEMORIA = {"nota-atendida": nota_atendida, "expressao": expressao, "metafora": metafora_fora}


def ligar(regras, memoria):
    def com(funcao):
        return lambda frases, idioma: funcao(memoria, frases, idioma)

    return tuple(r._replace(acusar=com(DA_MEMORIA[r.id])) if r.id in DA_MEMORIA else r for r in regras)
