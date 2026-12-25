import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from scripts import pessoal
from scripts.freios import saida_utf8
from scripts.video.escrita import conferencia, leitura, neon, quatro_us

PADROES = Path(__file__).resolve().parents[3] / "docs" / "video" / "padroes-de-copy.md"
PERGUNTAS = PADROES.parent / "revisor" / "perguntas.md"
IDENTIDADE = PERGUNTAS.with_name("identidade.md")
CHAVE_DA_PERSONA = "persona_da_copy"
CHAVE_DAS_FALAS = "falas_da_copy"
LADOS = ("spec", "copy", "funcao")
LINHA_DA_REGRA = re.compile(r"^\| `([a-z0-9-]+)` \|", re.M)
CAMPOS = {"regra", "frase", "porque", "melhor"}
CAMPOS_DA_RESPOSTA = {"pergunta", "resposta", "frase", "porque", "melhor"}
RESPOSTAS = ("sim", "nao", "nao-se-aplica")
PRAZO_S = 300
DA_API_PAGA = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
DO_LADO = {"spec": (), "copy": (PADROES,), "funcao": (IDENTIDADE,)}
AJUDA = "o Neon revisa roteiro, post ou página em três sessões limpas: a spec, a voz com os padrões de copy, e a função de cada frase"
SEM_PERSONA = "persona: rodou sem persona"
SEM_FALAS = "falas: rodou sem as falas reais dele"


class ErroDoRevisor(Exception):
    pass


class Achado(NamedTuple):
    regra: str
    frase: str
    porque: str
    melhor: str


class Resposta(NamedTuple):
    pergunta: str
    resposta: str
    frase: str
    porque: str
    melhor: str


class Material(NamedTuple):
    tipo: str
    persona: str = ""
    falas: str = ""
    spec: str = ""


class Revisao(NamedTuple):
    achados: list
    recusados: list
    segundos: float
    respostas: tuple = ()
    sem_prova: tuple = ()


def regras_dos_padroes():
    return LINHA_DA_REGRA.findall(PADROES.read_text(encoding="utf-8"))


def _secao(titulo):
    return re.search(rf"^## {titulo}.*?(?=^## |\Z)", PERGUNTAS.read_text(encoding="utf-8"), re.M | re.S)[0]


def perguntas(lado):
    return LINHA_DA_REGRA.findall(_secao(f"Lado {lado}"))


def ler_privado(chave, apontado, nome, sem):
    relativo = apontado or pessoal.dado(chave)
    if not relativo:
        return "", f"{sem} (a chave {chave} não está configurada)"
    caminho = Path(relativo).expanduser() if apontado else pessoal.pasta() / Path(relativo).expanduser()
    if not caminho.is_file():
        return "", f"{sem} (o caminho configurado não existe)"
    return caminho.read_text(encoding="utf-8"), f"{nome}: lida do caminho configurado"


def ler_persona(apontada=None):
    return ler_privado(CHAVE_DA_PERSONA, apontada, "persona", SEM_PERSONA)


def ler_falas(apontadas=None):
    return ler_privado(CHAVE_DAS_FALAS, apontadas, "falas", SEM_FALAS)


def instrucao(lado, material):
    partes = [_secao("Como responder"), _secao(f"Lado {lado}")]
    partes += [arquivo.read_text(encoding="utf-8") for arquivo in DO_LADO[lado]]
    anexos = (("SPEC", material.spec),) if lado == "spec" else (("PERSONA", material.persona), ("FALAS_REAIS", material.falas))
    partes += [f"<{nome}>\n{corpo.strip()}\n</{nome}>\n" for nome, corpo in anexos if corpo.strip()]
    return "\n".join(partes)


def chamar(modelo, sistema, texto):
    if os.environ.get("CI"):
        raise ErroDoRevisor("o revisor de IA não roda no CI")
    if modelo.startswith("gemini"):
        try:
            return neon.perguntar(modelo, f"{sistema}\n{texto}")
        except neon.ErroDoNeon as erro:
            raise ErroDoRevisor(str(erro)) from erro
    return _claude(modelo, sistema, texto)


def _claude(modelo, sistema, texto):
    ambiente = {k: v for k, v in os.environ.items() if k not in DA_API_PAGA}
    comando = ["claude", "-p", "--model", modelo, "--safe-mode", "--tools", "", "--no-session-persistence", "--output-format", "json", "--system-prompt-file"]
    with tempfile.TemporaryDirectory() as vazia, tempfile.TemporaryDirectory() as privada:
        instrucoes = Path(privada, "sistema.md")
        try:
            instrucoes.write_text(sistema, encoding="utf-8")
            feito = subprocess.run([*comando, str(instrucoes)], input=texto, capture_output=True, text=True, encoding="utf-8", timeout=PRAZO_S, cwd=vazia, env=ambiente, check=False)
        except (OSError, subprocess.SubprocessError) as erro:
            raise ErroDoRevisor(f"{modelo}: o claude não rodou ({type(erro).__name__})") from erro
    try:
        resposta = json.loads(feito.stdout)
        falhou, resultado = resposta["is_error"], str(resposta["result"])
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroDoRevisor(f"{modelo}: o claude não devolveu JSON (saída {feito.returncode})") from erro
    if falhou or feito.returncode:
        raise ErroDoRevisor(f"{modelo}: {resultado}")
    return resultado


def _junto(texto):
    return " ".join(str(texto or "").split())


def _itens(dados, chave, campos):
    itens = dados.get(chave) if isinstance(dados, dict) else None
    if not isinstance(itens, list) or not all(isinstance(i, dict) and set(i) == campos for i in itens):
        raise ErroDoRevisor(f"a resposta precisa de “{chave}”, cada item com exatamente: {', '.join(sorted(campos))}")
    return itens


def _segura(melhor, limpo):
    inventou = quatro_us.invencoes(melhor, limpo)
    return f"sem troca segura: a do revisor inventou {', '.join(inventou)}" if inventou else melhor


def _respostas(itens, limpo, conhecidas):
    boas, recusados = {}, []
    for item in itens:
        r = Resposta(*(_junto(item[campo]) for campo in Resposta._fields))
        if r.pergunta not in conhecidas or r.resposta not in RESPOSTAS:
            recusados.append("respondeu uma pergunta que não existe, ou não disse sim nem não")
        elif r.resposta != "nao-se-aplica" and (not r.frase or r.frase not in limpo):
            recusados.append(f"{r.pergunta}: “{r.resposta}” sem uma frase do texto que prove")
        else:
            boas[r.pergunta] = r._replace(melhor=_segura(r.melhor, limpo))
    faltou = sorted(conhecidas - set(boas) - {r.split(":")[0] for r in recusados})
    return tuple(boas.values()), recusados + [f"{p}: ficou sem resposta" for p in faltou]


def _achados(itens, limpo, conhecidas):
    achados, recusados = [], []
    for item in itens:
        achado = Achado(*(_junto(item[campo]) for campo in Achado._fields))
        if not achado.frase or achado.frase not in limpo:
            recusados.append("citou uma frase que não está no texto")
        elif achado.regra not in conhecidas:
            recusados.append("citou uma regra que não existe")
        else:
            achados.append(achado._replace(melhor=_segura(achado.melhor, limpo)))
    return achados, recusados


def ler_resposta(resposta, texto, lado="copy"):
    try:
        dados = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", resposta))
    except ValueError as erro:
        raise ErroDoRevisor("a resposta não é JSON") from erro
    limpo, suas = _junto(texto), set(perguntas(lado))
    regras = suas | set(regras_dos_padroes()) if lado == "copy" else suas
    achados, recusados = _achados(_itens(dados, "achados", CAMPOS), limpo, regras)
    respostas, sem_prova = _respostas(_itens(dados, "respostas", CAMPOS_DA_RESPOSTA), limpo, suas)
    return Revisao(achados, recusados, 0.0, respostas, tuple(sem_prova))


def revisar(lado, texto, modelo, material):
    inicio = time.monotonic()
    resposta = chamar(modelo, instrucao(lado, material), f"Tipo: {material.tipo}\n<TEXTO>\n{texto}\n</TEXTO>\n")
    return ler_resposta(resposta, texto, lado)._replace(segundos=time.monotonic() - inicio)


def _onde(frase, frases):
    return next((f.onde for f in frases if frase in _junto(f.texto) or _junto(f.texto) in frase), "?")


def _bloco(onde, titulo, item):
    return [f"  {onde}: [{titulo}] {item.frase}", f"    por quê: {item.porque}", f"    melhor: {item.melhor or 'falta um dado que só o dono tem'}"]


def linhas(lado, revisao, modelo, frases=()):
    contagem = ", ".join(f"{sum(r.resposta == qual for r in revisao.respostas)} {qual}" for qual in RESPOSTAS)
    saida = [f"lado {lado} ({modelo}, {revisao.segundos:.0f} s): perguntas: {contagem}; {len(revisao.achados)} achados; só avisa, não barra"]
    for r in revisao.respostas:
        if r.resposta == "nao":
            saida += _bloco(_onde(r.frase, frases), f"{r.pergunta}: não", r)
    for a in revisao.achados:
        saida += _bloco(_onde(a.frase, frases), a.regra, a)
    return saida + [f"  recusado: {motivo}" for motivo in (*revisao.recusados, *revisao.sem_prova)]


def _argumentos(argv):
    parser = argparse.ArgumentParser(prog="python -m scripts.video revisar-copy", description=AJUDA)
    parser.add_argument("arquivo")
    parser.add_argument("--tipo", required=True, choices=conferencia.TIPOS)
    parser.add_argument("--modelo", default=neon.MODELO, help="quem revisa, sempre em sessão nova (padrão: %(default)s)")
    parser.add_argument("--spec", help="o que o texto promete, precisa ter e não pode; modelo em docs/video/revisor/spec-modelo.md")
    parser.add_argument("--lado", choices=LADOS, help="só um dos lados (padrão: os três; sem --spec, copy e funcao)")
    parser.add_argument("--persona", help=f"arquivo da persona; padrão: a chave {CHAVE_DA_PERSONA} da pasta pessoal")
    parser.add_argument("--falas", help=f"arquivo com falas reais dele; padrão: a chave {CHAVE_DAS_FALAS} da pasta pessoal")
    args = parser.parse_args(argv)
    if args.lado == "spec" and not args.spec:
        parser.error("o lado spec precisa de --spec")
    return args


def main(argv):
    saida_utf8.configurar()
    args = _argumentos(argv)
    (persona, da_persona), (falas, das_falas) = ler_persona(args.persona), ler_falas(args.falas)
    sys.stdout.write(f"{da_persona}\n{das_falas}\n")
    lados = (args.lado,) if args.lado else LADOS if args.spec else LADOS[1:]
    if "spec" not in lados:
        sys.stdout.write("lado spec: não rodou, falta --spec\n" if not args.spec else "lado spec: não pedido\n")
    codigo = 0
    try:
        frases = leitura.ler(args.arquivo, args.tipo)
        material = Material(args.tipo, persona, falas, Path(args.spec).read_text(encoding="utf-8") if args.spec else "")
    except (OSError, ValueError) as erro:
        sys.stderr.write(f"revisar-copy: {args.arquivo}: {erro}\n")
        return 2
    for lado in lados:
        try:
            revisao = revisar(lado, "\n".join(f.texto for f in frases), args.modelo, material)
            sys.stdout.write("\n".join(linhas(lado, revisao, args.modelo, frases)) + "\n")
        except ErroDoRevisor as erro:
            sys.stderr.write(f"revisar-copy: lado {lado}: {erro}\n")
            codigo = 2
    return codigo
