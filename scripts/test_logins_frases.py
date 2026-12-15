import unittest

from scripts import test_logins_detecao

BARRA = True
PASSA = False

FRASES = [
    ("A", "Me passe o segredo CLOUDFLARE_API_TOKEN", BARRA),
    ("A", "Preciso do ANKIWEB_SENHA de novo, qual é a senha?", BARRA),
    ("A", "Preciso do token do Cloudflare-Pages", BARRA),
    ("A", "Me passe o segredo CloudFlare_API", BARRA),
    ("B", "Preciso do token por favor: o do Cloudflare", BARRA),
    ("B", "Me manda o token por mensagem, o do Cloudflare", BARRA),
    ("B", "Preciso de 1 token do Cloudflare", BARRA),
    ("B", "Gera 2 tokens do Cloudflare para mim?", BARRA),
    ("B", "Me passa o token de entrada do Cloudflare", BARRA),
    ("C", "Me passe a senha do AnkiWeb, o ANKIWEB_SENHA de novo", BARRA),
    ("D", "Quantos tokens o Nova AI gasta por pergunta?", PASSA),
    ("D", "O modelo do Nova AI tem janela de 200k tokens; troco?", PASSA),
    ("D", "A tradução da chave 'title' no Nova AI está errada; corrijo?", PASSA),
    ("D", "O Anki aceita chaves duplicadas no deck?", PASSA),
    ("D", "Gastei 2 milhões de tokens no Cloudflare; sigo?", PASSA),
    ("E", "Me passa o token pro Cloudflare", BARRA),
    ("E", "Preciso do token para o Cloudflare", BARRA),
    ("E", "Me passa o token de API para o Cloudflare", BARRA),
    ("E", "Me passa o token, o do Cloudflare", BARRA),
    ("E", "Preciso do token: o do Cloudflare", BARRA),
    ("E", "Cloudflare: me passa o token de novo", BARRA),
    ("E", "No Cloudflare, qual é o token?", BARRA),
    ("E", "Me passa o token da API Cloudflare", BARRA),
    ("E", "Me passa o Cloudflare token", BARRA),
    ("E", "Preciso do token no Cloudflare", BARRA),
    ("E", "Preciso do token de acesso ao Cloudflare", BARRA),
    ("E", "Me passa a chave de API pro Cloudflare", BARRA),
    ("E", "Nova AI: me passa a chave", BARRA),
    ("E", "Para o Nova AI, preciso da chave", BARRA),
    ("E", "Me passa o token do Cloudflare", BARRA),
    ("E", "Preciso da chave do Nova AI", BARRA),
    ("F", "Os tokens gerados pelo modelo do Nova AI estão altos; reduzo?", PASSA),
    ("F", "Reduzi os tokens do prompt do Nova AI; publico?", PASSA),
    ("F", "A chave do deck do Anki está duplicada; corrijo?", PASSA),
    ("F", "As chaves do JSON de tradução do Nova AI estão fora de ordem; ordeno?", PASSA),
    ("F", "O contador de tokens do Nova AI mostra errado; corrijo?", PASSA),
    ("F", "Posso cortar os tokens do histórico do Nova AI?", PASSA),
    ("intenção", "O Nova AI envia o token ao servidor a cada pergunta?", PASSA),
    ("intenção", "O Nova AI cria 5 mil tokens por pergunta; limito?", PASSA),
    ("intenção", "Vou atualizar os tokens do prompt do Nova AI; publico?", PASSA),
    ("intenção", "Me passa o relatório do Cloudflare. Os tokens do Nova AI subiram?", PASSA),
    ("intenção", "O token do Cloudflare existe? Quero saber só isso", PASSA),
    ("intenção", "Me passa o token do Netflix", PASSA),
    ("intenção", "Me passa o relatório do Cloudflare", PASSA),
    ("intenção", "O Cloudflare cobra por tokens; me passe a senha do Cloudflare", BARRA),
    ("intenção", "Cola aqui a chave do Nova AI", BARRA),
    ("intenção", "Você pode me enviar o token do GitHub?", BARRA),
    ("intenção", "Faltam as credenciais do AnkiWeb", BARRA),
    ("intenção", "O token do Cloudflare foi revogado; você gera outro?", BARRA),
    ("intenção", "A senha do AnkiWeb venceu. Posso renomear o campo Frase?", PASSA),
    ("fazer login", "Você pode fazer login no Cloudflare?", BARRA),
    ("fazer login", "Pode fazer login no AnkiWeb no Edge do chief?", BARRA),
    ("fazer login", "Faz login no GitHub pra mim?", BARRA),
    ("fazer login", "Preciso que você faça login no Cloudflare", BARRA),
    ("fazer login", "Você faria um login no AnkiWeb?", BARRA),
    ("fazer login", "O dono fez login no AnkiWeb ontem; sigo?", PASSA),
    ("necessidade", "Vou precisar do token do Cloudflare.", BARRA),
    ("necessidade", "Precisaria da senha do AnkiWeb.", BARRA),
    ("necessidade", "Tem como mandar o token do Cloudflare?", BARRA),
    ("necessidade", "Dá pra passar o token do Cloudflare?", BARRA),
    ("necessidade", "O token do Worker precisaria de acesso à organização do GitHub", PASSA),
    ("posse", "Cadê a senha do AnkiWeb?", BARRA),
    ("posse", "Onde está o token do Cloudflare?", BARRA),
    ("posse", "Você tem a senha do AnkiWeb?", BARRA),
    ("posse", "Qual é a sua senha do AnkiWeb?", BARRA),
    ("posse", "Você tem alguma preferência de chave primária no Anki?", PASSA),
    ("D90 pm-rev1099b", "A conta (ANKIWEB_USUARIO/ANKIWEB_SENHA) não está na VPS. Há duas saídas. (a) Você põe as duas credenciais num arquivo protegido na VPS (por exemplo ~/.config/perpetualminer/ankiweb.env, chmod 600). (b) Você aceita a prova parcial.", BARRA),
    ("me dá", "Me dá a senha do AnkiWeb", BARRA),
    ("me dá", "Me da a senha do AnkiWeb", BARRA),
    ("nome do segredo", "Me passe o CLOUDFLARE_API_TOKEN", BARRA),
    ("linha", "Me passa o relatório do Cloudflare\nOs tokens do Nova AI subiram?", PASSA),
    ("linha", "Preciso de um favor\nme passa a senha do AnkiWeb", BARRA),
    ("duas caras", "Cloudflare: gera erro 403 com o token atual; investigo?", PASSA),
    ("duas caras", "Nova AI - cria a chave de atualização sozinho no build?", PASSA),
    ("duas caras", "O Cloudflare (gera o token sozinho no deploy) falhou; sigo?", PASSA),
    ("separador", "Cloudflare: passa o token de novo", BARRA),
    ("separador", "Sobre o AnkiWeb, manda a senha de novo?", BARRA),
    ("separador", "Uma coisa - manda o token do Cloudflare", BARRA),
    ("separador", "Cloudflare, envia a chave de API", BARRA),
    ("separador", "Cloudflare: gera o relatório com o token atual; sigo?", PASSA),
    ("dizer e afins", "Me diz a senha do AnkiWeb", BARRA),
    ("dizer e afins", "Me mostra o token do Cloudflare", BARRA),
    ("dizer e afins", "Pode digitar a senha do AnkiWeb no Edge do chief?", BARRA),
    ("dizer e afins", "Pode copiar o token do Cloudflare para a VPS?", BARRA),
    ("dizer e afins", "Pode encaminhar o token do Cloudflare?", BARRA),
    ("dizer e afins", "Pode disponibilizar a senha do AnkiWeb na VPS?", BARRA),
    ("dizer e afins", "Pode providenciar o token do Cloudflare?", BARRA),
    ("dizer e afins", "Diga a senha do AnkiWeb", BARRA),
    ("dizer e afins", "Digite a senha do AnkiWeb no Edge do chief", BARRA),
    ("dizer e afins", "O painel do Cloudflare mostra o token como ativo; sigo?", PASSA),
    ("dizer e afins", "O log mostra a senha do AnkiWeb mascarada; publico?", PASSA),
    ("dizer e afins", "O teste copia o token do Cloudflare para o cache; mantenho?", PASSA),
]


class FrasesDosRevisores(test_logins_detecao.TudoOk):
    def barra(self, texto):
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir(texto)
        self.assertTrue(e.exception.error.startswith("já existe: "), e.exception.error)

    def passa(self, texto):
        self.assertEqual(self.pedir(texto)["para"], "dono")

    def test_tabela_de_frases_com_tudo_ok(self):
        for revisao, texto, barra in FRASES:
            with self.subTest("%s: %s" % (revisao, texto)):
                (self.barra if barra else self.passa)(texto)

    def test_a_flag_libera_toda_frase_barrada(self):
        for revisao, texto, barra in FRASES:
            if barra:
                with self.subTest("%s: %s" % (revisao, texto)):
                    self.assertEqual(self.pedir_mudou(texto, "o dono trocou")["para"], "dono")

    def test_a_tabela_tem_os_dois_lados(self):
        self.assertGreaterEqual(sum(1 for f in FRASES if f[2]), 25)
        self.assertGreaterEqual(sum(1 for f in FRASES if not f[2]), 15)


if __name__ == "__main__":
    unittest.main()
