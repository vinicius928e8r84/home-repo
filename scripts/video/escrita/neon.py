import json
import os
import subprocess
import tempfile
from pathlib import Path

from scripts import agy_contas

MODELO = "gemini-4-neon-medium"
PRAZO_S = 600
BYTES_DO_PEDIDO = 130_000


class ErroDoNeon(Exception):
    pass


def _ler(feito):
    eventos = [agy_contas.evento_da_linha(linha) for linha in feito.stdout.splitlines()]
    dados = next((e["result"] for e in reversed(eventos) if isinstance(e.get("result"), dict)), None)
    if dados is None:
        return None, f"{feito.stderr}\n{feito.stdout}"
    if dados.get("status") != "SUCCESS":
        return None, f"{json.dumps(dados, ensure_ascii=False)}\n{feito.stderr}"
    return str(dados.get("response") or ""), ""


def perguntar(modelo, pedido):
    if len(pedido.encode()) > BYTES_DO_PEDIDO:
        raise ErroDoNeon(f"{modelo}: o pedido passa de {BYTES_DO_PEDIDO} bytes; revise o texto em partes")

    def tentar(casa):
        comando = [str(Path(casa, "bin", "agy")), "--model", modelo, "--disable-slash-commands", "--input-format", "stream-json", "--output-format", "stream-json"]
        entrada = json.dumps({"event": "user", "message": {"content": pedido}}) + "\n"
        with tempfile.TemporaryDirectory() as vazia:
            feito = subprocess.run(comando, input=entrada, capture_output=True, text=True, encoding="utf-8", timeout=PRAZO_S, cwd=vazia, env=agy_contas.ambiente(casa), check=False)
        resposta, erro = _ler(feito)
        return (resposta, erro), erro

    try:
        resposta, erro = agy_contas.executar(tentar, os.environ.get("AGY_HOME"))
    except (OSError, subprocess.SubprocessError, agy_contas.SemCota) as falha:
        motivo = str(falha) if isinstance(falha, agy_contas.SemCota) else type(falha).__name__
        raise ErroDoNeon(f"{modelo}: não rodou ({motivo})") from falha
    if resposta is None:
        raise ErroDoNeon(f"{modelo}: {erro.strip()[:300]}")
    return resposta
