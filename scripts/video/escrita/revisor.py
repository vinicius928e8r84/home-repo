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
from scripts.video.escrita import conferencia, leitura, quatro_us

PADROES = Path(__file__).resolve().parents[3] / "docs" / "video" / "padroes-de-copy.md"
CHAVE_DA_PERSONA = "persona_da_copy"
LINHA_DA_REGRA = re.compile(r"^\| `([a-z0-9-]+)` \|", re.M)
CAMPOS = {"regra", "frase", "porque", "melhor"}
MODELO = "claude-opus-5-6"
PRAZO_S = 300
DA_API_PAGA = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
AJUDA = "outro modelo, em sessão limpa, revisa roteiro, post ou página só com os padrões de copy e o texto"
SEM_PERSONA = "persona: rodou sem persona"


class ErroDoRevisor(Exception):
    pass


class Achado(NamedTuple):
    regra: str
    frase: str
    porque: str
    melhor: str


class Revisao(NamedTuple):
    achados: list
    recusados: list
    segundos: float


def regras_dos_padroes():
    return LINHA_DA_REGRA.findall(PADROES.read_text(encoding="utf-8"))


def ler_persona(apontada=None):
    relativo = apontada or pessoal.dado(CHAVE_DA_PERSONA)
    if not relativo:
        return "", f"{SEM_PERSONA} (a chave {CHAVE_DA_PERSONA} não está configurada)"
    caminho = Path(relativo).expanduser() if apontada else pessoal.pasta() / Path(relativo).expanduser()
    if not caminho.is_file():
        return "", f"{SEM_PERSONA} (o caminho configurado não existe)"
    return caminho.read_text(encoding="utf-8"), "persona: lida do caminho configurado"


def instrucao(persona=""):
    padroes = PADROES.read_text(encoding="utf-8")
    return f"{padroes}\n<PERSONA>\n{persona.strip()}\n</PERSONA>\n" if persona.strip() else padroes


def chamar(modelo, sistema, texto):
    if os.environ.get("CI"):
        raise ErroDoRevisor("o revisor de IA não roda no CI")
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


def ler_resposta(resposta, texto):
    try:
        itens = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", resposta))
    except ValueError as erro:
        raise ErroDoRevisor("a resposta não é JSON") from erro
    if not isinstance(itens, list) or not all(isinstance(i, dict) and set(i) == CAMPOS for i in itens):
        raise ErroDoRevisor(f"cada item precisa ter exatamente: {', '.join(sorted(CAMPOS))}")
    limpo, conhecidas = _junto(texto), set(regras_dos_padroes())
    achados, recusados = [], []
    for item in itens:
        achado = Achado(*(_junto(item[campo]) for campo in Achado._fields))
        if not achado.frase or achado.frase not in limpo:
            recusados.append("citou uma frase que não está no texto")
        elif achado.regra not in conhecidas:
            recusados.append("citou uma regra que não existe")
        else:
            inventou = quatro_us.invencoes(achado.melhor, limpo)
            achados.append(achado._replace(melhor=f"sem troca segura: a do revisor inventou {', '.join(inventou)}") if inventou else achado)
    return achados, recusados


def revisar(texto, tipo, modelo, persona=""):
    inicio = time.monotonic()
    resposta = chamar(modelo, instrucao(persona), f"Tipo: {tipo}\n<TEXTO>\n{texto}\n</TEXTO>\n")
    achados, recusados = ler_resposta(resposta, texto)
    return Revisao(achados, recusados, time.monotonic() - inicio)


def linhas(revisao, modelo):
    saida = [f"revisor {modelo}: {len(revisao.achados)} achados em {revisao.segundos:.0f} s; só avisa, não barra"]
    for a in revisao.achados:
        saida += [f"  [{a.regra}] {a.frase}", f"    por quê: {a.porque}", f"    melhor: {a.melhor or 'falta um dado que só o dono tem'}"]
    return saida + [f"  recusado: {motivo}" for motivo in revisao.recusados]


def main(argv):
    saida_utf8.configurar()
    parser = argparse.ArgumentParser(prog="python -m scripts.video revisar-copy", description=AJUDA)
    parser.add_argument("arquivo")
    parser.add_argument("--tipo", required=True, choices=conferencia.TIPOS)
    parser.add_argument("--modelo", default=MODELO, help="outro que não o de quem escreveu (padrão: %(default)s)")
    parser.add_argument("--persona", help=f"arquivo da persona; padrão: a chave {CHAVE_DA_PERSONA} da pasta pessoal")
    args = parser.parse_args(argv)
    persona, aviso = ler_persona(args.persona)
    sys.stdout.write(aviso + "\n")
    try:
        texto = "\n".join(f.texto for f in leitura.ler(args.arquivo, args.tipo))
        revisao = revisar(texto, args.tipo, args.modelo, persona)
    except (OSError, ValueError, ErroDoRevisor) as erro:
        sys.stderr.write(f"revisar-copy: {args.arquivo}: {erro}\n")
        return 2
    sys.stdout.write("\n".join(linhas(revisao, args.modelo)) + "\n")
    return 0
