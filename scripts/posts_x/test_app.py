import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from pathlib import Path
from unittest import mock

from scripts.posts_x import api, app, conectar, dono, fila, marcar, publicar, revisar
from scripts.posts_x.x_falso import XFalso

PNG = b"\x89PNG um"
OUTRO = b"\x89PNG dois"


class Morreu(BaseException):
    pass


class CaiNaSegunda(api.Api):
    def publicar(self, parte, anexo=None, resposta_a=None):
        if resposta_a:
            raise Morreu
        return super().publicar(parte, anexo, resposta_a)


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona/posts"
        self.pasta.mkdir(parents=True)
        (self.pasta / "LIGADO-api").touch()
        um, dois = (revisar.guardar_imagem(self.pasta, dados) for dados in (PNG, OUTRO))
        versao = {"n": 1, "texto": "first part", "imagem": um, "mudou": "", "resposta": {"texto": "second part", "imagem": dois}}
        post = {"id": "a", "titulo": "A", "estado": "para revisar", "versoes": [versao], "comentarios": []}
        revisar.gravar(self.pasta, {"posts": [post | {"opcoes": {"textos": [], "imagens": [um, dois]}}]})
        self.x = XFalso()
        self.addCleanup(self.x.fechar)
        self.hora = (marcar.agora_no_fuso(self.pasta) + timedelta(days=1)).replace(second=0, microsecond=0)

    def agendar(self):
        pedido = {"id": "a", "versao": 1, "dia": f"{self.hora:%Y-%m-%d}", "hora": f"{self.hora:%H:%M}"}
        marcar.agendar(self.pasta, pedido)

    def rodar(self, depois=1, classe=api.Api):
        self.x.agora = self.hora + timedelta(minutes=depois)
        caminho = classe(lambda: ("42", {}), self.x.base, (self.pasta / "PARAR").exists)
        return publicar.rodar(self.pasta, self.x.agora, {"api": caminho})

    def enviados(self):
        return [corpo for rota, corpo in self.x.pedidos if rota == "post"]

    def agenda(self):
        return marcar.agenda_de(fila.ler(self.pasta), "a")


class Agenda(Base):
    def test_thread_sai_na_hora_com_as_duas_imagens(self):
        self.agendar()
        self.assertEqual(self.rodar(-5), [])
        self.assertEqual(self.enviados(), [])
        self.rodar()
        um, dois = self.enviados()
        self.assertEqual((um["text"], dois["text"]), ("first part", "second part"))
        self.assertIn("reply", dois)
        self.assertEqual(len(self.x.imagens), 2)
        self.assertNotEqual(*self.x.imagens)
        self.assertEqual((self.agenda()["estado"], self.agenda()["no_ar"]), ("publicado", 2))
        self.rodar(60)
        self.assertEqual(len(self.enviados()), 2)

    def test_desligado_nao_envia_e_nao_posta_agora(self):
        (self.pasta / "LIGADO-api").unlink()
        self.agendar()
        self.assertEqual(self.rodar(), [])
        with self.assertRaises(revisar.Recusa):
            marcar.agora(self.pasta, {"id": "a", "versao": 1})
        self.assertEqual(self.x.pedidos, [])

    def test_comentar_no_app_tira_da_agenda(self):
        self.agendar()
        app.agir(self.pasta, "comentar", {"id": "a", "versao": 1, "comentario": "muda"})
        self.assertIsNone(self.agenda())
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_mudanca_feita_por_outra_pagina_nao_sai(self):
        self.agendar()
        revisar.agir(self.pasta, "salvar", {"id": "a", "versao": 1, "texto": "other"})
        self.rodar()
        self.assertEqual(self.enviados(), [])
        self.assertIn("depois do seu sim", self.agenda()["aviso"])

    def test_imagem_da_resposta_trocada_nao_sai(self):
        self.agendar()
        post = fila.ler(self.pasta)["posts"][0]
        (self.pasta / "anexos" / post["anexo_resposta"]).write_bytes(PNG + b"x")
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_atraso_de_mais_de_duas_horas_pede_outro_sim(self):
        self.agendar()
        self.assertIn("2 h", self.rodar(121)[0])
        self.assertEqual(self.enviados(), [])

    def test_parar_e_soltar(self):
        self.agendar()
        marcar.parar(self.pasta)
        self.assertEqual(self.rodar(), [])
        marcar.soltar(self.pasta)
        self.assertEqual(self.agenda()["estado"], "marcado")
        marcar.tirar(self.pasta, "a")
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_postar_agora(self):
        caminho = api.Api(lambda: ("42", {}), self.x.base)
        self.x.agora = marcar.agora_no_fuso(self.pasta)
        resposta, _ = marcar.agora(self.pasta, {"id": "a", "versao": 1}, {"api": caminho})
        self.assertTrue(resposta["publicado"])
        self.assertEqual(len(resposta["links"]), 2)


class MeioDaThread(Base):
    def conferir_que_nao_repete(self, total, estado):
        self.assertEqual((self.agenda()["estado"], self.agenda()["no_ar"]), (estado, 1))
        self.rodar(60)
        self.assertEqual(len(self.enviados()), total)

    def test_x_recusa_a_segunda(self):
        self.agendar()
        self.x.falhas["post"] = [None, (403, "no")]
        self.assertIn("1 de 2", self.rodar()[0])
        self.conferir_que_nao_repete(2, "parado")

    def test_x_nao_confirma_a_segunda(self):
        self.agendar()
        self.x.falhas["post"] = [None, "cai_depois"]
        self.assertIn("Não sei se saiu", self.rodar()[0])
        self.conferir_que_nao_repete(2, "duvida")

    def test_vps_reinicia_antes_da_segunda(self):
        self.agendar()
        with self.assertRaises(Morreu):
            self.rodar(classe=CaiNaSegunda)
        self.assertEqual(self.agenda()["estado"], "enviando")
        self.assertIn("1 de 2", self.rodar(5)[0])
        self.conferir_que_nao_repete(1, "duvida")


class Furos(Base):
    def anotar(self, frase):
        notas = self.pasta / "notas.jsonl"
        nota = {"evento": "e1", "tipo": "nota", "texto": frase, "ponto": {"versao": "a@1"}}
        notas.write_text(json.dumps(nota) + "\n")
        (self.pasta / "barra.json").write_text(json.dumps({"notas": str(notas)}))

    def test_nota_na_barra_depois_do_sim_segura(self):
        self.agendar()
        self.anotar("nao posta")
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_nota_anterior_ao_sim_nao_segura(self):
        self.anotar("gostei")
        self.agendar()
        self.rodar()
        self.assertEqual(len(self.enviados()), 2)

    def test_pedido_recusado_nao_mexe_na_agenda(self):
        self.agendar()
        for acao, extra in (("editar", {}), ("comentar", {"comentario": ""})):
            with self.assertRaises(revisar.Recusa):
                app.agir(self.pasta, acao, {"id": "a", "versao": 1, **extra})
        self.assertEqual(self.agenda()["estado"], "marcado")

    def test_comentario_reenviado_nao_desfaz_o_agendamento_novo(self):
        pedido = {"id": "a", "versao": 1, "comentario": "muda", "uid": "u1"}
        app.agir(self.pasta, "comentar", pedido)
        self.agendar()
        app.agir(self.pasta, "comentar", pedido)
        self.assertEqual(self.agenda()["estado"], "marcado")

    def test_thread_pela_metade_continua_visivel_e_pode_continuar(self):
        self.agendar()
        self.x.falhas["post"] = [None, (403, "no")]
        self.rodar()
        app.agir(self.pasta, "comentar", {"id": "a", "versao": 1, "comentario": "um"})
        app.agir(self.pasta, "comentar", {"id": "a", "versao": 1, "comentario": "dois"})
        self.assertEqual((self.agenda()["estado"], self.agenda()["no_ar"]), ("parado", 1))
        self.hora += timedelta(hours=1)
        self.agendar()
        self.rodar()
        self.assertEqual((self.agenda()["estado"], self.agenda()["no_ar"]), ("publicado", 2))
        self.assertEqual([p["text"] for p in self.enviados()].count("first part"), 1)

    def test_tirar_thread_pela_metade_nao_volta_pelo_retomar(self):
        self.agendar()
        self.x.falhas["post"] = [None, (403, "no")]
        self.rodar()
        marcar.tirar(self.pasta, "a")
        estado = fila.ler(self.pasta)
        rodada = publicar.Rodada(estado, self.pasta, self.hora + timedelta(minutes=20), {})
        publicar.retomar(rodada, estado["posts"][0]["id"])
        fila.gravar(estado, self.pasta)
        self.rodar(60)
        self.assertEqual(len(self.enviados()), 2)

    def test_reagendar_dias_depois_acha_o_que_foi_postado_a_mao(self):
        self.agendar()
        self.x.falhas["post"] = [(403, "no")]
        self.rodar()
        self.x.agora = self.hora + timedelta(minutes=10)
        api.Api(lambda: ("42", {}), self.x.base).publicar("first part")
        self.hora += timedelta(days=2)
        with mock.patch.object(marcar, "agora_no_fuso", return_value=self.hora - timedelta(minutes=1)):
            self.agendar()
        self.rodar()
        self.assertEqual([p["text"] for p in self.enviados()].count("first part"), 2)

    def test_retomar_nao_publica_fora_da_janela(self):
        self.hora -= timedelta(hours=23)
        self.agendar()
        self.x.falhas["post"] = [(403, "no")]
        self.rodar()
        estado = fila.ler(self.pasta)
        rodada = publicar.Rodada(estado, self.pasta, self.hora + timedelta(hours=15), {})
        publicar.retomar(rodada, estado["posts"][0]["id"])
        fila.gravar(estado, self.pasta)
        self.rodar(15 * 60)
        self.assertEqual(len(self.enviados()), 1)

    def test_link_e_horario_ocupado_sao_recusados_ao_marcar(self):
        dados = revisar.ler(self.pasta)
        dados["posts"].append(json.loads(json.dumps(dados["posts"][0])) | {"id": "b"})
        dados["posts"][1]["versoes"][0]["texto"] = "see example.com now"
        revisar.gravar(self.pasta, dados)
        pedido = {"id": "b", "versao": 1, "dia": f"{self.hora:%Y-%m-%d}", "hora": f"{self.hora:%H:%M}"}
        with self.assertRaisesRegex(revisar.Recusa, "link"):
            marcar.agendar(self.pasta, pedido)
        self.agendar()
        with self.assertRaisesRegex(revisar.Recusa, "30 minutos"):
            marcar.agendar(self.pasta, pedido)

    def test_horario_perdido_aparece_parado_mesmo_desligado(self):
        self.agendar()
        estado = fila.ler(self.pasta)
        estado["posts"][0]["quando"] = (self.hora - timedelta(days=3)).isoformat()
        self.assertEqual(marcar.agenda_de(estado, "a")["estado"], "parado")


class Conectar(Base):
    def conexao(self, nome):
        def chamar(url, dados=None, cabecalhos=None):
            if url.endswith("/token"):
                return {"access_token": "a", "refresh_token": "r", "expires_in": 7200}
            return {"data": {"id": "1", "username": nome}}

        leitor = self.pasta / "leitor.json"
        leitor.write_text(json.dumps({"client_id": "c", "client_secret": "s"}))
        arquivo = self.pasta / "cfg/conta.json"
        return conectar.Conexao("https://h/conectar/volta", arquivo, leitor, chamar), arquivo

    def entrar(self, nome):
        conexao, arquivo = self.conexao(nome)
        codigo, destino = conexao.comecar()
        self.assertEqual(codigo, 303)
        self.assertIn("tweet.write", destino)
        estado = next(iter(conexao.pedidos))
        return conexao.voltar({"state": estado, "code": "x"})[0], arquivo

    def test_outra_conta_e_recusada(self):
        codigo, arquivo = self.entrar("outra")
        self.assertEqual((codigo, arquivo.exists()), (403, False))

    def test_a_conta_certa_fica_guardada(self):
        codigo, arquivo = self.entrar("FromVinicius")
        self.assertEqual((codigo, arquivo.exists()), (200, True))


class Servidor(Base):
    def setUp(self):
        super().setUp()
        novo = app.servidor(self.pasta, 0, self.pasta, conectar.Conexao("https://h/conectar/volta", self.pasta / "nada"))
        novo.avisar = lambda *_: True
        self.servidor_de_teste = novo
        threading.Thread(target=novo.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(novo.server_close)
        self.addCleanup(novo.shutdown)
        self.servidor, self.base = novo, f"http://127.0.0.1:{novo.server_port}"

    def pedir(self, caminho, corpo=None, cabecalhos=None):
        pedido = urllib.request.Request(self.base + caminho, corpo, cabecalhos or {})
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, resposta.read()
        except urllib.error.HTTPError as erro:
            return erro.code, erro.read()

    def agir(self, acao, **pedido):
        cabecalhos = {"X-Na-Mao": "1"}
        codigo, corpo = self.pedir(f"/app/{acao}", json.dumps({"id": "a", "versao": 1} | pedido).encode(), cabecalhos)
        return codigo, json.loads(corpo)

    def lista(self):
        dados = json.loads(self.pedir("/app/dados.json")[1])
        return [p["id"] for p in dados["posts"]], [p["id"] for p in dados["recusados"]]

    def test_recusado_sai_da_lista_e_da_agenda_e_volta_para_revisar(self):
        self.agendar()
        self.assertEqual(self.agir("recusar")[0], 200)
        self.assertEqual((self.lista(), self.agenda()), (([], ["a"]), None))
        self.rodar()
        self.assertEqual(self.enviados(), [])
        self.assertEqual(self.agir("recuperar")[0], 200)
        self.assertEqual(self.lista(), (["a"], []))
        self.assertEqual(revisar.ler(self.pasta)["posts"][0]["estado"], "para revisar")

    def test_o_que_saiu_nao_se_recusa(self):
        self.agendar()
        self.rodar()
        self.assertEqual(self.agir("recusar")[0], 409)

    def test_na_pasta_de_verdade_so_o_dono_muda(self):
        self.servidor_de_teste.real = True
        for acao in ("aprovar", "agora", "agendar", "recusar", "parar"):
            self.assertEqual(self.agir(acao)[0], 403, acao)
        self.assertEqual(revisar.ler(self.pasta)["posts"][0]["estado"], "para revisar")

    def test_dados_pedidos_e_arquivos(self):
        dados = json.loads(self.pedir("/app/dados.json")[1])
        self.assertEqual(len(dados["posts"][0]["partes"]), 2)
        self.assertIsNone(dados["posts"][0]["anterior"])
        self.assertEqual(self.pedir("/app/parar", b"{}")[0], 403)
        self.assertFalse((self.pasta / "PARAR").exists())
        self.assertEqual(self.pedir("/app/parar", b"{}", {"X-Na-Mao": "1"})[0], 200)
        self.assertTrue((self.pasta / "PARAR").exists())
        self.assertEqual(self.pedir("/app/../posts/barra.json")[0], 404)
        self.assertEqual(self.pedir("/app/LIGADO-api")[0], 404)

    def mandar(self, acao):
        corpo = json.dumps({"id": "a", "versao": 1}).encode()
        return self.pedir(f"/app/{acao}", corpo, {"X-Na-Mao": "1"})[0]

    def test_nos_dados_de_verdade_so_o_dono_aprova_ou_posta(self):
        self.servidor.real = True
        self.servidor.caminhos = {"api": api.Api(lambda: ("42", {}), self.x.base)}
        for acao in ("aprovar", "agora"):
            with self.subTest(acao):
                self.assertEqual(self.mandar(acao), 403)
        self.assertEqual((revisar.ler(self.pasta)["posts"][0]["estado"], self.agenda()), ("para revisar", None))
        with mock.patch.object(dono, "e_o_dono", lambda _: True):
            self.assertEqual((self.mandar("aprovar"), self.mandar("agora")), (200, 200))

    def test_so_o_app_de_verdade_avisa_o_chief(self):
        with mock.patch.object(app.mao.subprocess, "run") as rodou, mock.patch.object(app.mao, "em_teste", lambda: False):
            copia = app.servidor(self.pasta, 0, self.pasta, None)
            self.addCleanup(copia.server_close)
            copia.avisar("x-posts: o dono AGENDOU")
            copia.avisar("x-posts: o dono AGENDOU", "home-x-posts")
            rodou.assert_not_called()
            with mock.patch.object(app.fila, "PASTA", self.pasta):
                real = app.servidor(self.pasta, 0, self.pasta, None)
            self.addCleanup(real.server_close)
            real.avisar("x-posts: o dono AGENDOU")
            rodou.assert_called_once()

    def test_copia_sem_x_falso_nao_posta_agora(self):
        with mock.patch.object(publicar, "rodar", return_value=[]) as rodar:
            self.assertEqual(self.mandar("agora"), 403)
        rodar.assert_not_called()

    def test_nenhuma_pagina_do_app_entra_num_quadro(self):
        (self.pasta / "index.html").write_text("<body></body>")
        for caminho in ("/app/", "/app/dados.json", "/postar", "/conectar"):
            with urllib.request.urlopen(self.base + caminho, timeout=5) as resposta:
                cabecalhos = resposta.headers
            self.assertEqual(cabecalhos["X-Frame-Options"], "DENY", caminho)
            self.assertIn("frame-ancestors 'none'", cabecalhos["Content-Security-Policy"], caminho)

    def test_barra_so_na_pagina_de_conectar(self):
        (self.pasta / "barra.json").write_text(json.dumps({"script": "https://casa:1/barra.js"}))
        with urllib.request.urlopen(self.base + "/conectar", timeout=5) as resposta:
            regras, pagina = resposta.headers["Content-Security-Policy"], resposta.read()
        self.assertIn(b'src="https://casa:1/barra.js"', pagina)
        self.assertIn(b"https://h/conectar/volta", pagina)
        self.assertIn("style-src https://casa:1", regras)
        self.assertIn(f"script-src {conectar.SELO_DE_COPIAR} https://casa:1", regras)
        self.assertEqual(pagina.count(conectar.COPIAR.encode()), 1)
        volta = self.pedir("/conectar/volta?state=x&code=y")[1]
        self.assertNotIn(b"barra.js", volta)


if __name__ == "__main__":
    unittest.main()
