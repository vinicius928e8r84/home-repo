import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import pausa
    from scripts.video.conferir.base import PASSO_S, Relatorio

FRASE = "The prompt is not the factory, the repo is."
PALAVRAS = [{"palavra": p, "inicio": 1.0 + i * 0.2, "fim": 1.2 + i * 0.2} for i, p in enumerate(FRASE.split())]
FIM_DA_FRASE = PALAVRAS[-1]["fim"]
MARCA = [(2, "âncora", "the repo is.")]
JANELAS = {2: (0.0, 30.0)}


def som(*trechos):
    db = []
    for segundos, fala in trechos:
        db += [-20.0 if fala else -90.0] * round(segundos / PASSO_S)
    return np.array(db)


def com_pausa(segundos, antes=FIM_DA_FRASE, depois=2.0, buraco=None):
    meio = [(segundos, False)] if buraco is None else [(segundos / 2 - buraco / 2, False), (buraco, True), (segundos / 2 - buraco / 2, False)]
    return som((antes, True), *meio, (depois, True))


def conferir(db, marcas=MARCA, palavras=PALAVRAS, parte=True):
    c = SimpleNamespace(rel=Relatorio(), parte=object() if parte else None, db=lambda: db)
    with mock.patch.object(pausa, "marcas_do_roteiro", return_value=marcas), mock.patch.object(pausa, "janelas_das_cenas", return_value=JANELAS):
        pausa.conferir_pausa(c, {"palavras": palavras})
    return c.rel.itens[0]


@exige_numpy
class PausaDepoisDaAncora(unittest.TestCase):
    def test_pausa_de_meio_segundo_passa(self):
        for segundos in (0.5, 0.55, 1.2):
            with self.subTest(segundos):
                self.assertEqual(conferir(com_pausa(segundos))["estado"], "ok")

    def test_pausa_curta_reprova_e_diz_o_tempo_e_a_frase(self):
        item = conferir(com_pausa(0.3))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("pausa de 0.30 s", item["detalhes"][0])
        self.assertIn("cena 2, âncora “the repo is.”", item["detalhes"][0])
        self.assertIn("em 00:02.", item["detalhes"][0])

    def test_pausa_um_pouco_abaixo_do_minimo_reprova(self):
        self.assertEqual(conferir(com_pausa(0.45))["estado"], "falha")

    def test_piada_segue_a_mesma_regra(self):
        item = conferir(com_pausa(0.3), marcas=[(2, "piada", "the repo is.")])
        self.assertEqual(item["estado"], "falha")
        self.assertIn("piada", item["detalhes"][0])

    def test_estalo_curto_no_silencio_nao_conta_como_fala(self):
        self.assertEqual(conferir(com_pausa(0.7, buraco=0.01))["estado"], "ok")

    def test_fala_no_meio_da_pausa_encurta_a_pausa(self):
        self.assertEqual(conferir(com_pausa(0.9, buraco=0.2))["estado"], "falha")

    def test_pausa_no_fim_do_video_conta_ate_o_fim_do_som(self):
        self.assertEqual(conferir(som((FIM_DA_FRASE, True), (0.8, False)))["estado"], "ok")
        self.assertEqual(conferir(som((FIM_DA_FRASE, True), (0.2, False)))["estado"], "falha")

    def test_ultima_palavra_diferente_nao_acha_a_frase_mesmo_com_as_outras_iguais(self):
        ouvidas = [{"palavra": p, "inicio": 1.0 + i * 0.2, "fim": 1.2 + i * 0.2} for i, p in enumerate("factory the repo banana".split())]
        item = conferir(com_pausa(1.0, antes=1.8), marcas=[(2, "âncora", "factory, the repo is.")], palavras=ouvidas)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("não achei o fim dela", item["detalhes"][0])

    def ouvidas(self, texto):
        return [{"palavra": p, "inicio": 1.0 + i * 0.2, "fim": 1.2 + i * 0.2} for i, p in enumerate(texto.split())]

    def test_metade_das_ultimas_palavras_certas_acha_a_frase_e_menos_que_isso_nao(self):
        marcas = [(2, "âncora", "factory, the repo is.")]
        achou = conferir(com_pausa(1.0, antes=1.8), marcas=marcas, palavras=self.ouvidas("banana apple repo is"))
        perdeu = conferir(com_pausa(1.0, antes=1.8), marcas=marcas, palavras=self.ouvidas("banana apple pear is"))
        self.assertEqual(achou["estado"], "ok")
        self.assertEqual(perdeu["estado"], "falha")

    def test_fala_que_passa_um_pouco_do_fim_marcado_pela_transcricao_conta_como_fala(self):
        self.assertEqual(conferir(com_pausa(0.6, antes=FIM_DA_FRASE + 0.2))["estado"], "ok")
        self.assertEqual(conferir(com_pausa(0.3, antes=FIM_DA_FRASE + 0.2))["estado"], "falha")

    def test_frase_que_nao_esta_no_video_reprova(self):
        item = conferir(com_pausa(1.0), marcas=[(2, "âncora", "nothing like it at all")])
        self.assertEqual(item["estado"], "falha")
        self.assertIn("não achei o fim dela", item["detalhes"][0])

    def test_palavra_de_outra_cena_nao_vale(self):
        with mock.patch.object(pausa, "janelas_das_cenas", return_value={2: (10.0, 20.0)}):
            c = SimpleNamespace(rel=Relatorio(), parte=object(), db=lambda: com_pausa(1.0))
            with mock.patch.object(pausa, "marcas_do_roteiro", return_value=MARCA):
                pausa.conferir_pausa(c, {"palavras": PALAVRAS})
        self.assertEqual(c.rel.itens[0]["estado"], "falha")

    def test_sem_marca_no_roteiro_fica_como_nao_medida(self):
        item = conferir(com_pausa(0.3), marcas=[])
        self.assertEqual(item["estado"], "sem medida")
        self.assertIn("ancoras", item["texto"])

    def test_sem_lista_de_cortes_fica_como_nao_medida(self):
        self.assertEqual(conferir(com_pausa(0.3), parte=False)["estado"], "sem medida")

    def test_marca_sem_palavra_reprova(self):
        self.assertEqual(conferir(com_pausa(1.0), marcas=[(2, "âncora", "...")])["estado"], "falha")


if __name__ == "__main__":
    unittest.main()
