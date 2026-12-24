import contextlib
import io
import os
import types
import unittest

from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import CHIEF, CrewCase


class RecarregaOCodigo(CrewCase):
    def setUp(self):
        super().setUp()
        self.add_worker()
        self.codigo = pasta_temporaria(self, "crew-codigo-")
        for nome in ("crew.py", "crew_vigia.py", "test_crew.py"):
            self.escrever(nome, "antes")
        self.crew.module("crew_recarga").PASTA = self.codigo
        self.mudar_na_volta = {}
        vigia = self.crew.module("crew_vigia")
        self.rodada_real = vigia.rodada
        self.voltas = 0

        def rodada_que_muda(*args):
            self.rodada_real(*args)
            self.voltas += 1
            if self.voltas in self.mudar_na_volta:
                self.escrever(self.mudar_na_volta[self.voltas], "depois de um git pull")

        vigia.rodada = rodada_que_muda
        self.religados = []
        self.crew.start_watcher = self.religar

    def escrever(self, nome, texto):
        with open(os.path.join(self.codigo, nome), "w", encoding="utf-8") as f:
            f.write(texto)

    def trava_livre(self):
        with open(os.path.join(self.state, "watch.lock"), "a+b") as trava:
            return self.crew.module("crew_fila").tentar_travar(trava)

    def religar(self, *args):
        self.religados.append(dict(args=args, trava_livre=self.trava_livre(), batida=os.path.exists(self.crew.HEARTBEAT)))
        return 4242

    def vigiar(self, voltas):
        args = types.SimpleNamespace(chief=CHIEF, every=0, stall=20, unstarted=4, rounds=voltas)
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_watch(args)

    def test_o_crew_py_mudou_o_vigia_sai_e_abre_um_so_com_o_codigo_novo(self):
        self.mudar_na_volta = {1: "crew.py"}
        resposta = self.vigiar(5)
        self.assertEqual(resposta["rounds"], 1)
        self.assertEqual(resposta["reload"], "the code changed")
        self.assertEqual(resposta["watcher"], 4242)
        self.assertEqual(self.religados, [dict(args=(CHIEF, 0, 20), trava_livre=True, batida=True)])

    def test_numa_maquina_o_vigia_novo_abre_como_o_spawn_abre(self):
        self.crew.module("crew_empurrar").destino = lambda: "vps"
        self.rodada_real = lambda *args: None
        self.crew.module("crew_frota").iniciar_vigia = lambda: self.religar() and "w9:p7"
        self.mudar_na_volta = {1: "crew.py"}
        resposta = self.vigiar(5)
        self.assertEqual(resposta["watcher"], "w9:p7")
        self.assertEqual(self.religados, [dict(args=(), trava_livre=True, batida=True)])

    def test_um_modulo_do_crew_mudou_tambem_recarrega(self):
        self.mudar_na_volta = {2: "crew_vigia.py"}
        resposta = self.vigiar(5)
        self.assertEqual(resposta["rounds"], 2)
        self.assertEqual(len(self.religados), 1)

    def test_o_modulo_dos_videos_mudou_tambem_recarrega(self):
        nome = os.path.join("video", "revisar", "sem_conferir.py")
        os.makedirs(os.path.join(self.codigo, "video", "revisar"))
        self.escrever(nome, "antes")
        self.mudar_na_volta = {1: nome}
        self.assertEqual(self.vigiar(5)["rounds"], 1)

    def test_sem_mudanca_o_vigia_segue_e_nao_abre_outro(self):
        self.assertEqual(self.vigiar(3), dict(ok=True, rounds=3))
        self.assertEqual(self.religados, [])

    def test_mudar_um_teste_nao_reinicia(self):
        self.mudar_na_volta = {1: "test_crew.py"}
        self.assertEqual(self.vigiar(3), dict(ok=True, rounds=3))
        self.assertEqual(self.religados, [])

    def test_sem_pasta_trocada_olha_o_codigo_de_verdade(self):
        recarga = self.crew.module("crew_recarga")
        recarga.PASTA = os.path.dirname(os.path.abspath(self.crew.__file__))
        nomes = {os.path.basename(caminho) for caminho in recarga.carimbos()}
        self.assertIn("crew.py", nomes)
        self.assertIn("crew_vigia.py", nomes)
        self.assertNotIn("test_crew.py", nomes)


if __name__ == "__main__":
    unittest.main()
