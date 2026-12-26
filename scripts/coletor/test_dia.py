import json
import unittest
from zoneinfo import ZoneInfo

from scripts.coletor import dia, filtro


def fala(identidade, data, texto):
    return {"id": identidade, "fonte": "ia", "data": data, "texto": texto, "worker": False, "primeira": False}


def entrega(publico):
    base = {"id": f"g{publico}", "fonte": "github", "data": "2026-01-02T12:00:00Z", "tipo": "pr_mesclada"}
    return {**base, "texto": "Nova tela", "link": "https://exemplo.com/1", "repo": f"repo-{publico}", "publico": publico}


def filtrar(registros, fuso=None):
    return list(dia.filtrar(registros, filtro.trocador(["Fulana"]), fuso))


class Filtrar(unittest.TestCase):
    def test_repetido_no_mesmo_dia_sai_e_em_outro_dia_fica(self):
        registros = [
            fala("1", "2026-01-02T12:00:00Z", "Manda a prévia"),
            fala("2", "2026-01-02T13:00:00Z", "manda a previa"),
            fala("3", "2026-01-05T12:00:00Z", "manda a previa"),
        ]
        self.assertEqual([item["id"] for item in filtrar(registros)], ["1", "3"])

    def test_dia_segue_o_fuso_da_pessoa(self):
        registros = [fala("1", "2026-01-02T01:00:00Z", "boa noite")]
        self.assertEqual(filtrar(registros, ZoneInfo("Etc/GMT+3"))[0]["dia"], "2026-01-01")
        self.assertEqual(filtrar(registros, ZoneInfo("Etc/GMT-3"))[0]["dia"], "2026-01-02")

    def test_aviso_nao_entra(self):
        self.assertEqual(filtrar([fala("1", "2026-01-02T12:00:00Z", "[crew] pronto")]), [])

    def test_comentario_intimo_marca_a_decisao_e_o_nome_sai(self):
        dados = json.dumps({"escolha": "A", "comentario": "a Fulana sabe que estou em depressão"})
        registro = {"id": "1", "fonte": "lavish", "data": "2026-01-02T12:00:00Z", "link": "/casa/Fulana.html"}
        limpo = filtrar([{**registro, "texto": f"Decisão tomada: A\n\nContext data:\n{dados}"}])[0]
        self.assertEqual(limpo["intimo"], ["saúde"])
        self.assertEqual(limpo["comentarios"], ["a [pessoa] sabe que estou em depressão"])
        self.assertEqual(limpo["link"], "/casa/[pessoa].html")
        self.assertIn("estou em depressão", dia.pagina_intima("2026-01-02", [limpo]))

    def test_mencao_intima_nao_vai_para_lugar_nenhum_e_post_do_dono_segue_publico(self):
        base = {"fonte": "x", "data": "2026-01-02T12:00:00Z", "texto": "sua mãe está com câncer, @dona"}
        registros = filtrar([{**base, "id": "1", "tipo": "mencao"}, {**base, "id": "2", "tipo": "post"}, fala("3", base["data"], "minha mãe piorou")])
        abertos, intimos = dia.separar(registros)
        self.assertEqual([[item["id"] for item in parte] for parte in (abertos, intimos)], [["2"], ["3"]])
        self.assertEqual(abertos[0]["texto"], "sua mãe está com câncer, [pessoa]")
        self.assertIn("1 trechos íntimos ficaram na pasta de autoconhecimento e 1 de outras pessoas", dia.pagina("2026-01-02", registros))


class Pagina(unittest.TestCase):
    def test_intimo_fica_fora_da_pagina_aberta(self):
        registros = filtrar([
            fala("1", "2026-01-02T12:00:00Z", "minha mãe foi ao médico"),
            fala("2", "2026-01-02T12:05:00Z", "falei com a Fulana do roteiro"),
        ])
        aberta = dia.pagina("2026-01-02", registros)
        self.assertNotIn("médico", aberta)
        self.assertIn("falei com a [pessoa] do roteiro", aberta)
        self.assertIn("1 trechos íntimos", aberta)

    def test_repositorio_privado_pede_para_perguntar(self):
        aberta = dia.pagina("2026-01-02", filtrar([entrega(True), entrega(False)]))
        self.assertIn("### repo-False (privado: perguntar antes de publicar)", aberta)
        self.assertIn("### repo-True\n", aberta)
