import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.video import voz

FRASE = "So look at this, do you see it?"
PROSODIA = {
    "frase": FRASE,
    "forte": ["see"],
    "blocos": ["So look at this,", "do you see it?"],
    "entonacao": "pergunta",
    "intencao": "segura",
}


def ponto(modelo=(FRASE,), ponte=None, prosodia=(PROSODIA,), termos=()):
    return {"modelo": list(modelo), "ponte": ponte, "prosodia": list(prosodia), "en": {"say": list(termos)}}


def mapa(*pontos, tela="Mapa, quadro 1"):
    return [{"cena": 1, "titulo": "Hook", "tela": tela, "pontos": list(pontos)}]


def rodar(argv):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = voz.main(argv)
    return codigo, saida.getvalue()


class TesteDoConferir(unittest.TestCase):
    def test_mapa_limpo_e_completo_nao_acusa_nada(self):
        resultado = voz.conferir(mapa(ponto()))
        self.assertEqual(resultado.achados, [])
        self.assertEqual((resultado.n_frases, resultado.n_palavras), (1, 8))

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
        novas = voz.conferir(mapa(ponto()), {"so", "look", "at", "this", "do", "you", "it"}).novas
        self.assertEqual(novas, {"see": ["c1-p1"]})


class TesteDasRegrasNovasDoMapa(unittest.TestCase):
    def regras(self, mapa_, **opcoes):
        return [(a.onde, a.regra) for a in voz.conferir(mapa_, **opcoes).achados]

    def test_cena_sem_pergunta_e_cena_sem_you_reprovam(self):
        seco = ponto(modelo=("So run it, and fix it later.",), prosodia=())
        regras = self.regras(mapa(seco))
        self.assertIn(("c1", "conversa"), regras)
        self.assertEqual(regras.count(("c1", "conversa")), 2)

    def test_tela_da_frase_vem_da_entrada_do_ponto_ou_da_cena(self):
        self.assertEqual(self.regras(mapa(ponto(), tela="")), [("c1-p1", "tela")])
        self.assertEqual(self.regras(mapa({**ponto(), "tela": "Terminal"}, tela="")), [])
        entrada = {**PROSODIA, "tela": "camera"}
        self.assertEqual(self.regras(mapa(ponto(prosodia=(entrada,)), tela="")), [])

    def test_prosodia_do_arquivo_vale_no_lugar_da_chave_do_ponto(self):
        sem_chave = ponto(prosodia=())
        self.assertEqual(self.regras(mapa(sem_chave), prosodia=[PROSODIA]), [])
        sobra = {**PROSODIA, "frase": "Another one."}
        self.assertEqual(self.regras(mapa(sem_chave), prosodia=[PROSODIA, sobra]), [("prosodia.json", "prosodia")])

    def test_frase_de_apresentacao_reprova(self):
        texto = ponto(modelo=("So in this video, do you see it?",), prosodia=())
        self.assertIn(("c1-p1", "apresentacao"), self.regras(mapa(texto)))

    def test_duracao_estimada_a_150_e_165_palavras_por_minuto(self):
        resultado = voz.conferir(mapa(ponto(modelo=(" ".join(["so"] * 330),), prosodia=())))
        self.assertEqual(resultado.duracao, (330 / 165, 330 / 150))
        self.assertNotIn("duracao", [a.regra for a in resultado.achados])

    def test_duracao_fora_da_meta_reprova_e_dentro_passa(self):
        longa = mapa(ponto(modelo=(" ".join(["so"] * 330),), prosodia=()))
        self.assertIn(("parte", "duracao"), self.regras(longa, meta=(1, 2)))
        self.assertNotIn(("parte", "duracao"), self.regras(longa, meta=(1.9, 2.3)))
        self.assertIn(("parte", "duracao"), self.regras(longa, meta=(2.1, 3)))


class TesteDoComando(unittest.TestCase):
    def escrever(self, pasta, nome, conteudo):
        caminho = Path(pasta) / nome
        caminho.write_text(json.dumps(conteudo), encoding="utf-8")
        return str(caminho)

    def test_mapa_limpo_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto()))])
        self.assertEqual(codigo, 0)
        self.assertIn("PROBLEMAS: 0 (regras antigas)", texto)
        self.assertIn("REGRAS NOVAS: 0 acusações", texto)

    def test_mapa_sem_prosodia_sai_com_um_e_diz_a_frase(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))])
        self.assertEqual(codigo, 1)
        self.assertIn("PROBLEMAS: 0 (regras antigas)", texto)
        self.assertIn("REGRAS NOVAS: 1 acusações (prosodia 1)", texto)
        self.assertIn(f"c1-p1: [prosodia] sem mapa de prosódia: {FRASE}", texto)

    def test_o_mapa_de_prosodia_e_lido_do_arquivo_roteiro_prosodia_json(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = self.escrever(pasta, "prosodia.json", [PROSODIA])
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=()))), "--prosodia", caminho])
        self.assertEqual((codigo, "REGRAS NOVAS: 0 acusações" in texto), (0, True))

    def test_o_arquivo_aceita_a_chave_frases_e_um_arquivo_pedido_que_falta_e_erro(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = self.escrever(pasta, "prosodia.json", {"frases": [PROSODIA]})
            codigo, _ = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=()))), "--prosodia", caminho])
            self.assertEqual(codigo, 0)
            with self.assertRaises(SystemExit):
                rodar([self.escrever(pasta, "mapa.json", mapa(ponto())), "--prosodia", str(Path(pasta) / "nao-existe.json")])

    def test_sem_o_arquivo_padrao_a_falta_de_prosodia_e_trava(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.chdir(pasta):
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))])
        self.assertEqual(codigo, 1)
        self.assertIn("sem mapa de prosódia", texto)

    def test_o_arquivo_padrao_roteiro_prosodia_json_e_achado_na_pasta_da_parte(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.chdir(pasta):
            Path("roteiro").mkdir()
            self.escrever(pasta, "roteiro/prosodia.json", [PROSODIA])
            codigo, _ = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))])
        self.assertEqual(codigo, 0)

    def test_aprovar_congela_o_mapa_e_mapa_mudado_sem_nova_aprovacao_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = self.escrever(pasta, "prosodia.json", [PROSODIA])
            parte = self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))
            self.assertEqual(rodar([parte, "--prosodia", caminho])[0], 0)
            self.assertEqual(rodar([parte, "--prosodia", caminho, "--aprovar"])[0], 0)
            self.assertTrue((Path(pasta) / "prosodia.sha256").exists())
            self.assertEqual(rodar([parte, "--prosodia", caminho])[0], 0)
            mudado = {**PROSODIA, "forte": ["look"]}
            self.escrever(pasta, "prosodia.json", [mudado])
            codigo, texto = rodar([parte, "--prosodia", caminho])
            self.assertEqual(codigo, 1)
            self.assertIn("[congelado]", texto)
            self.assertEqual(rodar([parte, "--prosodia", caminho, "--aprovar"])[0], 0)
            self.assertEqual(rodar([parte, "--prosodia", caminho])[0], 0)

    def test_aprovar_com_acusacao_de_prosodia_em_aberto_nao_congela(self):
        with tempfile.TemporaryDirectory() as pasta:
            incompleta = {k: v for k, v in PROSODIA.items() if k != "forte"}
            caminho = self.escrever(pasta, "prosodia.json", [incompleta])
            parte = self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=())))
            codigo, texto = rodar([parte, "--prosodia", caminho, "--aprovar"])
            self.assertEqual(codigo, 1)
            self.assertIn("não congelei", texto)
            self.assertFalse((Path(pasta) / "prosodia.sha256").exists())

    def test_aprovar_sem_mapa_nao_congela_nada(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.chdir(pasta):
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto(prosodia=()))), "--aprovar"])
        self.assertEqual(codigo, 1)
        self.assertIn("nada a congelar", texto)

    def test_meta_fora_do_alcance_sai_com_um_e_a_duracao_aparece(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar([self.escrever(pasta, "mapa.json", mapa(ponto())), "--meta", "6", "7"])
        self.assertEqual(codigo, 1)
        self.assertIn("duração estimada: 0.0 a 0.1 min (150 a 165 palavras por minuto)", texto)
        self.assertIn("fora da meta de 6 a 7 min", texto)

    def test_transcricao_e_roteiro_entram_nas_palavras_conhecidas(self):
        with tempfile.TemporaryDirectory() as pasta:
            transcricao = self.escrever(pasta, "g1.json", {"frases": [{"texto": "So look at this"}]})
            roteiro = self.escrever(pasta, "cenas.json", [{"fala_esperada": "do you it"}])
            argv = [self.escrever(pasta, "mapa.json", mapa(ponto())), "--transcricao", transcricao, "--roteiro", roteiro]
            _, texto = rodar(argv)
        self.assertIn("{'see': ['c1-p1']}", texto)


if __name__ == "__main__":
    unittest.main()
