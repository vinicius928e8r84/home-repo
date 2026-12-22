import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import comando, final_blocos
from scripts.video.montar.base import ErroDeMontagem


def _parte_falsa(trab):
    return SimpleNamespace(
        trab=Path(trab),
        pd=SimpleNamespace(codificacao=SimpleNamespace(final_audio=["-c:a", "aac"])),
        rascunho=False,
    )


class TestTudoEmParalelo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.P = _parte_falsa(self.tmp.name)
        final_blocos._AUDIO_EM_VOO.clear()

    def _rodar(self, mapa, *, adiantar=None):
        def modulo(nome):
            if nome == "regras":
                return SimpleNamespace(regras=lambda P: False)
            if nome == "andamento":
                return SimpleNamespace(duracao_curta=lambda s: "0min00s")
            if nome == "final_blocos":
                return SimpleNamespace(
                    adiantar_audio=adiantar or (lambda P: None),
                    _aguardar_audio_em_voo=lambda P, pasta: None,
                )
            if nome == "previa":
                return SimpleNamespace(pasta_dos_blocos=lambda P: P.trab / "final-blocos")
            return mock.MagicMock()

        with mock.patch.object(comando, "_modulo", side_effect=modulo), \
             mock.patch.object(comando, "_etapas", return_value=tuple(mapa.items())), \
             mock.patch.object(comando, "dizer"):
            comando._tudo(self.P, seguir=False)

    def test_som_e_legendas_rodam_junto_com_clipes_e_final_espera_os_dois(self):
        eventos = []
        som_e_leg_iniciaram = threading.Barrier(3, timeout=5)
        som_liberado = threading.Event()
        adiantados = []
        registrar = eventos.append

        def etapa(nome, fn=lambda: None):
            return lambda: (registrar(f"ini:{nome}"), fn(), registrar(f"fim:{nome}"))

        mapa = {
            "plano": etapa("plano"),
            "geo": etapa("geo"),
            "video": etapa("video", lambda: som_e_leg_iniciaram.wait()),
            "legendas": etapa("legendas", lambda: som_e_leg_iniciaram.wait()),
            "som": etapa("som", lambda: (som_e_leg_iniciaram.wait(), som_liberado.wait(timeout=5))),
            "final": etapa("final"),
            "lista": etapa("lista"),
            "folha": etapa("folha"),
        }

        def liberar_som(P):
            adiantados.append(P)
            registrar("adiantar_audio")

        def soltar():
            while not {"fim:video", "fim:legendas"} <= set(eventos):
                threading.Event().wait(0.01)
            self.assertNotIn("ini:final", eventos)
            som_liberado.set()

        t = threading.Thread(target=soltar)
        t.start()
        try:
            self._rodar(mapa, adiantar=liberar_som)
        finally:
            som_liberado.set()
            t.join(timeout=5)

        self.assertLess(eventos.index("fim:plano"), eventos.index("ini:video"))
        self.assertLess(eventos.index("fim:geo"), eventos.index("ini:som"))
        self.assertLess(eventos.index("fim:geo"), eventos.index("ini:legendas"))
        self.assertLess(eventos.index("ini:som"), eventos.index("fim:video"))
        self.assertLess(eventos.index("ini:legendas"), eventos.index("fim:video"))
        self.assertLess(eventos.index("fim:som"), eventos.index("adiantar_audio"))
        self.assertLess(eventos.index("adiantar_audio"), eventos.index("ini:final"))
        self.assertLess(eventos.index("fim:legendas"), eventos.index("ini:final"))
        self.assertLess(eventos.index("fim:video"), eventos.index("ini:final"))
        self.assertEqual(len(adiantados), 1)

    def test_erro_no_som_derruba_render_sem_final_nem_audio(self):
        chamados = []
        adiantados = []

        def falha():
            raise ErroDeMontagem("pico 1.23: o limitador da voz nao segurou")

        mapa = {
            "plano": lambda: chamados.append("plano"),
            "geo": lambda: chamados.append("geo"),
            "video": lambda: chamados.append("video"),
            "legendas": lambda: chamados.append("legendas"),
            "som": falha,
            "final": lambda: chamados.append("final"),
            "lista": lambda: chamados.append("lista"),
            "folha": lambda: chamados.append("folha"),
        }
        with self.assertRaisesRegex(ErroDeMontagem, "pico 1.23: o limitador da voz nao segurou"):
            self._rodar(mapa, adiantar=adiantados.append)
        self.assertNotIn("final", chamados)
        self.assertEqual(adiantados, [])

    def test_erro_na_legenda_derruba_render_sem_final(self):
        chamados = []

        def falha():
            raise ErroDeMontagem("erro na legenda")

        mapa = {
            "plano": lambda: chamados.append("plano"),
            "geo": lambda: chamados.append("geo"),
            "video": lambda: chamados.append("video"),
            "legendas": falha,
            "som": lambda: chamados.append("som"),
            "final": lambda: chamados.append("final"),
            "lista": lambda: chamados.append("lista"),
            "folha": lambda: chamados.append("folha"),
        }
        with self.assertRaisesRegex(ErroDeMontagem, "erro na legenda"):
            self._rodar(mapa)
        self.assertNotIn("final", chamados)

    def test_audio_adiantado_e_reaproveitado_pelo_final(self):
        (self.P.trab / "som.wav").write_bytes(b"som")
        pasta = self.P.trab / "final-blocos"
        chamadas = []

        def rodar(cmd, **kw):
            chamadas.append(cmd)
            Path(cmd[-1]).write_bytes(b"aac")
            return SimpleNamespace(returncode=0)

        with mock.patch.object(final_blocos, "rodar", side_effect=rodar):
            fut = final_blocos.adiantar_audio(self.P, pasta)
            dest1 = fut.result()
            dest2 = final_blocos._audio_do_final(self.P, pasta)

        self.assertEqual(dest1, dest2)
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(final_blocos._AUDIO_EM_VOO, {})

    def test_audio_em_voo_sem_adiantar_executa_normal(self):
        (self.P.trab / "som.wav").write_bytes(b"som2")
        pasta = self.P.trab / "final-blocos"

        def rodar(cmd, **kw):
            Path(cmd[-1]).write_bytes(b"aac2")
            return SimpleNamespace(returncode=0)

        with mock.patch.object(final_blocos, "rodar", side_effect=rodar):
            dest = final_blocos._audio_do_final(self.P, pasta)

        self.assertTrue(dest.exists())

    def test_copia_da_parte_tem_os_tempos_do_padrao_pedido_e_nao_divide_estado(self):
        raiz = Path(self.tmp.name)
        lista = raiz / "p.json"
        lista.write_text(json.dumps({"saida": "s.mp4", "cenas": {"1": {}}, "trechos": [
            {"arquivo": "a.mp4", "inicio": 1, "fim": 11, "cena": 1}]}), encoding="utf-8")
        pedido = raiz / "padrao.json"
        pedido.write_text(json.dumps({"ritmo": {"pre": 0.3, "velocidade": 1.25}}), encoding="utf-8")
        P = comando._abrir(lista, raiz, {"padrao": str(pedido), "rascunho": True})
        a, b = comando._copia_da_parte(P), comando._copia_da_parte(P)
        self.assertEqual((P.trechos[0]["antes"], P.trechos[0]["velocidade"]), (0.3, 1.25))
        for nova in (a, b):
            self.assertEqual(nova.trechos, P.trechos)
            self.assertEqual((nova.saida, nova.rascunho), (P.saida, True))
            self.assertEqual(nova.pd.codificacao.final_video, P.pd.codificacao.final_video)
            self.assertIsNot(nova.trechos[0], P.trechos[0])
            self.assertIsNot(nova._medidas, P._medidas)
        self.assertIsNot(a.trechos[0], b.trechos[0])


if __name__ == "__main__":
    unittest.main()
