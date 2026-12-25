import os
import types
import unittest.mock
from pathlib import Path

from scripts.test_crew import CrewCase

VOZ = "pessoal/voz/perfil.md"


class PedidoDeRoteiroCitaAVoz(CrewCase):
    def setUp(self):
        super().setUp()
        self.pessoal = Path(self.tmp, "pessoal")
        (self.pessoal / "voz").mkdir(parents=True)
        (self.pessoal / "voz/perfil.md").write_text("voz", encoding="utf-8")
        ambiente = unittest.mock.patch.dict(os.environ, HOME_PESSOAL=str(self.pessoal))
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def spawn(self, task, request="do it", context=None, tipo=None):
        args = types.SimpleNamespace(repo="Test", task=task, type=tipo, model=None, request=request, request_file=None, done="done",
            context=context, host="local", start_timeout=5, prompt_timeout=10, dry_run=False)
        return self.crew.cmd_spawn(args)

    def test_mutante_roteiro_mapa_de_fala_e_treino_sem_a_voz_sao_recusados(self):
        for tarefa in ("roteiro", "roteiro-parte-3", "mapa-de-fala", "mapa-de-fala-2", "treino", "novo-treino"):
            with self.subTest(tarefa), self.assertRaises(self.crew.Fail) as caught:
                self.spawn(tarefa)
            self.assertEqual(caught.exception.step, "voz")
            self.assertIn(VOZ, str(caught.exception))
        self.assertEqual(self.herdr.launched, {})
        self.caso_palavra_inteira_tipo_contexto_e_citacao()

    def caso_palavra_inteira_tipo_contexto_e_citacao(self):
        voz = self.crew.module("crew_voz")
        voz.recusar_sem_a_voz("roteiro233", "implement", "do it", None)
        voz.recusar_sem_a_voz("job", "implement", "write the roteiro", None)
        voz.recusar_sem_a_voz("roteiro", "implement", "Read %s" % VOZ, None)
        voz.recusar_sem_a_voz("roteiro", "implement", "do it", ["x", VOZ])
        voz.recusar_sem_a_voz("job", "implement", "do it", None)
        for tipo in ("treino", "mapa-de-fala"):
            with self.assertRaises(self.crew.Fail):
                voz.recusar_sem_a_voz("job", tipo, "do it", ["x"])
        with self.assertRaises(self.crew.Fail):
            voz.recusar_sem_a_voz("roteiro", "implement", "cite conteudo/outra-voz.md", ["x"])

    def test_sem_o_arquivo_na_pasta_pessoal_o_spawn_para_e_diz_o_caminho(self):
        (self.pessoal / "voz/perfil.md").unlink()
        with self.assertRaises(self.crew.Fail) as caught:
            self.spawn("roteiro", request="Read %s" % VOZ)
        self.assertEqual(caught.exception.step, "voz")
        self.assertIn(str(self.pessoal / "voz/perfil.md"), str(caught.exception))
        self.assertTrue(self.spawn("job")["ok"])

    def test_o_tipo_do_worker_tambem_conta(self):
        voz = self.crew.module("crew_voz")
        with self.assertRaises(self.crew.Fail):
            voz.recusar_sem_a_voz("job", "roteiro", "do it", None)
        voz.recusar_sem_a_voz("job", "implement", "do it", None)

    def test_citando_o_arquivo_no_brief_ou_no_contexto_o_spawn_passa(self):
        self.assertTrue(self.spawn("roteiro", request="Write it. Read %s first." % VOZ)["ok"])
        self.assertTrue(self.spawn("treino", context=[VOZ])["ok"])

    def test_pasta_com_outro_nome_passa_citando_o_caminho_que_a_recusa_pede(self):
        outra = Path(self.tmp, "particular")
        self.pessoal.rename(outra)
        with unittest.mock.patch.dict(os.environ, HOME_PESSOAL=str(outra)):
            self.assertTrue(self.spawn("roteiro", request="Read %s first." % (outra / "voz/perfil.md").as_posix())["ok"])

    def test_tarefa_de_codigo_que_so_cita_a_palavra_ou_cola_digito_passa(self):
        self.assertTrue(self.spawn("roteiro233-234")["ok"])
        self.assertTrue(self.spawn("roteiros")["ok"])
        self.assertTrue(self.spawn("job", request="Fix the roteiro checker")["ok"])
