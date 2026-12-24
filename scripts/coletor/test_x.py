import unittest
from datetime import UTC, datetime, timedelta

from scripts.coletor import filtro, x
from scripts.coletor.x_falso import NUMEROS, post

INICIO = datetime(2026, 1, 1, tzinfo=UTC)


class Registro(unittest.TestCase):
    def test_sem_numeros_para_em_vez_de_guardar_vazio(self):
        with self.assertRaises(ValueError):
            x.medicao(post(1, INICIO), "24h", INICIO)

    def test_formatos(self):
        citado = {"urls": [{"expanded_url": "https://x.com/alguem/status/9"}]}
        casos = {
            "post": post(1, INICIO),
            "citacao": post(1, INICIO, entities=citado),
            "resposta": post(2, INICIO, "@alguem sim", 1),
            "fio": post(2, INICIO, "continua", 1),
        }
        for tipo, item in casos.items():
            self.assertEqual(x.registro(item)["tipo"], tipo)

    def test_post_longo_vem_inteiro(self):
        item = post(1, INICIO, "curto…", note_post={"text": "texto &amp; inteiro"})
        self.assertEqual(x.registro(item)["texto"], "texto & inteiro")

    def test_mencao_nao_leva_a_quem_escreveu(self):
        item = post(777, INICIO, "@dona vi em https://x.com/alguem/status/9 e x.com/i/status/8", author_id="99")
        guardada = x.mencao(item)
        self.assertEqual(guardada["texto"], "[pessoa] vi em https://x.com/[pessoa] e x.com/i/status/8")
        for pista in ("777", "99", "alguem", "dona"):
            self.assertNotIn(pista, str(guardada))
        self.assertNotIn("link", guardada)
        self.assertNotEqual(guardada["id"], x.mencao(post(778, INICIO))["id"])


class Idade(unittest.TestCase):
    def medir(self, marca, horas):
        medida = x.medicao({**post(1, INICIO), "public_metrics": NUMEROS}, marca, INICIO + timedelta(hours=horas))
        return medida["marca"], medida["idade_h"], medida["id"]

    def test_marca_vale_ate_um_dia_e_duas_horas_depois(self):
        for marca, base in (("chegada", 0), ("24h", 24), ("7d", 168), ("30d", 720)):
            self.assertEqual(self.medir(marca, base + 26), (marca, base + 26, f"x:1:{marca}"))
            self.assertEqual(self.medir(marca, base + 26.5)[0], f"{base + 26}h")

    def test_atrasada_leva_a_idade_e_nao_se_repete(self):
        self.assertEqual({self.medir(marca, 480)[2] for marca in ("chegada", "24h", "7d")}, {"x:1:480h"})
        self.assertEqual(self.medir("historico", 480), ("historico", 480, "x:1:historico"))


class Catalogo(unittest.TestCase):
    def test_nome_perfil_e_email_saem_e_cada_marca_diz_a_idade(self):
        item = {**post(1, INICIO, "a Fulana e @alguem: eu@exemplo.com"), "public_metrics": NUMEROS}
        medidas = [x.medicao(item, marca, INICIO + timedelta(hours=horas)) for marca, horas in (("24h", 30), ("chegada", 2))]
        [ficha] = x.catalogo([x.registro(item)], medidas, filtro.trocador(["Fulana"]))
        self.assertEqual(ficha["texto"], "a [pessoa] e [pessoa]: [email]")
        self.assertEqual({marca: medida["idade_h"] for marca, medida in ficha["por_idade"].items()}, {"24h": 30, "chegada": 2})
        self.assertEqual(ficha["medido_em"], "2026-01-02T06:00:00Z")
