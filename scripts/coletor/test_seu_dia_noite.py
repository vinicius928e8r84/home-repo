import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import seu_dia, seu_dia_noite

AGORA = datetime(2026, 3, 10, 9, 45, tzinfo=UTC)
DIA = date(2026, 3, 10)


def pr(numero):
    return {
        "repository": {"name": "exemplo"},
        "number": numero,
        "title": f"fix: defeito {numero}",
        "body": "corpo",
        "url": f"https://github.com/bia/exemplo/pull/{numero}",
    }


class Caso(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.pedidos = []
        self.avisos = []

    def perguntar(self, resposta):
        def chamar(pasta, dia, pedido):
            self.pedidos.append(pedido)
            return resposta

        return chamar

    def avisar(self, texto):
        self.avisos.append(texto)
        return True


class Frases(Caso):
    def frases(self):
        return json.loads((self.pasta / "frases.json").read_text(encoding="utf-8"))

    def test_uma_chamada_por_dia_so_para_as_que_faltam(self):
        (self.pasta / "frases.json").write_text(json.dumps({"exemplo#1": "Já tinha."}))
        resposta = 'Aqui: {"exemplo#2": "Ficou melhor.", "outro#9": "x", "exemplo#3": "Mudou o saldo."}'
        prs = [pr(1), pr(2), pr(3)]
        seu_dia_noite.escrever_frases(self.pasta, DIA, prs, self.perguntar(resposta))
        seu_dia_noite.escrever_frases(self.pasta, DIA, [pr(4)], self.perguntar("{}"))
        self.assertEqual(len(self.pedidos), 1)
        self.assertNotIn("exemplo#1", self.pedidos[0])
        self.assertEqual(
            self.frases(), {"exemplo#1": "Já tinha.", "exemplo#2": "Ficou melhor."}
        )

    def test_sem_nada_faltando_nao_chama(self):
        seu_dia_noite.escrever_frases(self.pasta, DIA, [], self.perguntar("{}"))
        self.assertEqual(self.pedidos, [])


class Noite(Caso):
    def rodar(self, agora, ideias=True, montar=None):
        dia = agora.astimezone(seu_dia.FORTALEZA).date()
        if ideias and not (self.pasta / f"{dia}.json").exists():
            seu_dia.gravar(self.pasta, dia, {"ideias": [], "aprendi": []})
        feito = montar or mock.Mock(return_value={"resumo": {}, "rodape": []})
        with (
            mock.patch.object(seu_dia, "mescladas", return_value=[]),
            mock.patch.object(seu_dia, "montar", feito),
        ):
            codigo = seu_dia_noite.noite(
                self.pasta, agora, self.perguntar("{}"), self.avisar
            )
        return codigo, feito

    def test_monta_o_dia_com_o_resumo_de_ontem(self):
        _, montar = self.rodar(AGORA)
        montar.assert_called_once_with(self.pasta, DIA, date(2026, 3, 9), AGORA)

    def test_prova_as_duas_primeiras_noites_e_depois_fica_quieta(self):
        for dias in range(3):
            self.assertEqual(self.rodar(AGORA + timedelta(days=dias))[0], 0)
        self.assertEqual(len(self.avisos), 2)
        self.assertIn("primeira noite sem falha, pronta às 06:45", self.avisos[0])
        self.assertIn("duas noites", self.avisos[1])

    def test_noite_com_falha_avisa_e_recomeca_a_conta(self):
        self.rodar(AGORA)
        quebrada = mock.Mock(side_effect=OSError("sem rede"))
        self.rodar(AGORA + timedelta(days=1), ideias=False, montar=quebrada)
        self.rodar(AGORA + timedelta(days=2))
        self.assertEqual(len(self.avisos), 3)
        self.assertIn("a página", self.avisos[1])
        self.assertIn("as ideias", self.avisos[1])
        self.assertIn("primeira noite", self.avisos[2])

    def test_campo_faltando_num_arquivo_avisa_e_anota_a_noite(self):
        for erro in (KeyError("hora"), IndexError(), TypeError()):
            self.avisos = []
            codigo, _ = self.rodar(AGORA, montar=mock.Mock(side_effect=erro))
            self.assertEqual(codigo, 0)
            self.assertIn("a página", self.avisos[0])

    def test_qualquer_excecao_avisa_sem_mostrar_conteudo(self):
        segredo = RuntimeError("conteudo-privado")
        codigo, _ = self.rodar(AGORA, montar=mock.Mock(side_effect=segredo))
        self.assertEqual(codigo, 0)
        self.assertIn("a página (RuntimeError)", self.avisos[0])
        registro = (self.pasta / "noites.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("conteudo-privado", self.avisos[0] + registro)

    def test_pagina_ilegivel_na_conferencia_tambem_avisa(self):
        quebrada = mock.Mock(return_value={"resumo": {}, "rodape": [{}]})
        self.rodar(AGORA, montar=quebrada)
        self.assertIn("a conferência da página (KeyError)", self.avisos[0])

    def test_registro_quebrado_e_guardado_de_lado_e_avisa(self):
        (self.pasta / "noites.jsonl").write_text("{quebrado", encoding="utf-8")
        self.assertEqual(self.rodar(AGORA)[0], 0)
        self.assertIn("o registro das noites", self.avisos[0])
        self.assertTrue((self.pasta / "noites.quebrado").exists())
        self.assertIn("2026-03-10", (self.pasta / "noites.jsonl").read_text("utf-8"))

    def test_falha_ao_anotar_ainda_avisa(self):
        with mock.patch.object(
            seu_dia_noite.guarda, "trocar", side_effect=OSError("cheio")
        ):
            self.rodar(AGORA, ideias=False)
        self.assertIn("não consegui anotar a noite (OSError)", self.avisos[-1])

    def test_aviso_que_nao_chega_vira_erro(self):
        self.avisar = lambda texto: False
        quebrada = mock.Mock(side_effect=OSError("sem rede"))
        self.assertEqual(self.rodar(AGORA, montar=quebrada)[0], 1)


class Referente(Caso):
    def test_atualizar_mantem_o_dia_que_o_resumo_conta(self):
        self.assertEqual(seu_dia.referente_de(self.pasta, DIA), DIA)
        seu_dia.gravar(self.pasta, DIA, {"referente": "2026-03-09"})
        self.assertEqual(seu_dia.referente_de(self.pasta, DIA), date(2026, 3, 9))


if __name__ == "__main__":
    unittest.main()
