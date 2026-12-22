import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from scripts.video.montar.exige_numpy import exige_numpy


def _padrao(**trocas):
    from scripts.video.montar import padrao
    pd = padrao.carregar()
    for caminho, valor in trocas.items():
        *pais, folha = caminho.split("__")
        alvo = pd
        for nome in pais:
            alvo = getattr(alvo, nome)
        setattr(alvo, folha, valor)
    return pd


def _parte_vazia(pd, cfg=None):
    from scripts.video.montar.parte import Parte
    P = Parte.__new__(Parte)
    P.pd, P.cfg, P.telas = pd, cfg or {}, {"camera": {"zoom": "quadro"}}
    P.fonte = lambda video: SimpleNamespace(nome="a")
    return P


@exige_numpy
class TrechoDaParte(unittest.TestCase):
    BRUTO = {"arquivo": "a.mp4", "cena": 1, "inicio": 1.0, "fim": 2.0}

    def test_trecho_sem_antes_recebe_o_pre_do_padrao(self):
        self.assertEqual(_parte_vazia(_padrao())._trecho(0, dict(self.BRUTO), None)["antes"], 0.10)
        self.assertEqual(_parte_vazia(_padrao(ritmo__pre=0.2))._trecho(0, dict(self.BRUTO), None)["antes"], 0.2)

    def test_antes_dado_no_trecho_vale_mais_que_o_padrao(self):
        self.assertEqual(_parte_vazia(_padrao())._trecho(0, {**self.BRUTO, "antes": 0.05}, None)["antes"], 0.05)

    def test_inicio_fixo_e_fala_fim_chegam_ao_trecho(self):
        t = _parte_vazia(_padrao())._trecho(0, {**self.BRUTO, "inicio_fixo": True, "fala_fim": 1.8}, None)
        self.assertEqual((t["inicio_fixo"], t["fala_fim"]), (True, 1.8))
        t = _parte_vazia(_padrao())._trecho(0, dict(self.BRUTO), None)
        self.assertEqual((t["inicio_fixo"], t["fala_fim"]), (False, None))

    def test_ajustes_trocam_campos_do_trecho(self):
        P = _parte_vazia(_padrao(), {"ajustes": [{"trecho": 2, "inicio": 5.0, "muda": {"fim": 7.5, "fala_fim": 7.2}}]})
        usados = [{"inicio": 1.0, "fim": 2.0}, {"inicio": 5.0, "fim": 7.0}]
        P._ajustar(usados)
        self.assertEqual((usados[1]["fim"], usados[1]["fala_fim"], usados[0]["fim"]), (7.5, 7.2, 2.0))

    def test_ajuste_de_trecho_que_mudou_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        P = _parte_vazia(_padrao(), {"ajustes": [{"trecho": 1, "inicio": 4.0, "muda": {"fim": 3.0}}]})
        with self.assertRaises(ErroDeMontagem):
            P._ajustar([{"inicio": 1.0, "fim": 2.0}])


@exige_numpy
class PlanoDoPadrao(unittest.TestCase):
    def _P(self, pd, trechos, medidas, db=None):
        import numpy as np
        fonte = SimpleNamespace(db=np.array([] if db is None else db, dtype=np.float32), limiar=-40.0)
        return SimpleNamespace(pd=pd, trechos=trechos, medida=lambda t: medidas[t["i"]], fontes={"f": fonte}, palavras_do=lambda t: t["ws"])

    def _t(self, i, **mais):
        return {"i": i, "emenda": ".", "fixa": False, "inicio": 10.0, "fim": 12.0, "antes": 0.05, "fonte": "f", "ws": [], **mais}

    def test_emenda_antes_vem_do_padrao_so_depois_de_emenda_solta(self):
        from scripts.video.montar.plano import _comeco
        ant = {"colada": False, "fim_som": 11.0}
        m = {"ini_som": 10.5, "som_antes": 9.0, "ini_fixo": False}
        trechos = [self._t(0, emenda=",", fim=10.99), self._t(1)]
        for emenda_antes, esperado in ((0.15, 10.35), (0.25, 10.25)):
            P = self._P(_padrao(ritmo__emenda_antes=emenda_antes), trechos, [ant, m])
            self.assertAlmostEqual(_comeco(P, 1, P.trechos[1])[0], esperado)
        P = self._P(_padrao(), [self._t(0), self._t(1)], [ant, m])
        self.assertAlmostEqual(_comeco(P, 1, P.trechos[1])[0], 10.45)

    def test_emenda_solta_so_com_virgula_sem_borda_fixa_e_fim_perto_do_som(self):
        from scripts.video.montar.plano import emenda_solta
        m = {"colada": False, "fim_som": 11.0}
        casos = ((dict(emenda=",", fim=10.99), True), (dict(emenda=",", fim=10.99, fixa=True), False), (dict(emenda=",", fim=10.0), False),
                 (dict(emenda=".", fim=10.99), False))
        for mais, esperado in casos:
            P = self._P(_padrao(), [self._t(0, **mais)], [m])
            self.assertIs(emenda_solta(P, P.trechos[0]), esperado)
        P = self._P(_padrao(), [self._t(0, emenda=",", fim=10.99)], [{**m, "colada": True}])
        self.assertFalse(emenda_solta(P, P.trechos[0]))

    def test_inicio_fixo_segura_o_som_no_inicio_da_lista_e_a_folga_vem_de_tom(self):
        from scripts.video.montar.plano import _comeco
        for fixo, tom in ((False, None), (True, 10.4)):
            m = {"ini_som": 10.5, "som_antes": 9.0, "ini_fixo": fixo}
            P = self._P(_padrao(), [self._t(0, inicio=10.4, antes=0.15)], [m])
            a, pre, tom_antes = _comeco(P, 0, P.trechos[0])
            self.assertAlmostEqual(a, 10.35)
            self.assertAlmostEqual(pre, 0.15)
            self.assertEqual(tom_antes, tom)

    def test_folga_e_fim_de_cena_vem_do_padrao(self):
        from scripts.video.montar.plano import _fim
        m = {"fim_som": 11.0, "som_depois": 20.0, "colada": False}
        P = self._P(_padrao(ritmo__folga=0.5), [self._t(0), self._t(1)], [m, m])
        self.assertAlmostEqual(_fim(P, 0, P.trechos[0])[0], 11.5)
        P = self._P(_padrao(ritmo__fim_de_cena=0.4), [self._t(0, emenda="#"), self._t(1)], [m, m])
        self.assertAlmostEqual(_fim(P, 0, P.trechos[0])[0], 11.55)

    def _cortes(self, pd, palavra):
        from scripts.video.montar.plano import _cortes_internos
        db = [-20.0] * 100 + [-60.0] * 50 + [-20.0] * 100
        t = self._t(0, ws=[{"s": 0.2, "e": 0.9, "w": palavra}])
        P = self._P(pd, [t], [], db)
        return _cortes_internos(P, t, {"fim_som": 2.5}, (0.0, 2.5))

    def test_pausa_de_hesitacao_vem_do_padrao(self):
        (ini, fim, tipo), = self._cortes(_padrao(ritmo__hesitacao_depois=0.1, ritmo__hesitacao_antes=0.2), "well")
        self.assertEqual(tipo, "h")
        self.assertAlmostEqual(ini, 1.1)
        self.assertAlmostEqual(fim, 1.3)

    def test_pausa_de_fim_de_frase_vem_do_padrao(self):
        (ini, fim, tipo), = self._cortes(_padrao(ritmo__frase_depois=0.25, ritmo__frase_antes=0.1), "done.")
        self.assertEqual(tipo, "f")
        self.assertAlmostEqual(ini, 1.25)
        self.assertAlmostEqual(fim, 1.4)

    def test_depois_de_pergunta_a_pausa_fica_maior(self):
        (ini, fim, tipo), = self._cortes(_padrao(ritmo__frase_depois=0.25, ritmo__frase_antes=0.1, ritmo__folga_pergunta=0.3, ritmo__pre_pergunta=0.1), "ready?")
        self.assertEqual(tipo, "f")
        self.assertAlmostEqual(ini, 1.3)
        self.assertAlmostEqual(fim, 1.4)
        self.assertEqual(self._cortes(_padrao(ritmo__folga_pergunta=0.5, ritmo__pre_pergunta=0.2), "ready?"), [])

    def test_hesitacao_que_ja_cabe_no_resto_nao_e_cortada(self):
        self.assertEqual(self._cortes(_padrao(ritmo__hesitacao_depois=0.3, ritmo__hesitacao_antes=0.3), "well"), [])

    def test_pausa_curta_depois_de_fim_de_frase_nao_corta(self):
        self.assertEqual(self._cortes(_padrao(ritmo__frase_depois=0.4, ritmo__frase_antes=0.1), "done."), [])


@exige_numpy
class MedidaDoPadrao(unittest.TestCase):
    def _db(self):
        import numpy as np
        db = np.full(500, -60.0, dtype=np.float32)
        db[100:200] = -20.0
        db[260:300] = -20.0
        return db

    def test_fala_fim_dado_a_mao_manda_mais_que_as_palavras(self):
        from scripts.video.montar.medida import fim_da_fala
        ws = [{"s": 1.0, "e": 2.9}]
        self.assertEqual(fim_da_fala(self._db(), -40.0, {"fala_fim": 2.3, "fim": 3.0}, ws)[0], 2.0)
        self.assertEqual(fim_da_fala(self._db(), -40.0, {"fala_fim": None, "fim": 3.0}, ws)[0], 3.0)
        db = self._db()
        db[280:285] = -60.0
        self.assertEqual(fim_da_fala(db, -40.0, {"fala_fim": 2.7, "fim": 3.0}, ws)[0], 2.8)
        self.assertEqual(fim_da_fala(db, -40.0, {"fala_fim": None, "fim": 3.0}, ws)[0], 3.0)

    def test_inicio_fixo_dado_a_mao_marca_o_inicio_como_fixo(self):
        from scripts.video.montar.medida import inicio_da_fala
        ws = [{"s": 1.0, "e": 1.5}]
        self.assertTrue(inicio_da_fala(self._db(), -40.0, {"inicio": 1.0, "inicio_fixo": True}, ws)[2])
        self.assertFalse(inicio_da_fala(self._db(), -40.0, {"inicio": 1.0, "inicio_fixo": False}, ws)[2])


@exige_numpy
class TomDeSalaNoSom(unittest.TestCase):
    SR = 48000

    def _cena(self, **trocas):
        import numpy as np
        mic = np.full(20 * self.SR, 50, dtype=np.int16)
        mic[:5 * self.SR] = 8000
        db = np.full(2000, -60.0, dtype=np.float32)
        db[:500] = -20.0
        fonte = SimpleNamespace(db=db, limiar=-40.0, nome="a")
        P = SimpleNamespace(pd=_padrao(**trocas), fontes={"a": fonte})
        peca = {"fonte": "a", "f0": 0, "n": 30, "tom": 0.5, "k": 0}
        return P, peca, mic

    def test_peca_com_tom_troca_o_resto_pela_sala(self):
        from scripts.video.montar.som import _peca_de_voz
        P, peca, mic = self._cena()
        x = _peca_de_voz(P, peca, mic)
        self.assertAlmostEqual(float(x[10000]), 8000 / 32768, places=4)
        self.assertAlmostEqual(float(x[40000]), 50 / 32768, places=4)

    def test_peca_sem_tom_fica_como_gravada(self):
        from scripts.video.montar.som import _peca_de_voz
        P, peca, mic = self._cena()
        del peca["tom"]
        self.assertAlmostEqual(float(_peca_de_voz(P, peca, mic)[40000]), 8000 / 32768, places=4)

    def test_transicao_do_tom_vem_do_padrao(self):
        from scripts.video.montar.som import _peca_de_voz
        P, peca, mic = self._cena(som__tom_de_sala__transicao=0.2, som__tom_de_sala__raios=[60.0])
        x = _peca_de_voz(P, peca, mic)
        meio = int(0.5 * self.SR) - int(0.1 * self.SR)
        self.assertTrue(50 / 32768 < float(x[meio]) < 8000 / 32768)

    def test_raio_de_busca_do_tom_vem_do_padrao(self):
        from scripts.video.montar.som import _peca_de_voz
        P, peca, mic = self._cena(som__tom_de_sala__raios=[1.0])
        x = _peca_de_voz(P, peca, mic)
        self.assertNotAlmostEqual(float(x[40000]), 50 / 32768, places=4)
        self.assertGreater(float(abs(x[30000:]).max()), 0.0)


@exige_numpy
class NumerosDoPadrao(unittest.TestCase):
    def test_cobertura_do_mapa_comeca_e_acaba_pelo_padrao(self):
        from scripts.video.montar.tempo import janela_da_cobertura
        pal = [{"cena": 1, "w": "hello", "t": 5.0, "e": 5.4}, {"cena": 1, "w": "bye", "t": 8.0, "e": 8.4}]
        c = {"cena": 1, "de": "hello", "ate": "bye"}
        a, b = janela_da_cobertura(pal, c, {}, _padrao())
        self.assertAlmostEqual(a, 4.9, delta=1 / 30)
        self.assertAlmostEqual(b, 8.65, delta=1 / 30)
        a, b = janela_da_cobertura(pal, c, {}, _padrao(zoom__cobertura_antes=0.5, zoom__cobertura_depois=1.0))
        self.assertAlmostEqual(a, 4.5, delta=1 / 30)
        self.assertAlmostEqual(b, 9.4, delta=1 / 30)

    def test_sombra_da_legenda_vem_do_padrao(self):
        from scripts.video.montar.ass import _estilos
        for sombra in (1, 3):
            P = SimpleNamespace(pd=_padrao(legenda__sombra=sombra), telas={"camera": {}})
            self.assertIn(f",1,{P.pd.legenda.contorno},{sombra},2,", _estilos(P)[0])

    def test_os_numeros_que_eram_fixos_estao_no_padrao(self):
        pd = _padrao()
        self.assertEqual((pd.zoom.cobertura_antes, pd.zoom.cobertura_depois), (0.1, 0.25))
        self.assertEqual(pd.legenda.sombra, 2.5)
        tz = pd.som.tom_de_sala
        self.assertEqual((tz.transicao, list(tz.raios), tz.folga), (0.015, [60.0, 600.0, 1e9], 0.08))
        self.assertEqual((pd.som.rampa_entra, pd.som.rampa_sai), (0.01, 0.04))
        self.assertEqual(pd.revelacao.nota_minima, 0.55)
        self.assertEqual((pd.regras.cobertura_minima, pd.regras.janela_por_palavra, pd.regras.janela_minima), (0.6, 2.2, 10))
        self.assertEqual((pd.folha.passo_curto, pd.folha.passo_longo, pd.folha.passo_longo_acima_de), (2.0, 5.0, 120))


@exige_numpy
class PalavraForteDaLegenda(unittest.TestCase):
    FRASE = "I will never do that again."
    PALAVRAS = [("I", 0.0), ("will", 0.3), ("never", 0.6), ("do", 1.0), ("that", 1.3), ("again.", 1.6)]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)

    def _P(self, cfg):
        pal = [{"w": w, "t": t, "e": t + 0.25, "k": 0, "cena": 1} for w, t in self.PALAVRAS]
        P = SimpleNamespace(pd=_padrao(legenda__destaque="lista"), cfg=cfg, raiz=self.raiz, trechos=[{"emenda": "."}], telas={})
        return P, pal

    def _prosodia(self, nome, entradas, embrulho=False):
        arq = self.raiz / nome
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps({"frases": entradas} if embrulho else entradas), encoding="utf-8")

    def _blocos(self, P, pal):
        from scripts.video.montar import legenda
        with mock.patch.object(legenda, "plano", return_value=([{"t": 0.0, "n": 3000, "tela": "camera"}], 40.0)), \
                mock.patch.object(legenda, "palavras_no_corte", return_value=pal), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return legenda.blocos(P)

    def test_sem_mapa_a_legenda_nao_tem_destaque_de_palavra_forte(self):
        P, pal = self._P({})
        blocos = self._blocos(P, pal)
        self.assertEqual(sum(b["fortes"] for b in blocos), 0)
        self.assertNotIn("{\\1c", " ".join(b["texto"] for b in blocos))

    def test_mapa_do_cfg_destaca_a_palavra_forte(self):
        self._prosodia("roteiro/prosodia.json", [{"frase": self.FRASE, "forte": ["never"]}])
        P, pal = self._P({"prosodia": "roteiro/prosodia.json"})
        blocos = self._blocos(P, pal)
        texto = " ".join(b["texto"] for b in blocos)
        self.assertIn("{\\1c" + P.pd.legenda.cor_forte + "&}never{\\1c" + P.pd.legenda.cor_cantada + "&}", texto)
        self.assertEqual(texto.count("{\\1c"), 2)
        self.assertEqual(sum(b["fortes"] for b in blocos), 1)

    def test_mapa_ao_lado_do_roteiro_e_achado_sozinho_e_aceita_frases_embrulhadas(self):
        self._prosodia("roteiro/prosodia.json", [{"frase": self.FRASE, "forte": ["never", "again"]}], embrulho=True)
        P, pal = self._P({"roteiro": "roteiro/roteiro.json"})
        blocos = self._blocos(P, pal)
        self.assertEqual(sum(b["fortes"] for b in blocos), 2)

    def test_forte_com_duas_palavras_marca_as_duas(self):
        self._prosodia("p.json", [{"frase": self.FRASE, "forte": ["do that"]}])
        P, pal = self._P({"prosodia": "p.json"})
        self.assertEqual(sum(b["fortes"] for b in self._blocos(P, pal)), 2)

    def test_frase_do_mapa_que_nao_esta_no_corte_nao_marca_nada(self):
        self._prosodia("p.json", [{"frase": "Something completely different here", "forte": ["never"]}])
        P, pal = self._P({"prosodia": "p.json"})
        self.assertEqual(sum(b["fortes"] for b in self._blocos(P, pal)), 0)

    def test_mapa_pedido_que_nao_existe_e_erro_claro(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.prosodia import marcar_fortes
        P, pal = self._P({"prosodia": "nao-existe.json"})
        with self.assertRaises(ErroDeMontagem):
            marcar_fortes(P, pal)

    def test_destaque_da_palavra_forte_soma_aos_destaques_da_parte(self):
        from scripts.video.montar.legenda import cantar
        P, _ = self._P({"destaques": ["never"]})
        marca = "{\\1c" + P.pd.legenda.cor_forte + "&}"
        with mock.patch("scripts.video.montar.legenda.saida", side_effect=lambda P, t: t):
            texto = cantar(P, [{"w": "never", "t": 0.0, "e": 0.3}, {"w": "do", "t": 0.3, "e": 0.5, "forte": True}, {"w": "it", "t": 0.5, "e": 0.8}])
        self.assertEqual(texto.count(marca), 2)
        self.assertNotIn(marca + "it", texto)

    def test_cantar_da_a_cada_palavra_a_duracao_ate_a_proxima(self):
        from scripts.video.montar.legenda import cantar
        P, _ = self._P({})
        with mock.patch("scripts.video.montar.legenda.saida", side_effect=lambda P, t: t):
            texto = cantar(P, [{"w": "a", "t": 0.0, "e": 0.3}, {"w": "b", "t": 0.3, "e": 1.0}])
        self.assertRegex(texto, r"^\{\\k\d+\}a \{\\k70\}b$")

    def test_cantar_destaca_numero(self):
        from scripts.video.montar.legenda import cantar
        P, _ = self._P({})
        marca = "{\\1c" + P.pd.legenda.cor_forte + "&}"
        with mock.patch("scripts.video.montar.legenda.saida", side_effect=lambda P, t: t):
            texto = cantar(P, [{"w": "Maybe", "t": 0.0, "e": 0.3}, {"w": "200?", "t": 0.3, "e": 1.0}])
        self.assertIn(marca + "200?", texto)
        self.assertNotIn(marca + "Maybe", texto)


if __name__ == "__main__":
    unittest.main()
