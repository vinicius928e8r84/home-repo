import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from scripts.video import registro
from scripts.video.ensaio import ordem, preparar, servidor, tentativa, test_apoio


def trechos_de_tres_falas(pasta):
    mapa = test_apoio.mapa_de_fala()
    mapa[0]["pontos"][0]["modelo"].append("Nine ten.")
    extra = {"frase": "Nine ten.", "forte": ["ten"], "blocos": ["Nine ten."], "entonacao": "desce", "intencao": "x"}
    resultado = preparar.preparar((mapa, test_apoio.prosodia_do_mapa() + [extra]), pasta, test_apoio.sintetizar_falso)
    return resultado["trechos"]


class FalsoEnsaio(servidor.Ensaio):
    def medir(self, arquivo, plano):
        self.visto = (os.path.getsize(arquivo), plano)
        return {"palavras": 4}, {"verde": 1, "amarela": 0, "vermelha": 0}, "five six seven eight"


class TesteDoServidor(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.ensaio_pasta = os.path.join(self.pasta.name, "ensaio")
        self.parte = os.path.join(self.pasta.name, "serie", "parte-1")
        trechos_de_tres_falas(self.ensaio_pasta)
        self.ensaio = FalsoEnsaio(self.ensaio_pasta, self.parte, "dono")
        self.servidor = servidor.criar_servidor(self.ensaio, "127.0.0.1", 0)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def pedir(self, caminho, corpo=None, cabecalhos=None):
        pedido = urllib.request.Request(self.base + caminho, data=corpo, headers=cabecalhos or {})
        try:
            with urllib.request.urlopen(pedido) as resposta:
                return resposta.status, resposta.read(), resposta.headers
        except urllib.error.HTTPError as erro:
            return erro.code, erro.read(), erro.headers

    def test_pagina_dados_e_audio_abrem_quando_tudo_esta_conferido(self):
        self.assertEqual(self.pedir("/")[0], 200)
        status, corpo, _ = self.pedir("/api/ensaio")
        dados = json.loads(corpo)
        self.assertEqual(status, 200)
        self.assertEqual(dados["ordem"]["trechos"], ["c1-p1"])
        self.assertNotIn("cortes", dados["trechos"][0]["jeitos"]["neutra"])
        self.assertEqual(self.pedir("/audio/c1-p1-neutra.mp3")[0], 200)

    def test_audio_aceita_faixa_de_bytes(self):
        status, corpo, cab = self.pedir("/audio/c1-p1-neutra.mp3", cabecalhos={"Range": "bytes=0-9"})
        self.assertEqual((status, len(corpo)), (206, 10))
        self.assertTrue(cab["Content-Range"].startswith("bytes 0-9/"))

    def test_nome_fora_da_pasta_nao_e_servido(self):
        self.assertEqual(self.pedir("/audio/..%2Fensaio%2Ffatias.json")[0], 404)
        self.assertEqual(self.pedir("/web/..%2Fservidor.py")[0], 404)

    def test_fatia_nao_conferida_fecha_a_pagina_inteira(self):
        caminho = os.path.join(self.ensaio_pasta, preparar.ARQUIVO)
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        dados["trechos"][0]["jeitos"]["neutra"]["frases"][1]["palavras"][1]["a"] += 0.12
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)
        for rota in ("/", "/api/ensaio", "/web/principal.mjs", "/audio/c1-p1-neutra.mp3"):
            self.assertEqual(self.pedir(rota)[0], 409, rota)
        self.assertIn("fechada", self.pedir("/")[1].decode())
        self.assertEqual(self.pedir("/api/tentativa?trecho=c1-p1", b"x" * 10)[0], 404)

    def test_tentativa_da_frase_do_meio_vira_uma_linha_do_registro(self):
        consulta = "exercicio=B&unidade=frase&jeito=neutra&padrao=sentence+stress&trecho=c1-p1&frase=2&indice=0"
        status, corpo, _ = self.pedir("/api/tentativa?" + consulta, b"RIFF" + b"0" * 4000, {"Content-Type": "audio/webm"})
        self.assertEqual(status, 200, corpo)
        tamanho, plano = self.ensaio.visto
        self.assertEqual(plano["texto"], "Five six seven eight.")
        with open(os.path.join(self.parte, "registro.jsonl"), encoding="utf-8") as arquivo:
            linhas = [json.loads(t) for t in arquivo]
        self.assertEqual(len(linhas), 1)
        linha = linhas[0]
        self.assertEqual((linha["unidade"], linha["padrao"], linha["jeito"]), ("frase", "sentence stress", "neutra"))
        self.assertEqual(linha["prosodia"], {"verde": 1, "amarela": 0, "vermelha": 0})
        self.assertEqual((linha["etapa"], linha["tipo"]), ("ensaio", "tentativa"))
        self.assertEqual(registro.validar(linha), [])

    def test_tentativa_sem_audio_ou_com_trecho_inexistente_e_recusada(self):
        self.assertEqual(self.pedir("/api/tentativa?trecho=c1-p1", b"")[0], 413)
        self.assertEqual(self.pedir("/api/tentativa?trecho=zzz&unidade=frase", b"abc")[0], 400)
        self.assertFalse(os.path.exists(os.path.join(self.parte, "registro.jsonl")))


class TesteDoPlano(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.trechos = trechos_de_tres_falas(pasta.name)

    def plano(self, **consulta):
        return tentativa.plano_da_tentativa(self.trechos, {"trecho": "c1-p1", **consulta})

    def test_so_a_frase_do_meio_de_tres_falas(self):
        plano = self.plano(unidade="frase", frase="2")
        self.assertEqual(plano["texto"], "Five six seven eight.")
        self.assertEqual(plano["fatia"]["t"], "Five six seven eight")

    def test_palavra_pede_o_termo_e_a_fatia_certa(self):
        plano = self.plano(unidade="palavra", frase="1", indice="2")
        self.assertEqual((plano["termos"], plano["fatia"]["t"]), (["three"], "three"))

    def test_paragrafo_junta_as_tres_falas(self):
        plano = self.plano(unidade="paragrafo")
        self.assertEqual(plano["texto"], "One two three four. Five six seven eight. Nine ten.")
        self.assertEqual(len(plano["mapa"]), 3)

    def test_fatia_ou_trecho_que_nao_existem_dao_erro(self):
        with self.assertRaises(ValueError):
            self.plano(unidade="palavra", frase="1", indice="99")
        with self.assertRaises(ValueError):
            tentativa.plano_da_tentativa(self.trechos, {"trecho": "nada"})

    def test_cores_contam_as_frases_por_cor(self):
        frases = [{"cor": "verde"}, {"cor": "amarela"}, {"cor": "verde"}]
        self.assertEqual(tentativa.cores_da_prosodia(frases), {"verde": 2, "amarela": 1, "vermelha": 0})
        self.assertIsNone(tentativa.cores_da_prosodia([]))


class TesteDaOrdem(unittest.TestCase):
    def linha(self, **medidas):
        return {"etapa": "gravacao", "tipo": "tomada", "medidas": medidas}

    def test_erros_mais_frequentes_vem_primeiro(self):
        linhas = [
            self.linha(trocas={"consoante_final": [{"roteiro": "context"}], "vogal": [], "terminacao": []}),
            self.linha(trocas={"consoante_final": [{"roteiro": "context"}, {"roteiro": "worse"}], "vogal": [], "terminacao": []}),
            self.linha(enfase_pct=50),
        ]
        padroes, palavras = ordem.contar(linhas)
        self.assertEqual(padroes.most_common(1), [("final consonants", 3)])
        self.assertEqual(palavras.most_common(1), [("context", 2)])

    def test_trecho_com_a_palavra_mais_errada_abre_primeiro(self):
        trechos = [
            {"id": "c1-p1", "jeitos": {"neutra": {"frases": [{"texto": "Nothing here."}]}}},
            {"id": "c2-p1", "jeitos": {"neutra": {"frases": [{"texto": "The context matters."}]}}},
        ]
        linhas = [self.linha(trocas={"consoante_final": [{"roteiro": "context"}], "vogal": [], "terminacao": []})]
        resultado = ordem.ordenar(trechos, linhas)
        self.assertEqual(resultado["trechos"], ["c2-p1", "c1-p1"])
        self.assertEqual(resultado["padroes"][0]["padrao"], "final consonants")
        self.assertFalse(resultado["sem_historico"])

    def test_sem_historico_mantem_a_ordem_do_roteiro(self):
        trechos = [{"id": "c1-p1", "jeitos": {"neutra": {"frases": []}}}, {"id": "c2-p1", "jeitos": {"neutra": {"frases": []}}}]
        resultado = ordem.ordenar(trechos, [])
        self.assertEqual(resultado["trechos"], ["c1-p1", "c2-p1"])
        self.assertTrue(resultado["sem_historico"])


if __name__ == "__main__":
    unittest.main()
