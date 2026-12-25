import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda, ideias, propostas

AGORA = datetime(2026, 1, 10, 2, 0, tzinfo=UTC)


class Dias(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.pedidos = 0

    def montar(self, *dias):
        for dia in dias:
            fala = {"id": dia, "fonte": "ia", "data": f"{dia}T12:00:00Z", "tipo": "fala", "texto": f"pensei nisso em {dia}"}
            guarda.trocar(self.pasta / "filtrado" / f"{dia}.jsonl", json.dumps(fala) + "\n")

    def rodar(self, *argumentos, perguntar=None):
        def responder(texto):
            self.pedidos += 1
            assunto = f"assunto {self.pedidos}"
            return json.dumps({"ideias": [{"assunto": assunto, "resumo": "um resumo", "formato_sugerido": "post", "trechos": [1]}]})

        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = propostas.main([*argumentos, "--pasta", str(self.pasta)], perguntar or responder)
        return codigo, saida.getvalue()

    def numeros(self):
        return [ideia["id"] for ideia in ideias.ler(self.pasta)]

    def test_so_dia_fechado_ate_tres_para_tras(self):
        self.montar(*(f"2026-01-{dia:02}" for dia in range(5, 12)))
        guarda.trocar(self.pasta / "fuso.txt", "UTC\n")
        self.assertEqual(propostas.pendentes(self.pasta, AGORA), ["2026-01-07", "2026-01-08", "2026-01-09"])
        guarda.trocar(self.pasta / "fuso.txt", "America/New_York\n")
        self.assertEqual(propostas.pendentes(self.pasta, AGORA), ["2026-01-06", "2026-01-07", "2026-01-08"])

    def test_dia_que_o_coletor_nao_montou_fica_de_fora(self):
        guarda.trocar(self.pasta / "fuso.txt", "UTC")
        self.montar("2026-01-08")
        self.assertEqual(propostas.pendentes(self.pasta, AGORA), ["2026-01-08"])

    def test_rodar_de_novo_nao_chama_o_modelo_nem_repete(self):
        guarda.trocar(self.pasta / "fuso.txt", "UTC")
        ontem, antes = (str((datetime.now(UTC) - timedelta(days=dias)).date()) for dias in (1, 2))
        self.montar(antes, ontem)
        self.assertEqual(self.rodar()[0], 0)
        self.assertEqual(self.numeros(), [f"{antes}-geral-1", f"{ontem}-geral-1"])
        self.assertEqual(self.rodar(), (0, ""))
        self.assertEqual(self.pedidos, 2)

    def test_dia_que_falha_fica_pendente_e_o_outro_segue(self):
        guarda.trocar(self.pasta / "fuso.txt", "UTC")
        ontem, antes = (str((datetime.now(UTC) - timedelta(days=dias)).date()) for dias in (1, 2))
        self.montar(antes, ontem)

        def perguntar(texto):
            if antes in texto:
                raise subprocess.CalledProcessError(1, "pi", stderr="segredo do material")
            return '{"ideias": []}'

        codigo, saida = self.rodar(perguntar=perguntar)
        self.assertEqual(codigo, 1)
        self.assertEqual(saida, f"{antes}: falhou (CalledProcessError); fica para a próxima rodada\n{ontem}: 0 ideias novas\n")
        self.assertEqual(self.rodar()[0], 0)
        self.assertEqual(self.numeros(), [f"{antes}-geral-1"])

    def test_queda_antes_de_marcar_o_dia_nao_duplica(self):
        self.montar("2026-01-02")
        with mock.patch.object(propostas, "FEITOS", "filtrado/2026-01-02.jsonl/x"), contextlib.suppress(OSError):
            self.rodar("2026-01-02")
        self.assertEqual(self.numeros(), ["2026-01-02-geral-1"])
        self.rodar("2026-01-02")
        self.assertEqual(self.numeros(), ["2026-01-02-geral-1"])

    def test_dia_aberto_ou_sem_material_montado_e_recusado(self):
        guarda.trocar(self.pasta / "fuso.txt", "UTC")
        hoje = str(datetime.now(UTC).date())
        self.montar(hoje)
        for dia in (hoje, "2026-01-02"):
            with self.subTest(dia=dia), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.rodar(dia)
        self.assertEqual(self.pedidos, 0)
        self.assertFalse((self.pasta / "ideias/feitos.json").exists())

    def test_dia_pedido_a_mao_roda_mesmo_antigo(self):
        self.montar("2026-01-02")
        self.assertEqual(self.rodar("2026-01-02"), (0, "2026-01-02: 1 ideias novas\n"))


if __name__ == "__main__":
    unittest.main()
