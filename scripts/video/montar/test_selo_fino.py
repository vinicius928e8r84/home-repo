import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import compor, selo as modulo
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.padrao import carregar
from scripts.video.montar.selo import PASTA, selo

COM_DONO = {"dono": [1, 2, 3, 4], "zoom_ok": True, "dx": 0, "dy": 0, "nota": 1}
SO_DO_DONO = {"limiar", "limiar_baixo", "alcance_do_cabelo", "alcance_da_mao", "alcance", "abrir", "area_minima", "engordar", "pena"}
SEM_DONO = dict(COM_DONO, dono=None)


def _P(raiz):
    video = Path(raiz) / "a.mp4"
    video.write_bytes(b"1234")
    pd = carregar()
    pd.revelacao = SimpleNamespace(duracao=0.4)
    return SimpleNamespace(pd=pd, raiz=raiz, fontes={0: SimpleNamespace(video=video)}, coberturas=[], motions=[{"els": []}], trechos=[{"inicio": 1.0, "fim": 9.0}],
                           cenas={0: {}}, telas=[{"zoom": "dono"}])


def _p(mot=False):
    return {"k": 0, "fonte": 0, "f0": 100, "n": 60, "t": 30.0, "zoom": 1.0, "cena": 0, "tela": 0, **({"mot": [0]} if mot else {})}


def _com(P, geo, pronto=None, mot=False):
    pilha = ExitStack()
    for nome, v in (("_geo", geo), ("_mapa_da_cena", pronto), ("_revelados", []), ("pintar_de", [])):
        pilha.enter_context(mock.patch.object(compor, nome, return_value=v))
    pilha.enter_context(mock.patch.object(compor, "chave_do_motion", return_value="m"))
    return pilha


class _Muda:
    def __init__(self, nome, extra):
        self.arq, self.extra = PASTA / f"{nome}.py", extra

    def __enter__(self):
        self.original = self.arq.read_bytes()
        self.arq.write_bytes(self.original + self.extra)
        modulo.versao_do_codigo.cache_clear()

    def __exit__(self, *a):
        self.arq.write_bytes(self.original)
        modulo.versao_do_codigo.cache_clear()


def _selo_de(P, geo, pronto=None, mot=False):
    with _com(P, geo, pronto, mot):
        return selo(P, _p(mot), None, compor.desenha_do_mapa(P, _p(mot)))


class TestSeloPorTipoDeClipe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.P = _P(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_comentario_e_espaco_em_nenhum_modulo_muda_o_selo(self):
        antes = _selo_de(self.P, COM_DONO, {"arquivo": "x"}, True)
        for nome in ("dono", "cursor", "compor", "revelacao", "motion_video", "mapa_pronto", "geo", "placa"):
            with _Muda(nome, b"\n\n# so um comentario   \n"):
                self.assertEqual(antes, _selo_de(self.P, COM_DONO, {"arquivo": "x"}, True), nome)

    def test_o_tipo_do_clipe_diz_o_que_sai_do_selo(self):
        self.assertEqual(compor.desenha_do_mapa(self._com(SEM_DONO, None, False), _p()), ("compor", "dono", "mapa_pronto", "motion_video"))
        self.assertEqual(compor.desenha_do_mapa(self._com(COM_DONO, {"a": 1}, True), _p(True)), ("compor", "revelacao"))

    def test_cena_com_camada_tira_a_revelacao_do_selo(self):
        self.P.cenas[0] = {"camada": {"cena": 1}}
        self.assertEqual(compor.desenha_do_mapa(self._com(SEM_DONO, None, False), _p()), ("compor", "dono", "revelacao", "motion_video"))

    def _com(self, geo, pronto, mot):
        self.enterContext(_com(self.P, geo, pronto, mot))
        return self.P

    def _muda_so(self, modulo_alterado, com, sem):
        for nome, (geo, pronto, mot), muda in ((" com", com, True), (" sem", sem, False)):
            antes = _selo_de(self.P, geo, pronto, mot)
            with _Muda(modulo_alterado, b"\n_MUDOU = 1\n"):
                depois = _selo_de(self.P, geo, pronto, mot)
            self.assertEqual(antes != depois, muda, modulo_alterado + nome)

    def test_dono_e_cursor_so_com_dono(self):
        self._muda_so("dono", (COM_DONO, None, False), (SEM_DONO, None, False))

    def test_revelacao_so_sem_mapa_pronto(self):
        self._muda_so("revelacao", (COM_DONO, None, False), (COM_DONO, {"a": 1}, False))

    def test_mapa_pronto_so_com_mapa_pronto(self):
        self._muda_so("mapa_pronto", (COM_DONO, {"a": 1}, False), (COM_DONO, None, False))

    def test_motion_video_so_com_motion(self):
        self._muda_so("motion_video", (COM_DONO, None, True), (COM_DONO, None, False))

    def test_o_que_todo_clipe_de_mapa_usa_muda_todos(self):
        for nome in ("compor", "geo", "placa", "fundo", "imagem", "base", "chave_relativa", "cursor"):
            for geo in (COM_DONO, SEM_DONO):
                antes = _selo_de(self.P, geo)
                with _Muda(nome, b"\n_MUDOU = 1\n"):
                    self.assertNotEqual(antes, _selo_de(self.P, geo), nome)


def _mais(valor):
    return [_mais(v) if isinstance(v, list) else v + 1 for v in valor]


@exige_numpy
class TestChaveSoComOQueOClipeUsa(unittest.TestCase):
    def setUp(self):
        self.P = _P("/tmp")

    def _chave(self, geo, campo=None, valor=None):
        P = _P("/tmp")
        if campo:
            setattr(P.pd.mapa, campo, valor)
        with _com(P, geo):
            return compor.chave_do_mapa(P, _p())

    def test_cada_campo_do_mapa_muda_a_chave_de_quem_o_usa(self):
        for campo, valor in vars(self.P.pd.mapa).items():
            novo = "outro" if isinstance(valor, str) else _mais(valor) if isinstance(valor, list) else valor + 1 if not hasattr(valor, "__dict__") else SimpleNamespace(**dict(vars(valor), claro=valor.claro + 1))
            sem_dono = campo in SO_DO_DONO
            self.assertNotEqual(self._chave(COM_DONO), self._chave(COM_DONO, campo, novo), campo)
            self.assertEqual(self._chave(SEM_DONO) == self._chave(SEM_DONO, campo, novo), sem_dono, campo)

    def test_os_campos_so_do_dono_existem_no_padrao_e_so_eles_saem(self):
        self.assertEqual(set(compor.SO_DO_DONO), SO_DO_DONO)
        self.assertLessEqual(SO_DO_DONO, set(vars(self.P.pd.mapa)))


if __name__ == "__main__":
    unittest.main()
