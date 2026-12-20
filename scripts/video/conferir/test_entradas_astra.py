import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.conferir import entradas_astra as ea

FALAS = ["Look at this lib folder now.", "Then the agent finds it."]


def ass(palavras):
    cab = "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    return cab + "".join(f"Dialogue: 0,0:00:{t:05.2f},0:00:{t + 0.3:05.2f},Fala960,,0,0,0,,{{\\u1}}{p}{{\\u0}}\n" for t, p in palavras)


def falado(inicio=1.0, passo=0.5, sem=()):
    todas = [p for fala in FALAS for p in fala.split()]
    return [(inicio + i * passo, p) for i, p in enumerate(todas) if p not in sem]


def entrada(peca, fala, palavra, ocorrencia=1):
    return {"peca": peca, "fala": fala, "palavra": palavra, "ocorrencia": ocorrencia}


ENTRADAS = [entrada("lib", 0, "Lib"), entrada("agente", 1, "agent")]


def problemas(palavras, janelas=((0.0, 10.0),), antes=ea.ANTES_S):
    with tempfile.TemporaryDirectory() as pasta:
        arq = Path(pasta) / "a.ass"
        arq.write_text(ass(palavras), encoding="utf-8")
        entra, sem = ea.entradas_da_cena((FALAS, ENTRADAS), list(ea.palavras_do_ass(arq)), list(janelas), antes)
    return ea.problemas_da_cena("2", entra, sem), entra


class Entrada(unittest.TestCase):
    def test_peca_entra_antes_da_palavra_pela_folga_do_render(self):
        achados, entra = problemas(falado())
        self.assertEqual(achados, [])
        self.assertAlmostEqual(entra["lib"][0], 1.0 + 3 * 0.5 - 0.18)

    def test_mutante_peca_que_entra_mais_de_300_ms_antes_ou_depois_da_palavra_reprova_e_dita_os_ms(self):
        antes = problemas(falado(), antes=0.31)[0]
        self.assertEqual(len(antes), 2)
        self.assertIn("310 ms de diferença", antes[0])
        self.assertEqual(problemas(falado(), antes=0.30)[0], [])
        depois = ea.problemas_da_cena("2", {"x": (2.31, 2.0, (0, 10))}, [])
        self.assertIn("310 ms de diferença", depois[0])

    def test_entrada_colada_no_inicio_da_janela_passa(self):
        achados, entra = problemas(falado(inicio=1.0), janelas=[(2.4, 10.0)])
        self.assertEqual((achados, entra["lib"][0]), ([], 2.4))


class PalavraCortada(unittest.TestCase):
    def test_mutante_palavra_cortada_na_edicao_reprova_nomeando_a_peca(self):
        achados, _ = problemas(falado(sem=("agent",)))
        self.assertEqual(len(achados), 1)
        self.assertIn("“agente”", achados[0])
        self.assertIn("foi cortada na edição", achados[0])

    def test_palavra_fora_da_janela_conta_como_cortada(self):
        achados, _ = problemas(falado(), janelas=[(0.0, 2.4)])
        self.assertEqual(len(achados), 2)
        self.assertIn("“agente”", achados[1])

    def test_segunda_janela_acha_a_palavra_da_outra_fala(self):
        achados, entra = problemas(falado(), janelas=[(0.0, 3.0), (3.0, 10.0)])
        self.assertEqual(achados, [])
        self.assertEqual(entra["agente"][2], (3.0, 10.0))

    def test_numero_por_extenso_e_palavras_juntas_acham_a_ficha(self):
        self.assertEqual([p for _, p in ea.palavras_na_janela([(1.0, "sixty"), (1.4, "6")], 0, 5)], ["66"])
        self.assertEqual(ea.ficha("sixty-six,"), "66")


class SemPecaNova(unittest.TestCase):
    def test_mutante_janela_com_mais_de_12_s_sem_peca_reprova_e_um_pouco_menos_passa(self):
        longo = ea.problemas_da_cena("3", {"a": (12.0, 12.2, (0, 24.1))}, [])
        self.assertEqual(len(longo), 1)
        self.assertIn("12100 ms sem peça nova entre 12000 e 24100 ms", longo[0])
        self.assertEqual(ea.problemas_da_cena("3", {"a": (12.0, 12.2, (0, 24.0))}, []), [])

    def test_o_intervalo_conta_tambem_do_inicio_da_janela_ate_a_primeira_peca(self):
        self.assertIn("entre 0 e 13000 ms", ea.problemas_da_cena("3", {"a": (13.0, 13.1, (0, 20))}, [])[0])

    def test_o_intervalo_conta_entre_duas_pecas_e_nao_so_da_borda(self):
        achados = ea.problemas_da_cena("3", {"a": (1.0, 1.1, (0, 20)), "b": (13.5, 13.6, (0, 20))}, [])
        self.assertIn("entre 1000 e 13500 ms", achados[0])


class LinhaDeComando(unittest.TestCase):
    def test_sai_com_1_na_palavra_cortada_e_0_na_inteira(self):
        with tempfile.TemporaryDirectory() as raiz:
            pasta = Path(raiz)
            (pasta / "entradas").mkdir()
            (pasta / "roteiro-parte-2.json").write_text(json.dumps({"cenas": {"2": {"falas": [{"texto": t} for t in FALAS]}}}), encoding="utf-8")
            (pasta / "entradas" / "cena-02.json").write_text(json.dumps(ENTRADAS), encoding="utf-8")
            (pasta / "janelas.json").write_text(json.dumps({"2": [[0.0, 10.0]]}), encoding="utf-8")
            inteiro, cortado = pasta / "i.ass", pasta / "c.ass"
            inteiro.write_text(ass(falado()), encoding="utf-8")
            cortado.write_text(ass(falado(sem=("agent",))), encoding="utf-8")
            with mock.patch("builtins.print"):
                self.assertEqual((ea.main(pasta, inteiro, pasta / "janelas.json"), ea.main(pasta, cortado, pasta / "janelas.json")), (0, 1))


if __name__ == "__main__":
    unittest.main()
