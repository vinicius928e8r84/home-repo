import io
import json
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_pecas import _P


@exige_numpy
class ArquivoDasFrases(unittest.TestCase):
    def test_mutante_regras_grava_so_os_avisos_do_casamento_e_nao_as_violacoes(self):
        from scripts.video.montar import frases_prontas, parado, pecas, regras
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        P = _P([], [{"els": []}])
        P.trab, P.cfg, P.nome, P.arq_curto, P.fontes = Path(tmp.name), {}, "parte", "parte.json", {}
        folga = ({"viol": [], "aviso": [], "sala": [], "curto": [], "recorte": [], "ajuste": [], "dono": []}, [], 0)
        trocas = ((regras, "regra_telas", ([], [])), (regras, "regra_frases", (["VIOLACAO"], ["AVISO"], [])), (regras, "regra_folga", folga),
                  (parado, "plano", ([], None)), (pecas, "plano", ([], None)), (pecas, "revelacoes", {}),
                  (regras, "regra_ritmo", ([], None, {"trechos": [], "avisos": []})), (regras, "regra_cauda", ([], [], [])),
                  (regras, "regras_da_fala", {"reinicio": [], "ritmo": ([], ""), "frase": [], "troca": [], "fim": ([], "")}))
        with ExitStack() as pilha:
            pilha.enter_context(redirect_stdout(io.StringIO()))
            pilha.enter_context(redirect_stderr(io.StringIO()))
            pilha.enter_context(mock.patch("scripts.video.conferir.fala.trechos_no_video", return_value=[]))
            for modulo, nome, valor in trocas:
                pilha.enter_context(mock.patch.object(modulo, nome, return_value=valor))
            regras.regras(P)
        self.assertEqual(json.loads((P.trab / frases_prontas.NOME).read_text(encoding="utf-8"))["avisos"], ["AVISO"])
