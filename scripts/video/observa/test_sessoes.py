import json
import os
import tempfile
import unittest

from scripts.video.observa import exemplo, sessoes


class Classificar(unittest.TestCase):
    def test_worker_listado_vai_para_a_parte_e_a_etapa(self):
        achado = sessoes.classificar(exemplo.ATRIBUICOES, "home-edicao-a", None)
        self.assertEqual(achado, {"destino": "parte", "parte": 2, "etapa": "edicao"})

    def test_prefixo_de_ferramenta_fica_fora_das_partes(self):
        self.assertEqual(sessoes.classificar(exemplo.ATRIBUICOES, "home-trava999", "video"), {"destino": "ferramenta"})

    def test_worker_de_video_sem_atribuicao_aparece_como_tal(self):
        self.assertEqual(sessoes.classificar(exemplo.ATRIBUICOES, "home-novo", "video"), {"destino": "sem"})

    def test_worker_de_outra_frente_nao_entra(self):
        self.assertIsNone(sessoes.classificar(exemplo.ATRIBUICOES, "pm-algo", "perpetualminer"))

    def test_o_arquivo_do_repo_so_usa_etapas_validas_e_nao_repete_worker_em_ferramenta(self):
        dados = sessoes.carregar_atribuicoes()
        for nome, destino in dados["workers"].items():
            self.assertIn(destino["etapa"], sessoes.ETAPAS, nome)
            self.assertGreaterEqual(destino["parte"], 1, nome)
            self.assertFalse(any(nome.startswith(p) for p in dados["ferramenta"]), nome)


class Levantar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.estado = exemplo.estado(
            pasta.name,
            [exemplo.metrica("home-edicao-a", "t1", minutos=30), exemplo.metrica("home-edicao-a", "t1", minutos=30), exemplo.metrica("home-trava1", "t2"),
             exemplo.metrica("home-novo", "t3"), exemplo.metrica("pm-algo", "t4")],
            {"home-novo": "video", "pm-algo": "outra"})

    def test_mesma_sessao_gravada_duas_vezes_conta_uma(self):
        achadas, _ = sessoes.levantar(self.estado, exemplo.ATRIBUICOES, exemplo.TABELA)
        self.assertEqual([s["worker"] for s in achadas if s["destino"] == "parte"], ["home-edicao-a"])

    def test_tokens_horas_e_custo_da_sessao(self):
        achadas, _ = sessoes.levantar(self.estado, exemplo.ATRIBUICOES, exemplo.TABELA)
        edicao = next(s for s in achadas if s["worker"] == "home-edicao-a")
        self.assertEqual((edicao["tokens"], edicao["horas"], edicao["etapa"]), (1000, 0.5, "edicao"))
        self.assertEqual(edicao["custo"]["usd"], round((100 * 5 + 200 * 25 + 300 * 5 * 0.1 + 400 * 5 * 1.25) / 1_000_000, 4))

    def test_worker_atribuido_sem_medida_e_listado(self):
        _, sem_medida = sessoes.levantar(self.estado, exemplo.ATRIBUICOES, exemplo.TABELA)
        self.assertEqual(sem_medida, ["home-edicao-b", "home-roteiro-a"])

    def test_destinos_de_cada_worker(self):
        achadas, _ = sessoes.levantar(self.estado, exemplo.ATRIBUICOES, exemplo.TABELA)
        self.assertEqual(sorted((s["worker"], s["destino"]) for s in achadas),
                         [("home-edicao-a", "parte"), ("home-novo", "sem"), ("home-trava1", "ferramenta")])

    def test_todas_as_sessoes_traz_tambem_os_outros_repos(self):
        self.assertEqual(len(sessoes.todas_as_sessoes(self.estado, exemplo.TABELA)), 4)


class Leitura(unittest.TestCase):
    def test_arquivo_ausente_ou_quebrado_nao_derruba(self):
        with tempfile.TemporaryDirectory() as pasta:
            quebrado = os.path.join(pasta, "q.jsonl")
            with open(quebrado, "w", encoding="utf-8") as arquivo:
                arquivo.write('{"a": 1}\nnão é json\n[1]\n')
            self.assertEqual(sessoes.ler_jsonl(quebrado), [{"a": 1}])
            self.assertEqual(sessoes.ler_jsonl(os.path.join(pasta, "x")), [])
            self.assertEqual(sessoes.ler_json(quebrado), {})
            with open(os.path.join(pasta, "lista.json"), "w", encoding="utf-8") as arquivo:
                json.dump([1], arquivo)
            self.assertEqual(sessoes.ler_json(os.path.join(pasta, "lista.json")), {})


if __name__ == "__main__":
    unittest.main()
