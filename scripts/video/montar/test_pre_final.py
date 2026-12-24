import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import comando, pre_voo
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_aceleracao import _P
from scripts.video.tela import nome as nome_na_tela


@exige_numpy
class PreFinal(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.p = _P(1.09, 1.09)
        self.p.trab = Path(pasta.name)

    def medir(self, fim=1.5, pulo=False):
        import numpy as np
        from scripts.video.conferir import base, bordas, som

        taxa = base.TAXA
        x = np.zeros(4 * taxa)
        for a, b in [(0.5, fim), (2.5, 3.5)]:
            i, j = int(a * taxa), int(b * taxa)
            x[i:j] = 0.3 * np.sin(np.arange(j - i) * 0.03)
        if pulo:
            x[2 * taxa:2 * taxa + 2400] = 0.95
        trechos = [dict(k=k, num=k + 1, cena=1, t0=2*k, t1=2*k+2, emenda=".", internos=[], continua=False) for k in range(2)]
        with mock.patch.object(base, "decodificar_som", return_value=np.column_stack((x, x))), \
             mock.patch.object(bordas, "trocas_de_cena", return_value=[]), \
             mock.patch.object(bordas, "trechos_no_video", return_value=trechos), \
             mock.patch.object(som, "trechos_no_video", return_value=trechos):
            return pre_voo.avisos_do_som(self.p)

    def test_som_limpo(self):
        self.assertEqual(self.medir(), {"folga antes": [], "folga depois": [], "emendas": []})

    def test_folga_curta(self):
        self.assertIn("trecho 1", self.medir(fim=1.99)["folga depois"][0])

    def test_pulo_na_emenda(self):
        self.assertIn("estalo", self.medir(pulo=True)["emendas"][0])

    def test_avisa_antes_do_final_sem_impedir_render(self):
        from scripts.video.montar import final

        self.p.trechos[1]["velocidade"] = 1.5
        (self.p.trab / "legendas.ass").write_text("Dialogue: 0,0:00:00.00,0:00:01.00,Fala,,0,0,0,,são 200\n", encoding="utf-8")
        def render(P):
            return json.loads((P.trab / "pre-final.json").read_text(encoding="utf-8"))

        with mock.patch.object(pre_voo, "avisos_do_som", side_effect=OSError("sem som")), \
             mock.patch.object(pre_voo, "dizer") as dizer, mock.patch.object(final, "final", side_effect=render) as fim:
            dict(comando._etapas(self.p))["final"]()
            fim.assert_called_once_with(self.p)
            self.assertIn("200", str(dizer.call_args_list))
            avisos = render(self.p)
            self.assertIn("200", avisos["número sem destaque"][0])
            self.assertIn("1.50", avisos["aceleração"][0])
            self.assertEqual(avisos["som não medido"], ["sem som"])

    def test_mutante_o_montar_procura_o_nome_e_diz_quando_nao_procurou(self):
        casos = (({"return_value": ["trecho 7"]}, "nome na tela", "trecho 7"),
                 ({"side_effect": nome_na_tela.SemLeitura("sem a lista")}, "nome na tela não procurado", "sem a lista"))
        for troca, chave, texto in casos:
            with mock.patch.object(pre_voo, "avisos_do_som", return_value={}), mock.patch.object(nome_na_tela, "achados_da_parte", **troca), \
                 mock.patch.object(pre_voo, "dizer") as dizer:
                pre_voo.pre_final(self.p)
            self.assertIn(f"({chave}): {texto}", str(dizer.call_args_list))
            self.assertEqual(json.loads((self.p.trab / "pre-final.json").read_text(encoding="utf-8"))[chave], [texto])

    def test_mutante_o_preparar_le_a_tela_so_das_gravacoes_que_transcreveu(self):
        from scripts.video.montar import preparar

        nova, antiga = SimpleNamespace(nome="nova"), SimpleNamespace(nome="antiga")
        p = SimpleNamespace(cfg={}, fontes={"nova": nova, "antiga": antiga}, raiz=self.p.trab)
        with mock.patch.object(preparar, "_preparar_uma", side_effect=lambda P, f, de: f is nova), mock.patch.object(preparar, "_transcrever"), \
             mock.patch.object(preparar, "dizer"), mock.patch.object(nome_na_tela, "ler_as_que_chegaram") as leu:
            preparar.preparar(p)
        self.assertEqual(leu.call_args.args[0], [nova])
