import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.video import voz

FRASE = "So look at this, it's real."
PROSODIA = {
    "frase": FRASE,
    "forte": ["real"],
    "blocos": ["So look at this,", "it's real."],
    "entonacao": "desce",
    "intencao": "segura",
}


def ponto(modelo=(FRASE,), ponte=None, prosodia=(PROSODIA,), termos=()):
    return {"modelo": list(modelo), "ponte": ponte, "prosodia": list(prosodia), "en": {"say": list(termos)}}


def mapa(*pontos):
    return [{"cena": 1, "titulo": "Hook", "pontos": list(pontos)}]


def rodar(argv):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = voz.main(argv)
    return codigo, saida.getvalue()


class TesteDoConferir(unittest.TestCase):
    def test_mapa_limpo_e_completo_nao_acusa_nada(self):
        resultado = voz.conferir(mapa(ponto()))
        self.assertEqual(resultado.achados, [])
        self.assertEqual((resultado.n_frases, resultado.n_palavras), (1, 6))

    def test_a_ponte_conta_como_frase_e_precisa_de_prosodia(self):
        resultado = voz.conferir(mapa(ponto(ponte="And now, look at the map.")))
        self.assertEqual(resultado.n_frases, 2)
        self.assertEqual([a.regra for a in resultado.achados], ["prosodia"])
        self.assertIn("sem mapa de prosódia: And now, look at the map.", resultado.achados[0].detalhe)

    def test_acusacoes_antigas_e_novas_saem_com_o_ponto_de_origem(self):
        ruim = ponto(modelo=("It is crazy!",), prosodia=())
        regras = {(a.onde, a.regra) for a in voz.conferir(mapa(ponto(), ruim)).achados}
        self.assertIn(("c1-p2", "sinal"), regras)
        self.assertIn(("c1-p2", "contracao"), regras)
        self.assertIn(("c1-p2", "conectivo"), regras)
        self.assertIn(("c1-p2", "prosodia"), regras)
        self.assertFalse({onde for onde, _ in regras} - {"c1-p2"})

    def test_o_maior_folego_fica_com_o_primeiro_empate(self):
        resultado = voz.conferir(mapa(ponto(modelo=("Look at this now, and then go.", "Run it, and fix it."), prosodia=())))
        self.assertEqual(resultado.maior_folego, (4, "Look at this now"))

    def test_palavras_fora_do_que_ele_disse_so_aparecem_quando_ha_o_que_comparar(self):
        self.assertEqual(voz.conferir(mapa(ponto())).novas, {})
        novas = voz.conferir(mapa(ponto()), {"so", "look", "at", "this", "it's"}).novas
        self.assertEqual(novas, {"real": ["c1-p1"]})


class TesteDoComando(unittest.TestCase):
    def escrever(self, pasta, nome, conteudo):
        caminho = Path(pasta) / nome
        caminho.write_text(json.dumps(conteudo), encoding="utf-8")
        return str(caminho)

    def test_mapa_limpo_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto()))])
        self.assertEqual(codigo, 0)
        self.assertIn("REGRAS ANTIGAS: 0 problemas", texto)
        self.assertIn("REGRAS NOVAS: 0 acusações", texto)

    def test_mapa_sem_prosodia_sai_com_um_e_diz_a_frase(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))])
        self.assertEqual(codigo, 1)
        self.assertIn("REGRAS ANTIGAS: 0 problemas", texto)
        self.assertIn("REGRAS NOVAS: 1 acusações (prosodia 1)", texto)
        self.assertIn(f"c1-p1: [prosodia] sem mapa de prosódia: {FRASE}", texto)

    def test_transcricao_e_roteiro_entram_nas_palavras_conhecidas(self):
        with tempfile.TemporaryDirectory() as pasta:
            transcricao = self.escrever(pasta, "g1.json", {"frases": [{"texto": "So look at this"}]})
            roteiro = self.escrever(pasta, "cenas.json", [{"fala_esperada": "it's"}])
            argv = [self.escrever(pasta, "mapa.json", mapa(ponto())), "--transcricao", transcricao, "--roteiro", roteiro]
            _, texto = rodar(argv)
        self.assertIn("{'real': ['c1-p1']}", texto)


if __name__ == "__main__":
    unittest.main()
