import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from scripts.posts_x import api, app, dono, fila, mao, marcar, publicar, revisar, saiu, site, texto, toque
from scripts.posts_x.test_app import Base, CaiNaSegunda, Morreu


class ComToque(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "LIGADO-api").unlink()
        self.mexer("aprovado")
        for nome in ("pronto", "relogio_ligado"):
            remendo = mock.patch.object(toque, nome, lambda *_: True)
            remendo.start()
            self.addCleanup(remendo.stop)

    def mexer(self, estado):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["estado"] = estado
        revisar.gravar(self.pasta, dados)

    def caminhos(self, classe=api.Api):
        return {"api": classe(lambda: ("42", {}), self.x.base, (self.pasta / "PARAR").exists)}

    def tocar(self, classe=api.Api, **mais):
        visto = marcar.selo_da_tela(self.pasta, revisar.ler(self.pasta)["posts"][0]["versoes"][-1])
        pedido = {"id": "a", "versao": "1", "selo": visto, "caminho": "api", "hora": ""} | mais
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

    def test_o_que_saiu_pelo_toque_aparece_como_postado_na_pagina_de_mao(self):
        post = {"texto": "first part", "peca": None}
        self.assertFalse(mao.ja_anotado(self.pasta, post))
        self.tocar()
        self.assertTrue(mao.ja_anotado(self.pasta, post))

    def test_postado_a_mao_nao_sai_pelo_toque(self):
        saiu.anotar_na_mao(self.pasta, marcar.agora_no_fuso(self.pasta).isoformat(), texto.igual("first part"), None)
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.x.no_ar, [])

    def test_comentario_no_instante_do_toque_segura_o_envio(self):
        conferir = toque._pode
        comentario = {"id": "a", "versao": 1, "comentario": "muda isso", "alvo": "texto", "uid": "1"}

        def conferir_e_comentar(*dados):
            conferir(*dados)
            revisar.agir(self.pasta, "comentar", comentario)

        with mock.patch.object(toque, "_pode", conferir_e_comentar), self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual((self.x.no_ar, revisar.ler(self.pasta)["posts"][0]["estado"]), ([], "mudando"))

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
        self.assertIn("NÃO SEI se saiu", self.tocar())
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), ["first part"])

    def test_metade_no_ar_o_novo_toque_so_manda_o_resto(self):
        self.x.falhas["post"] = [None, (403, "no")]
        recado = self.tocar()
        self.assertIn("PELA METADE: 1 de 2 no ar", recado)
        self.assertEqual(self.tocar(), "Saiu.")
        self.assertEqual(self.no_ar(), ["first part", "second part"])
        self.assertEqual(self.enviados()[-1]["reply"], {"in_reply_to_tweet_id": "1"})

    def test_com_hora_so_sai_no_relogio_depois_dela(self):
        meio_dia = marcar.agora_no_fuso(self.pasta).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
        with mock.patch.object(marcar, "agora_no_fuso", lambda _: meio_dia):
            self.assertIn("Marcado", self.tocar(hora="13:00"))
        self.assertEqual((self.relogio(meio_dia + timedelta(minutes=59)), self.no_ar()), ([], []))
        self.relogio(meio_dia + timedelta(minutes=61))
        self.assertEqual(len(self.no_ar()), 2)

    def test_agendar_pelo_app_sem_toque_nao_sai(self):
        self.agendar()
        self.assertEqual((self.rodar(), self.x.pedidos), ([], []))

    def test_imagem_trocada_depois_da_tela_nao_sai(self):
        versao = revisar.ler(self.pasta)["posts"][0]["versoes"][-1]
        visto = marcar.selo_da_tela(self.pasta, versao)
        with (self.pasta / "revisar/img" / versao["imagem"]).open("ab") as imagem:
            imagem.write(b"outra")
        with self.assertRaises(revisar.Recusa):
            self.tocar(selo=visto)
        self.assertEqual(self.x.pedidos, [])

    def test_caminho_parado_nao_sai(self):
        (self.pasta / "PARADO-api").write_text("captcha", encoding="utf-8")
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.x.pedidos, [])

    def test_hora_sem_relogio_ligado_recusa(self):
        with mock.patch.object(toque, "relogio_ligado", lambda: False), self.assertRaises(revisar.Recusa):
            self.tocar(hora="23:59")

    def test_duvida_sem_toque_continua_lembrada(self):
        self.x.falhas["post"] = ["cai_depois"]
        self.tocar()
        self.assertTrue(publicar.ha_o_que_enviar(self.pasta))

    def test_tirar_da_agenda_apaga_o_toque(self):
        meio_dia = marcar.agora_no_fuso(self.pasta).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
        with mock.patch.object(marcar, "agora_no_fuso", lambda _: meio_dia):
            self.tocar(hora="13:00")
            marcar.tirar(self.pasta, "a")
        self.assertFalse(publicar.ha_o_que_enviar(self.pasta))

    def test_imagem_trocada_enquanto_o_toque_espera_a_tranca_nao_sai(self):
        versao = revisar.ler(self.pasta)["posts"][0]["versoes"][-1]
        pedido = {"id": "a", "versao": 1, "selo": marcar.selo_da_tela(self.pasta, versao)}
        with (self.pasta / "revisar/img" / versao["imagem"]).open("ab") as imagem:
            imagem.write(b"outra")
        with self.assertRaises(revisar.Recusa):
            marcar.marcar(self.pasta, pedido, marcar.agora_no_fuso(self.pasta), "api")

    def test_sem_relogio_o_que_nao_sai_na_hora_sai_da_agenda(self):
        agora = marcar.agora_no_fuso(self.pasta)
        dados = revisar.ler(self.pasta)
        dados["posts"].append(dados["posts"][0] | {"id": "b", "versoes": [dados["posts"][0]["versoes"][-1] | {"texto": "third", "resposta": None}]})
        revisar.gravar(self.pasta, dados)
        self.tocar()
        visto = marcar.selo_da_tela(self.pasta, dados["posts"][-1]["versoes"][-1])
        with mock.patch.object(toque, "relogio_ligado", lambda: False):
            self.assertIn("NÃO SAIU", self.tocar(id="b", selo=visto))
        self.relogio(agora + timedelta(minutes=45))
        self.assertEqual(len(self.no_ar()), 2)

    def test_versao_velha_ou_parado_recusam(self):
        with self.assertRaises(revisar.Recusa):
            self.tocar(versao="0")
        (self.pasta / "PARAR").touch()
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.x.pedidos, [])


class AMao(ComToque):
    def setUp(self):
        super().setUp()
        self.avisos = []
        self.servidor = mao.servidor(self.pasta, 0, lambda m: not self.avisos.append(m))
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, caminho, corpo=None):
        url = f"http://127.0.0.1:{self.servidor.server_port}{caminho}"
        pedido = urllib.request.Request(url, data=corpo and json.dumps(corpo).encode(), headers={mao.CABECALHO: "1"})
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, json.loads(resposta.read())
        except urllib.error.HTTPError as erro:
            return erro.code, json.loads(erro.read())

    def abrir(self, versao=None, aparelho="celular"):
        versao = versao or self.pedir("/post.json?post=a")[1].get("versao")
        return self.pedir("/abri", {"post": "a", "versao": versao, "aparelho": aparelho})

    def test_o_post_tem_endereco_proprio_e_nao_troca_o_que_esta_na_pagina(self):
        dados = self.pedir("/post.json?post=a")[1]
        self.assertEqual((dados["revisao"], dados["postado"], dados["impedido"]), ("a", False, ""))
        self.assertFalse((self.pasta / mao.ARQUIVO).exists())

    def test_abrir_o_x_a_mao_trava_a_api_e_o_robo_ate_ele_liberar(self):
        self.assertEqual(self.abrir()[0], 200)
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.no_ar(), [])
        self.tocar(caminho="liberar")
        self.assertEqual(self.tocar(), "Saiu.")

    def test_ja_postei_a_mao_impede_a_api(self):
        dados = self.pedir("/post.json?post=a")[1]
        self.assertEqual(self.pedir("/ja-postei", {"versao": dados["versao"], "post": "a"})[0], 200)
        with self.assertRaises(revisar.Recusa):
            self.tocar()
        self.assertEqual(self.no_ar(), [])

    def test_o_que_saiu_pela_api_nao_e_oferecido_a_mao(self):
        self.tocar()
        dados = self.pedir("/post.json?post=a")[1]
        self.assertTrue(dados["postado"])
        self.assertEqual(self.abrir()[0], 409)

    def test_em_duvida_nao_e_oferecido_a_mao(self):
        self.x.falhas["post"] = ["cai_depois"]
        self.tocar()
        self.assertIn("Não sei", self.pedir("/post.json?post=a")[1]["impedido"])
        self.assertEqual(self.abrir()[0], 409)

    def test_aba_velha_nao_abre_o_x_depois_do_ja_postei(self):
        versao = self.pedir("/post.json?post=a")[1]["versao"]
        self.pedir("/ja-postei", {"versao": versao, "post": "a"})
        self.assertEqual(self.abrir(versao)[0], 409)

    def test_versao_velha_ou_post_de_volta_a_revisao_nao_abre_o_x(self):
        versao = self.pedir("/post.json?post=a")[1]["versao"]
        self.assertEqual(self.abrir("outra")[0], 409)
        self.mexer("mudando")
        self.assertEqual(self.abrir(versao)[0], 409)
        self.assertEqual(marcar.abertos_a_mao(self.pasta), {})

    def test_segundo_aparelho_nao_abre_o_x_ate_o_dono_liberar(self):
        self.assertEqual(self.pedir("/post.json?post=a")[1]["aberto"], "")
        self.assertEqual(self.abrir()[0], 200)
        self.assertEqual(self.pedir("/post.json?post=a")[1]["aberto"], "celular")
        self.assertEqual(self.abrir(aparelho="pc")[0], 409)
        self.assertEqual(self.abrir()[0], 200)
        self.tocar(caminho="liberar")
        self.assertEqual(self.abrir(aparelho="pc")[0], 200)

    def test_liberar_aparece_mesmo_sem_endereco_da_pagina(self):
        self.abrir()
        self.assertIn('value="liberar"', toque.pagina(self.pasta, "n"))

    def test_tela_so_oferece_a_mao_o_que_pode_ser_postado_a_mao(self):
        def tela():
            return toque.pagina(self.pasta, "n", a_mao="https://exemplo.invalid/")

        self.assertIn("Postar à mão", tela())
        meio_dia = marcar.agora_no_fuso(self.pasta).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
        with mock.patch.object(marcar, "agora_no_fuso", lambda _: meio_dia):
            self.tocar(hora="13:00")
        self.assertNotIn("Postar à mão", tela())
        self.tocar(caminho="tirar")
        versao = self.pedir("/post.json?post=a")[1]["versao"]
        self.pedir("/ja-postei", {"versao": versao, "post": "a"})
        self.assertIn("Já saiu no X.", tela())
        self.assertNotIn('name="caminho"', tela())

    def test_copia_do_app_nao_aponta_para_a_pagina_real(self):
        conexao = mock.Mock(volta="https://exemplo.invalid:8491/conectar/volta")
        copia = app.servidor(self.pasta, 0, self.pasta, conexao)
        self.addCleanup(copia.server_close)
        self.assertEqual(copia.a_mao, "")

    def test_post_nao_aprovado_nao_aparece_a_mao(self):
        self.mexer("mudando")
        self.assertEqual(self.pedir("/post.json?post=a")[1], {"segurado": True, "revisao": "a"})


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
        tela = self.abrir()
        ocultos = {nome: tela.split(f'name="{nome}" value="')[1].split('"')[0] for nome in ("id", "versao", "selo", "nonce")}
        return ocultos | {"caminho": "api", "hora": ""}

    def test_cada_post_tem_ancora_para_abrir_direto(self):
        ident = self.campos()["id"]
        self.assertIn(f'<section id="post-{ident}">', self.abrir())

    def test_a_tela_mostra_as_duas_partes_as_imagens_e_o_custo(self):
        tela = self.abrir()
        for trecho in ("first part", "second part", "@fromvinicius", "US$ 0,04", "Robô: ainda não", toque.SO_ESTE):
            self.assertIn(trecho, tela)
        self.assertEqual(tela.count('<img src="/app/img/'), 2)

    def test_robo_sem_as_tres_provas_nao_aceita_o_toque_nem_a_hora(self):
        for provas in ("", "texto imagem"):
            (self.pasta / "PROVADO-site").write_text(provas, encoding="utf-8")
            self.assertRegex(self.abrir(), 'value="site" disabled>Robô: ainda não')
            for hora in ("", "23:59"):
                tela = self.abrir(self.campos() | {"caminho": "site", "hora": hora})
                self.assertIn("esse caminho não está pronto", tela)
        self.assertEqual((fila.ler(self.pasta)["posts"], self.x.pedidos), ([], []))
        (self.pasta / "PROVADO-site").write_text("texto imagem thread", encoding="utf-8")
        self.assertIn('value="site">Postar pelo robô', self.abrir())

    def test_clique_duplo_manda_uma_vez(self):
        campos = self.campos()
        toques = [threading.Thread(target=self.abrir, args=(campos,)) for _ in range(2)]
        for um in toques:
            um.start()
        for um in toques:
            um.join()
        self.assertEqual(self.no_ar(), ["first part", "second part"])

    def test_sem_o_numero_da_tela_nada_sai_e_ela_avisa(self):
        tela = self.abrir(self.campos() | {"nonce": "inventado"})
        self.assertIn("nada foi enviado", tela)
        self.assertEqual(self.x.pedidos, [])

    def test_copia_sem_x_falso_nao_publica(self):
        campos = self.campos()
        self.servidor.caminhos = None
        with self.assertRaises(urllib.error.HTTPError) as erro:
            self.abrir(campos)
        self.assertEqual(erro.exception.code, 403)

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

    def test_socket_ja_fechado_nao_passa_por_root(self):
        linha = "0: 0100007F:0001 0100007F:0002 06 00000000:00000000 00:00000000 00000000 0 0 0 1"
        with mock.patch.object(dono.Path, "read_text", lambda *_, **__: linha):
            self.assertIsNone(dono.quem_abriu(("127.0.0.1", 1), 2))


class Sessao(unittest.TestCase):
    def test_so_conta_como_sessao_com_o_cookie_de_login(self):
        with tempfile.TemporaryDirectory() as raiz:
            perfil = Path(raiz)
            self.assertFalse(site.com_sessao(perfil))
            (perfil / "Default").mkdir()
            with closing(sqlite3.connect(perfil / "Default/Cookies")) as base, base:
                base.execute("create table cookies (name text, host_key text)")
            self.assertFalse(site.com_sessao(perfil))
            with closing(sqlite3.connect(perfil / "Default/Cookies")) as base, base:
                base.execute("insert into cookies values ('auth_token', '.x.com')")
            self.assertTrue(site.com_sessao(perfil))


del Base

if __name__ == "__main__":
    unittest.main()
