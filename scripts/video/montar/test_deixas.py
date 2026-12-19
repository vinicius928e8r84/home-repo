import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _pal(texto, t0=10.0, passo=0.5):
    return [{"t": t0 + i * passo, "e": t0 + i * passo + 0.4, "w": w, "k": 0, "cena": 1} for i, w in enumerate(texto.split())]


def _etiqueta(na, **mais):
    return {"tipo": "etiqueta", "texto": "x", "x": 1, "y": 2, "na": na, **mais}


def _contexto():
    return (_pal("An issue, a label, a clock."), {1: 10.0}, {1: 20.0}, [])


def _P():
    return SimpleNamespace(pd=_pd(), cfg={}, trechos=[], motions=[])


@exige_numpy
class DeixasInvalidas(unittest.TestCase):
    def _erro(self, pedidos):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.motion_plano import _resolver_todos
        with self.assertRaises(ErroDeMontagem) as achado:
            _resolver_todos(_P(), pedidos, _contexto())
        return str(achado.exception)

    def test_mutante_todas_as_deixas_invalidas_saem_de_uma_vez(self):
        erro = self._erro([{"nome": "a", "cena": 1, "elementos": [_etiqueta("a cron job"), _etiqueta("a label"), _etiqueta("a unicorn", pulsos=["a pony"])]},
                           {"nome": "b", "cena": 1, "de": "a ghost", "elementos": [_etiqueta("a clock", sai="a yeti")]}])
        for deixa in ("a cron job", "a unicorn", "a pony", "a ghost", "a yeti"):
            self.assertIn(f"a deixa {deixa!r} nao e dita", erro)
        self.assertNotIn("a label", erro)
        self.assertIn("5 erros nos motions", erro)

    def test_o_motion_valido_junto_do_invalido_nao_esconde_o_erro(self):
        erro = self._erro([{"nome": "bom", "cena": 1, "elementos": [_etiqueta("a label")]}, {"nome": "ruim", "cena": 1, "elementos": [_etiqueta("a cron job")]}])
        self.assertIn("motion ruim", erro)
        self.assertNotIn("erros nos motions", erro)

    def test_deixa_boa_fora_da_janela_tambem_entra_na_lista(self):
        erro = self._erro([{"nome": "a", "cena": 1, "ate": {"na": "An issue", "fim": True}, "elementos": [_etiqueta("a clock"), _etiqueta("a cron job")]}])
        self.assertIn("cai fora da janela", erro)
        self.assertIn("a cron job", erro)

    def test_tudo_valido_resolve_sem_erro(self):
        from scripts.video.montar.motion_plano import _resolver_todos
        feitos = _resolver_todos(_P(), [{"nome": "a", "cena": 1, "elementos": [_etiqueta("a label"), _etiqueta("a clock")]}], _contexto())
        self.assertEqual([len(m["els"]) for m in feitos], [2])


if __name__ == "__main__":
    unittest.main()
