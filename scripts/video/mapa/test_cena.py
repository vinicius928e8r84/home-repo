import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from scripts import pessoal
from scripts.video.mapa import cena, desenho, formas, travas_desenho

MEDIDAS = {"letra_px": 100, "larguras": {}}


def montar(passos):
    return cena.Cena({"chave": "teste", "nome": "Teste", "cenas": [1], "passos": passos}, None, MEDIDAS)


def passo_de(forma):
    return forma["meta"]["passo"]


def cenas_da_serie():
    pasta = pessoal.pasta() / desenho.MAPAS_DA_SERIE
    return sorted(pasta.glob("*.json"))


@unittest.skipUnless(cenas_da_serie(), "sem os mapas da série na pasta pessoal")
class CenasDaSerie(unittest.TestCase):
    def test_toda_cena_guardada_passa_nas_travas_tem_largura_medida_e_respeita_o_canto_do_dono(self):
        for arquivo in cenas_da_serie():
            with self.subTest(cena=arquivo.stem):
                feita = cena.ler(arquivo)
                documento = feita.documento(feita.nome)
                self.assertEqual(travas_desenho.conferir(documento, desenho.estilo()), [])
                self.assertEqual(feita.sem_medida, [])
                if "dono" in feita.dados:
                    canto = {**desenho.estilo(), "canto_da_camera": [[*feita.dados["dono"], 1920, 1080]]}
                    self.assertEqual(travas_desenho.fora_da_camera(documento, canto), [])


class Passos(unittest.TestCase):
    def test_cada_peca_com_nome_alem_da_primeira_abre_um_passo_com_a_mesma_deixa(self):
        feita = montar([{"na": "one", "depois": 0.2, "pecas": [
            {"tipo": "figura", "xy": [100, 100], "wh": [200, 100], "id": "a", "texto": "A"},
            {"tipo": "seta", "ref": "a", "apos": 10, "comprimento": 50},
            {"tipo": "sub", "xy": [100, 300], "texto": "b"},
            {"tipo": "sub", "abaixo": 4, "texto": "c"}]}])
        self.assertEqual([(p["na"], p["depois"], len(p["ids"])) for p in feita.passos], [("one", 0.2, 2), ("one", 0.35, 1), ("one", 0.5, 1)])
        self.assertEqual([passo_de(f) for f in feita.formas], [1, 1, 2, 3])

    def test_pecas_sem_nome_ficam_no_passo_corrente(self):
        feita = montar([{"na": "@inicio", "pecas": [{"tipo": "linha", "de": [0, 10], "para": [50, 10]}, {"tipo": "linha", "de": [0, 20], "para": [50, 20]}]},
                        {"na": "two", "vez": 2, "pecas": [{"tipo": "texto", "xy": [10, 40], "texto": "x"}]}])
        self.assertEqual([(p["na"], p["vez"], len(p["ids"])) for p in feita.passos], [("@inicio", 1, 2), ("two", 2, 1)])

    def test_o_desenho_dividido_passa_na_trava_de_um_nome_por_revelacao(self):
        feita = montar([{"na": "one", "pecas": [{"tipo": "sub", "xy": [100, 300], "texto": "b"}, {"tipo": "sub", "abaixo": 4, "texto": "c"}]}])
        achados = travas_desenho.conferir(feita.documento("Teste"), desenho.estilo())
        self.assertEqual([a for a in achados if a.startswith("um-passo-por-revelacao")], [])


class Lugar(unittest.TestCase):
    def test_abaixo_apos_e_centro_partem_da_caixa_de_referencia(self):
        feita = montar([{"na": "one", "pecas": [
            {"tipo": "figura", "xy": [100, 100], "wh": [200, 100], "id": "a"},
            {"tipo": "figura", "ref": "a", "apos": 20, "wh": [50, 50]},
            {"tipo": "figura", "ref": "a", "abaixo": 30, "wh": [100, 40], "centro": True, "dx": 2, "dy": 3}]}])
        self.assertEqual([(f["x"], f["y"]) for f in feita.formas], [(100, 100), (320, 125), (152, 233)])

    def test_a_seta_vai_ate_a_peca_citada(self):
        feita = montar([{"na": "one", "pecas": [
            {"tipo": "figura", "xy": [100, 100], "wh": [200, 100], "id": "a"},
            {"tipo": "figura", "xy": [500, 100], "wh": [200, 100], "id": "b"},
            {"tipo": "seta", "ref": "a", "apos": 20, "ate": "b"}]}])
        seta = feita.formas[-1]
        self.assertEqual((seta["x"], seta["y"], seta["props"]["end"], seta["props"]["arrowheadEnd"]), (320, 150.0, {"x": 160, "y": 0.0}, "arrow"))

    def test_o_texto_guarda_a_caixa_e_usa_a_letra_do_titulo(self):
        feita = montar([{"na": "one", "pecas": [{"tipo": "texto", "xy": [10, 40], "escala": 2, "texto": "abcd"}]}])
        texto, e = feita.formas[0], desenho.estilo()
        px = e["letra_px"][e["titulo"]["tamanho"]] * 2
        self.assertEqual(texto["meta"]["caixa"], [round(feita.largura("abcd", px)), round(px * 4 / 3)])
        self.assertEqual((texto["props"]["color"], texto["props"]["size"]), ("black", e["titulo"]["tamanho"]))
        self.assertEqual(feita.textos(), ["abcd"])


class Recusas(unittest.TestCase):
    def test_cor_fora_do_estilo_e_recusada_com_o_nome_da_cena(self):
        with self.assertRaisesRegex(ValueError, "teste: 'rosa' não está em cores do estilo do mapa"):
            montar([{"na": "one", "pecas": [{"tipo": "figura", "xy": [0, 0], "wh": [10, 10], "cor": "rosa"}]}])

    def test_titulo_so_aceita_cor_de_parte(self):
        with self.assertRaisesRegex(ValueError, "'black' não está em cores_de_parte"):
            montar([{"na": "one", "pecas": [{"tipo": "titulo", "xy": [0, 0], "cor": "black", "texto": "T"}]}])

    def test_recheio_fora_do_estilo_e_recusado(self):
        with self.assertRaisesRegex(ValueError, "recheio 'semi' fora do estilo do mapa"):
            montar([{"na": "one", "pecas": [{"tipo": "figura", "xy": [0, 0], "wh": [10, 10], "recheio": "semi"}]}])


class Comando(unittest.TestCase):
    def test_grava_o_tldr_e_o_css_e_avisa_da_largura_estimada(self):
        with tempfile.TemporaryDirectory() as pasta:
            fonte, saida = Path(pasta) / "c.json", Path(pasta) / "c.tldr"
            fonte.write_text(json.dumps({"chave": "c", "nome": "C", "cenas": [1], "passos": [
                {"na": "one", "pecas": [{"tipo": "sub", "xy": [10, 10], "texto": "texto que ninguém mediu ainda"}]}]}), encoding="utf-8")
            erros = io.StringIO()
            with redirect_stderr(erros):
                self.assertEqual(cena.main([str(fonte), str(saida)]), 0)
            self.assertEqual(len(formas.pecas(formas.ler(saida))), 1)
            self.assertTrue(saida.with_suffix(".css").read_text(encoding="utf-8"))
            self.assertIn("largura de 'texto que ninguém mediu ainda' estimada", erros.getvalue())

    def test_sem_os_dois_caminhos_mostra_o_uso(self):
        erros = io.StringIO()
        with redirect_stderr(erros):
            self.assertEqual(cena.main([]), 2)
        self.assertIn(cena.USO, erros.getvalue())


if __name__ == "__main__":
    unittest.main()
