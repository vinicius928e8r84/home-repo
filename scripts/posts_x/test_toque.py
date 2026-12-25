import threading
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from unittest import mock
from urllib.parse import urlencode

from scripts.posts_x import api, app, dono, marcar, publicar, revisar, toque
from scripts.posts_x.test_app import Base, CaiNaSegunda, Morreu


class ComToque(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "LIGADO-api").unlink()
        self.mexer("aprovado")
        pronto = mock.patch.object(toque, "pronto", lambda _: True)
        pronto.start()
        self.addCleanup(pronto.stop)

    def mexer(self, estado):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["estado"] = estado
        revisar.gravar(self.pasta, dados)

    def caminhos(self, classe=api.Api):
        return {"api": classe(lambda: ("42", {}), self.x.base, (self.pasta / "PARAR").exists)}

    def tocar(self, classe=api.Api, **mais):
        pedido = {"id": "a", "versao": "1", "caminho": "api", "hora": ""} | mais
        return toque.tocar(self.pasta, pedido, self.caminhos(classe))[0]

    def no_ar(self):
        return [post["text"].split(" https")[0] for post in self.x.no_ar]

    def relogio(self, quando):
        self.x.agora = quando
        return publicar.rodar(self.pasta, quando, self.caminhos())


class Toque(ComToque):
    def test_um_toque_manda_as_duas_partes_sem_ligar_o_envio(self):
        self.assertEqual(self.tocar(), "Saiu.")
        self.assertEqual(self.no_ar(), ["first part", "second part"])
        self.assertEqual(self.enviados()[1]["reply"], {"in_reply_to_tweet_id": "1"})
        self.assertFalse(list(self.pasta.glob("LIGADO*")))

    def test_segundo_toque_nao_repete(self):
        self.tocar()
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(len(self.no_ar()), 2)

    def test_processo_que_morre_no_meio_vira_duvida_e_nao_repete(self):
        with self.assertRaises(Morreu):
            self.tocar(CaiNaSegunda)
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=5))
        self.assertEqual((self.no_ar(), self.agenda()["estado"]), (["first part"], "duvida"))
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(len(self.no_ar()), 1)

    def test_internet_caida_antes_de_publicar_pede_outro_toque(self):
        self.x.falhas["imagem"] = ["cai"]
        self.assertIn("0 de 2 no ar", self.tocar())
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), [])
        self.assertEqual(self.tocar(), "Saiu.")
        self.assertEqual(self.no_ar(), ["first part", "second part"])

    def test_queda_depois_de_o_x_receber_nao_repete(self):
        self.x.falhas["post"] = ["cai_depois"]
        self.assertIn("Não saiu", self.tocar())
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), ["first part"])

    def test_metade_no_ar_o_novo_toque_so_manda_o_resto(self):
        self.x.falhas["post"] = [None, (403, "no")]
        self.assertIn("1 de 2 no ar", self.tocar())
        self.assertEqual(self.tocar(), "Saiu.")
        self.assertEqual(self.no_ar(), ["first part", "second part"])
        self.assertEqual(self.enviados()[-1]["reply"], {"in_reply_to_tweet_id": "1"})

    def test_com_hora_so_sai_no_relogio_depois_dela(self):
        meio_dia = marcar.agora_no_fuso(self.pasta).replace(hour=12, minute=0, second=0, microsecond=0)
        with mock.patch.object(marcar, "agora_no_fuso", lambda _: meio_dia):
            self.assertIn("Marcado", self.tocar(hora="13:00"))
        self.assertEqual((self.relogio(meio_dia + timedelta(minutes=59)), self.no_ar()), ([], []))
        self.relogio(meio_dia + timedelta(minutes=61))
        self.assertEqual(len(self.no_ar()), 2)

    def test_agendar_pelo_app_sem_toque_nao_sai(self):
        self.agendar()
        self.assertEqual((self.rodar(), self.x.pedidos), ([], []))

    def test_versao_velha_ou_parado_recusam(self):
        with self.assertRaises(revisar.Recusa):
            self.tocar(versao="0")
        (self.pasta / "PARAR").touch()
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.x.pedidos, [])


class Tela(ComToque):
    def setUp(self):
        super().setUp()
        self.servidor = app.servidor(self.pasta, 0, self.pasta, None)
        self.servidor.avisar, self.servidor.caminhos = lambda _: None, self.caminhos()
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.base = f"http://127.0.0.1:{self.servidor.server_port}"

    def abrir(self, campos=None):
        dados = campos and urlencode(campos).encode()
        with urllib.request.urlopen(self.base + "/postar", dados, timeout=20) as resposta:
            return resposta.read().decode()

    def campos(self):
        nonce = self.abrir().split('name="nonce" value="')[1].split('"')[0]
        return {"id": "a", "versao": "1", "caminho": "api", "hora": "", "nonce": nonce}

    def test_a_tela_mostra_as_duas_partes_as_imagens_e_o_custo(self):
        tela = self.abrir()
        for trecho in ("first part", "second part", "@fromvinicius", "US$ 0,04", "Postar pelo robô"):
            self.assertIn(trecho, tela)
        self.assertEqual(tela.count('<img src="/app/img/'), 2)

    def test_clique_duplo_manda_uma_vez(self):
        campos = self.campos()
        toques = [threading.Thread(target=self.abrir, args=(campos,)) for _ in range(2)]
        for um in toques:
            um.start()
        for um in toques:
            um.join()
        self.assertEqual(self.no_ar(), ["first part", "second part"])

    def test_sem_o_numero_da_tela_nada_sai(self):
        self.abrir(self.campos() | {"nonce": "inventado"})
        self.assertEqual(self.x.pedidos, [])

    def test_nos_dados_de_verdade_so_o_dono_toca(self):
        campos = self.campos()
        self.servidor.real = True
        with self.assertRaises(urllib.error.HTTPError) as erro:
            self.abrir(campos)
        self.assertEqual((erro.exception.code, self.x.pedidos), (403, []))

    def test_dono_precisa_de_login_e_aparelho_dele(self):
        pedido = mock.Mock(client_address=("127.0.0.1", 1), headers={})
        cabecalhos = {"Tailscale-User-Login": ["eu"], "X-Forwarded-For": ["aparelho-dele"]}
        pedido.headers = mock.Mock(get_all=cabecalhos.get)
        with mock.patch.object(dono, "quem_abriu", lambda *_: 0), mock.patch.object(dono, "ler_rede", lambda: ("eu", {"aparelho-dele": "iOS"})):
            self.assertTrue(dono.e_o_dono(pedido))
            cabecalhos["X-Forwarded-For"] = ["outro-aparelho"]
            self.assertFalse(dono.e_o_dono(pedido))
        with mock.patch.object(dono, "quem_abriu", lambda *_: 1000):
            self.assertFalse(dono.e_o_dono(pedido))


del Base, ComToque

if __name__ == "__main__":
    unittest.main()
