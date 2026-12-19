import functools
import http.server
import os
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jornada
import jornadas_lavish
import jornadas_paginas
import verificar
from playwright.sync_api import sync_playwright

QUADRO = Path(__file__).resolve().parents[4] / "scripts/video/dados_de_teste/votar/quadro.html"
JANELA = "<style>.janela{{width:400px;height:100px;overflow:hidden;font:20px/24px sans-serif}}</style><div class=janela><div class=rolo><span class=frase>{texto}</span></div></div>"


class QuietoHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def jornada_de_teste(pasta):
    (Path(pasta) / "evidencias").mkdir(parents=True, exist_ok=True)
    return jornada.Jornada("teste", {"raiz": str(pasta), "portas": {}})


class Portas(unittest.TestCase):
    def test_a_porta_escolhida_nunca_e_do_dono(self):
        with mock.patch("verificar.socket.socket") as soquete:
            soquete.return_value.__enter__.return_value.getsockname.side_effect = [("127.0.0.1", 4388), ("127.0.0.1", 8446), ("127.0.0.1", 41000)]
            self.assertEqual(verificar.porta_livre(), 41000)

    def test_recusa_porta_do_dono(self):
        for porta in jornada.VIVAS:
            with self.assertRaises(SystemExit):
                jornada.recusar_porta_viva(porta)
        jornada.recusar_porta_viva(41000)

    def test_porta_real_e_livre(self):
        self.assertNotIn(verificar.porta_livre(), jornada.VIVAS)


class Corrida(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(verificar, "RAIZ", Path(self.pasta.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.pasta.cleanup)

    def corrida_com_servidor(self):
        raiz = Path(self.pasta.name) / "c1"
        (raiz / "evidencias").mkdir(parents=True)
        (raiz / "evidencias" / "prova.png").write_bytes(b"x")
        (raiz / "kit").mkdir()
        filho = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(lambda: filho.poll() is None and os.killpg(filho.pid, signal.SIGKILL))
        verificar.gravar({"corrida": "c1", "raiz": str(raiz), "portas": {"lavish": 41001}, "pids": {"kit": filho.pid}})
        return raiz, filho

    def test_subir_recusa_corrida_que_ja_existe(self):
        (Path(self.pasta.name) / "c1").mkdir()
        with self.assertRaises(SystemExit) as erro:
            verificar.subir("c1", Path("."))
        self.assertIn("já existe", str(erro.exception))

    def test_limpar_mata_o_que_subiu_e_guarda_a_evidencia(self):
        raiz, filho = self.corrida_com_servidor()
        with mock.patch.object(verificar, "parar_lavish") as parar:
            self.assertEqual(verificar.limpar("c1"), 0)
        parar.assert_called_once()
        filho.wait(timeout=5)
        self.assertFalse((raiz / "kit").exists())
        self.assertTrue((raiz / "evidencias" / "prova.png").is_file())

    def test_limpar_nao_para_o_lavish_do_dono(self):
        raiz, _ = self.corrida_com_servidor()
        verificar.gravar({"corrida": "c1", "raiz": str(raiz), "portas": {"lavish": 4388}, "pids": {}})
        with mock.patch.object(verificar, "parar_lavish") as parar:
            verificar.limpar("c1")
        parar.assert_not_called()

    def test_mutante_limpar_com_servidor_que_nao_morre_sai_com_erro(self):
        raiz, _ = self.corrida_com_servidor()
        with mock.patch.object(verificar, "vivo", return_value=True), mock.patch.object(os, "killpg"):
            self.assertEqual(verificar.limpar("c1"), 1)

    def test_mutante_doctor_reprova_corrida_na_porta_do_dono(self):
        raiz, filho = self.corrida_com_servidor()
        verificar.gravar({"corrida": "c1", "raiz": str(raiz), "portas": {"lavish": 4388}, "pids": {"kit": filho.pid}})
        with mock.patch("builtins.print") as saida:
            self.assertEqual(verificar.doctor("c1"), 1)
        self.assertTrue(any("4388" in str(c) and "FALHOU" in str(c) for c in saida.call_args_list))

    def test_ler_corrida_que_nao_existe_diz_o_conserto(self):
        with self.assertRaises(SystemExit) as erro:
            verificar.ler("nada")
        self.assertIn("subir nada", str(erro.exception))


class Ambiente(unittest.TestCase):
    def test_o_lavish_e_os_dados_vao_para_a_pasta_da_corrida(self):
        env = jornada.ambiente_da_corrida({"raiz": "/tmp/verify-video/x", "portas": {"lavish": 41002}})
        self.assertEqual(env["LAVISH_AXI_PORT"], "41002")
        self.assertTrue(env["LAVISH_AXI_STATE_DIR"].startswith("/tmp/verify-video/x/"))
        self.assertTrue(env["VIDEO_DADOS"].startswith("/tmp/verify-video/x/"))

    def test_treino_so_existe_onde_o_codigo_existe(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertFalse(verificar.tem_treino(pasta))
            servidor = Path(pasta) / "scripts" / "video" / "prototipo_treino3" / "servidor.py"
            servidor.parent.mkdir(parents=True)
            servidor.write_text("")
            self.assertTrue(verificar.tem_treino(pasta))


class Veredito(unittest.TestCase):
    def test_pulada_sem_licenca_e_parcial_e_sai_diferente_de_zero(self):
        texto, saiu = verificar.veredito(0, [("treino", "sem o código")], ())
        self.assertEqual(texto, "RESULTADO: PARCIAL: treino pulada (sem o código)")
        self.assertEqual(saiu, 1)

    def test_pulada_permitida_passa(self):
        self.assertEqual(verificar.veredito(0, [("treino", "x")], ("treino",)), ("RESULTADO: tudo certo", 0))

    def test_licenca_de_outra_jornada_nao_vale(self):
        self.assertEqual(verificar.veredito(0, [("treino", "x")], ("kit",))[1], 1)

    def test_falha_ganha_da_pulada(self):
        self.assertEqual(verificar.veredito(2, [("treino", "x")], ("treino",)), ("RESULTADO: FALHOU (2)", 1))

    def test_a_jornada_do_treino_sem_codigo_fica_pulada_e_nao_ok(self):
        with tempfile.TemporaryDirectory() as pasta:
            j = jornada_de_teste(pasta)
            jornadas_paginas.treino(j, {"raiz": pasta, "portas": {}})
            self.assertEqual((j.falhas, len(j.puladas)), (0, 1))

    def test_treino_pedido_que_nao_subiu_falha(self):
        with tempfile.TemporaryDirectory() as pasta:
            j = jornada_de_teste(pasta)
            jornadas_paginas.treino(j, {"raiz": pasta, "portas": {}, "treino_codigo": "/x"})
            self.assertEqual((j.falhas, len(j.puladas)), (1, 0))


class FraseDaFaixa(unittest.TestCase):
    def medir(self, texto, largura=1920, altura=1080):
        with sync_playwright() as p:
            navegador = p.chromium.launch(args=jornada.ARGS_DO_NAVEGADOR)
            pagina = navegador.new_page()
            pagina.set_content(JANELA.format(texto=texto))
            medida = jornadas_paginas.medir_frase(pagina, largura, altura)
            navegador.close()
        return medida

    def test_frase_curta_cabe_em_uma_linha(self):
        medida = self.medir("a frase cabe")
        self.assertEqual(medida["linhas"], 1)
        self.assertFalse(medida["cortada"])

    def test_defeito_plantado_frase_em_duas_linhas_e_cortada_por_baixo(self):
        medida = self.medir("uma frase comprida demais para a janela " * 6)
        self.assertGreater(medida["linhas"], 1)
        self.assertTrue(medida["cortada"])


class FaixaServida(unittest.TestCase):
    def rodar(self, corpo):
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "faixa.html").write_text("<style>.janela{width:100vw;height:100vh;overflow:hidden}</style><div class=janela><span class=frase>" + corpo + "</span></div>", encoding="utf-8")
            servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietoHandler, directory=pasta))
            threading.Thread(target=servidor.serve_forever, daemon=True).start()
            self.addCleanup(servidor.shutdown)
            j = jornada_de_teste(Path(pasta) / "corrida")
            with sync_playwright() as p:
                navegador = p.chromium.launch(args=jornada.ARGS_DO_NAVEGADOR)
                jornadas_paginas.checar_frase_da_faixa(j, navegador, f"http://127.0.0.1:{servidor.server_port}")
                navegador.close()
            return j.falhas

    def test_frase_que_cabe_passa(self):
        self.assertEqual(self.rodar("uma frase curta"), 0)

    def test_defeito_plantado_frase_que_estoura_a_janela_falha_nas_duas_medidas(self):
        self.assertEqual(self.rodar("uma frase comprida demais para qualquer janela " * 40), 2)


class CartaoQueFalta(unittest.TestCase):
    def votar(self, html):
        with tempfile.TemporaryDirectory() as pasta:
            j = jornada_de_teste(pasta)
            arquivo = Path(pasta) / "pagina.html"
            arquivo.write_text(html, encoding="utf-8")
            with sync_playwright() as p:
                navegador = p.chromium.launch(args=jornada.ARGS_DO_NAVEGADOR)
                pagina = navegador.new_page()
                pagina.goto(arquivo.as_uri())
                jornadas_lavish.votar_na_pagina(j, pagina, "teste")
                navegador.close()
            return j.falhas

    def test_pagina_inteira_passa(self):
        self.assertEqual(self.votar(QUADRO.read_text(encoding="utf-8")), 0)

    def test_defeito_plantado_pagina_que_termina_depois_do_item_2_falha(self):
        html = QUADRO.read_text(encoding="utf-8").replace("if (atual >= ids.length)", "if (atual >= ids.length - 1)")
        self.assertEqual(self.votar(html), 2)


if __name__ == "__main__":
    unittest.main()
