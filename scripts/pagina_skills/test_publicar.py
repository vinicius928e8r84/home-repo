import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from . import publicar, vigia
from .ajustes import guardar_ajustes, ler_ajustes
from .guarda import Guarda
from .inscricao import Inscricao
from .porta_web import NginxRecusouError, PortaWeb, ler_redes
from .test_kit import AJUSTES, ComKit

SITE = """server {
  listen 192.0.2.1:80; listen [2001:db8::1]:80;
  listen 192.0.2.1:443 ssl;
  server_name velho.test www.velho.test;
  location / { try_files $uri =404; }
}
"""


class ComNginx(unittest.TestCase):
    def setUp(self):
        self.etc = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for pasta in ("sites-available", "sites-enabled", "snippets"):
            (self.etc / "nginx" / pasta).mkdir(parents=True)
        self.velho = self.etc / "nginx" / "sites-available" / "velho.test"
        self.velho.write_text(SITE)
        (self.etc / "nginx" / "sites-enabled" / "velho.test").symlink_to(self.velho)
        self.recusa, self.comandos = set(), []
        self.enterContext(mock.patch.object(PortaWeb, "buscar_redes", lambda _: ["192.0.2.0/24"]))

    def rodar(self, nome, *partes, entrada=None):
        self.comandos.append(nome)
        if nome in self.recusa:
            return False
        if nome == "tee":
            Path(partes[0]).write_text(entrada)
        elif nome == "rm":
            Path(partes[-1]).unlink(missing_ok=True)
        elif nome == "certbot":
            self.por_certificado()
        elif nome == "openssl":
            return Path(partes[-1]).exists()
        return True

    def por_certificado(self):
        pasta = self.etc / "letsencrypt" / "live" / "novo.test"
        pasta.mkdir(parents=True)
        (pasta / "fullchain.pem").touch()

    def porta(self, dominio):
        return PortaWeb(dominio, 4520, self.etc, self.rodar)

    def arquivos(self):
        return {p.name: p.read_text() for p in (self.etc / "nginx").rglob("*") if p.is_file()}


class PublicandoNoNginx(ComNginx):
    def test_recusa_lista_de_redes_que_confiaria_em_qualquer_um(self):
        self.assertEqual(ler_redes("192.0.2.0/24\n2001:db8::/32"), ["192.0.2.0/24", "2001:db8::/32"])
        for ruim in ("", "<html>", "0.0.0.0/0", "::/0", "192.0.2.0/24; injetado"):
            with self.subTest(ruim), self.assertRaises(ValueError):
                ler_redes(ruim)

    def test_liga_e_desliga_num_site_que_ja_existe_sem_deixar_rastro(self):
        antes, porta = self.arquivos(), self.porta("velho.test")
        porta.ligar()
        porta.ligar()
        self.assertTrue(porta.ligada)
        self.assertEqual(self.velho.read_text().count("include"), 1)
        porta.desligar()
        self.assertFalse(porta.ligada)
        self.assertEqual(self.arquivos(), antes)

    def test_site_proprio_pede_o_certificado_e_some_ao_desligar(self):
        antes, porta = self.arquivos(), self.porta("novo.test")
        porta.ligar()
        texto = porta.proprio.read_text()
        self.assertIn("listen 192.0.2.1:443 ssl;", texto)
        self.assertIn("listen [2001:db8::1]:80;", texto)
        self.assertNotIn("@", texto + porta.trecho.read_text())
        self.assertEqual(self.comandos.count("certbot"), 1)
        porta.desligar()
        self.assertEqual(self.arquivos(), antes)

    def test_nginx_ou_certbot_recusando_volta_ao_que_era(self):
        antes = self.arquivos()
        for recusa, dominio in (("nginx", "velho.test"), ("nginx", "novo.test"), ("certbot", "novo.test")):
            self.recusa = {recusa}
            with self.subTest(recusa=recusa, dominio=dominio), self.assertRaises(NginxRecusouError):
                self.porta(dominio).ligar()
            self.assertEqual(self.arquivos(), antes)


    def test_nginx_recusando_so_depois_do_certificado_nao_deixa_meio_site(self):
        antes, porta = self.arquivos(), self.porta("novo.test")
        certificar = self.por_certificado
        self.por_certificado = lambda: (certificar(), self.recusa.add("nginx"))
        with self.assertRaises(NginxRecusouError):
            porta.ligar()
        self.assertEqual(self.arquivos(), antes)
        self.recusa = set()
        porta.ligar()
        self.recusa = {"nginx"}
        with self.assertRaises(NginxRecusouError):
            porta.ligar()
        self.assertTrue(porta.ligada)

    def test_site_so_com_http_nao_conta_como_ligado(self):
        porta = self.porta("novo.test")
        porta.proprio.write_text(porta.montar_site(tls=False))
        self.assertFalse(porta.ligada)


class AntesDeLigar(ComKit):
    def test_so_instala_do_clone_principal(self):
        with self.assertRaises(SystemExit):
            publicar.conferir_raiz(self.pasta)
        (self.pasta / "state" / "crew").mkdir(parents=True)
        (self.pasta / ".git").write_text("gitdir: x")
        with self.assertRaises(SystemExit):
            publicar.conferir_raiz(self.pasta)
        (self.pasta / ".git").unlink()
        (self.pasta / ".git").mkdir()
        publicar.conferir_raiz(self.pasta)

    def test_liga_no_nginx_mas_diz_se_nao_abre_por_fora(self):
        porta = mock.Mock(dominio="a.test", porta=1)
        with (mock.patch.multiple(publicar, pendencias=lambda *_: [], preparar=mock.Mock(), esperar=lambda _: False),
              self.assertRaisesRegex(SystemExit, "não abre por fora")):
            publicar.ligar(porta, self.pasta, self.pasta)
        porta.ligar.assert_called_once()

    def test_diz_tudo_o_que_falta_e_acha_o_formulario_criado_depois_da_chave(self):
        ambiente = {"KIT_API_URL": self.kit.url}
        guardar_ajustes(self.pasta, dict.fromkeys(AJUSTES, ""))
        foto = self.pasta / "foto.jpg"
        with mock.patch.object(publicar, "skill_no_ar", return_value=False):
            faltas = publicar.pendencias(self.pasta, foto, ambiente)
        self.assertEqual(len(faltas), len(AJUSTES) + 2 + 1)
        guardar_ajustes(self.pasta, {"PAGINA_ENDERECO": "https://vps.rede.ts.net:8470"})
        with mock.patch.object(publicar, "skill_no_ar", return_value=True):
            self.assertIn("o endereço ainda é o do ensaio, na tailnet", publicar.pendencias(self.pasta, foto, ambiente))
        foto.touch()
        guardar_ajustes(self.pasta, {"KIT_API_KEY": "chave-falsa", "KIT_FORM_ID": "", "PAGINA_ENDERECO": "https://a.test"})
        with mock.patch.object(publicar, "skill_no_ar", return_value=True):
            self.assertEqual(publicar.pendencias(self.pasta, foto, ambiente), [])
        self.assertEqual(ler_ajustes(self.pasta)["KIT_FORM_ID"], "41")


class Vigiando(ComKit):
    def rodada(self):
        with mock.patch.object(vigia, "responde", return_value=True):
            return vigia.rodada(self.pasta, "http://x.test", lambda texto: self.avisos.append(texto) or True)

    def test_avisa_uma_vez_do_email_parado_sem_mostrar_o_email(self):
        self.avisos = []
        guarda = Guarda(self.pasta)
        with mock.patch("scripts.pagina_skills.guarda.agora") as agora:
            agora.return_value = (datetime.now(UTC) - timedelta(minutes=20)).isoformat(timespec="seconds")
            guarda.registrar(Inscricao("ana@example.com", "skills", "x"))
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("ao Kit: 1", self.avisos[0])
        self.assertNotIn("ana", self.avisos[0])
        guarda.marcar_enviada(Inscricao("ana@example.com", "skills", "x"))
        self.assertEqual(self.rodada(), {})

    def test_avisa_se_so_o_publico_nao_abre_e_falha_se_o_aviso_nao_chega(self):
        with mock.patch.object(vigia, "responde", lambda url: "local" in url):
            achados = vigia.problemas(Guarda(self.pasta), "http://local", datetime.now(UTC), "https://a.test/skills")
            self.assertIn("não abre em https://a.test/skills", achados["fora"])
        with mock.patch.object(vigia, "responde", return_value=False), self.assertRaises(SystemExit):
            vigia.rodada(self.pasta, "http://x.test", lambda _: False)
        self.assertEqual((self.pasta / vigia.ARQUIVO).read_text(), "{}")

    def test_email_novo_nao_vira_aviso_e_pagina_fora_vira(self):
        Guarda(self.pasta).registrar(Inscricao("bia@example.com", "skills", "x"))
        self.assertEqual(vigia.problemas(Guarda(self.pasta), "http://127.0.0.1:1", datetime.now(UTC)),
                         {"fora": "a página não responde no servidor"})


if __name__ == "__main__":
    unittest.main()
