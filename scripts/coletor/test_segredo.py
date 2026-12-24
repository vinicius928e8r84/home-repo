import json
import time
import unittest

from scripts.coletor import segredo

A = "aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA"
HEXA = "3f9a1c7e5b2d8046" + "af13ce97b5d20864"
AWS_ID = "AK" + "IAZ7Q3INVENTADA2X"
AWS = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYzzINVENTAD"
JWT = "ey" + "JhbGciOiJIUzI1NiJ9.ey" + "JzdWIiOiIxMjM0In0.dBjftJeZ4CVPmB92K27u"
CORPO = "MIIEow/BAA+KCaB3dE5/gH7jK9m+N1pQ2rS/4tU6vW8+xY0zA/bC"
FRASE = "cavaloazul" + "forte"
CURTA = "s3nh4F0rte"
SIMPLES = "abc12345xyz"

COM_PREFIXO = {
    "github": ("gh" + "p_" + A + "abcd", A),
    "github fino": ("github" + "_pat_11AB" + A, A),
    "openai": ("sk" + "-proj-" + A, A),
    "anthropic": ("sk" + "-ant-api03-" + A + "-" + A, A),
    "google": ("AI" + "zaSy" + A + "b", A),
    "google oauth": ("ya" + "29." + A, A),
    "slack": ("xo" + "xb-123456789012-" + A[:24], A[:24]),
    "npm": ("np" + "m_" + A, A),
    "stripe": ("sk" + "_live_" + A, A),
    "hugging face só de letras": ("h" + "f_" + "aBcDeFgHiJkLmNoPqRsTuV", "aBcDeFgHiJkLmNoPqRsTuV"),
    "telegram": ("7123456789" + ":AAH" + A, A),
    "aws id": (AWS_ID + "4", AWS_ID),
    "jwt": (JWT, JWT[-20:]),
    "webhook do slack": ("https://hooks.slack" + ".com/services/T0AAAA/B0BBBB/" + A[:24], A[:24]),
}
SO_O_PREFIXO_DENUNCIA = (
    *("gh" + "p_", "github" + "_pat_", "gl" + "pat-", "np" + "m_", "sk" + "-ant-", "sk" + "-proj-"),
    *("sk" + "_live_", "sk" + "_test_", "xo" + "xb-", "xa" + "pp-", "AI" + "za", "7123456789" + ":AA"),
)
NOMEADOS = {
    "token curto dito": ("o token: ab12" + "cd3", "ab12" + "cd3"),
    "cookie só de letras": ("Cookie: sessao=" + FRASE, FRASE),
    "variável de ambiente": ("MEU_TOKEN=" + A[:20], A[:20]),
    "variável com password": ("DB_PASSWORD=" + SIMPLES, SIMPLES),
    "variável com api key": ("export SERVICO_API_KEY=" + SIMPLES, SIMPLES),
    "variável terminada em key": ("AWS_SECRET_ACCESS_KEY=" + AWS, AWS),
    "arquivo de credenciais": ("aws_secret_access_key = " + AWS, AWS),
    "entre aspas": (f'SECRET="{SIMPLES}"', SIMPLES),
    "json": (json.dumps({"password": SIMPLES}), SIMPLES),
    "json dentro de json": (json.dumps(json.dumps({"password": SIMPLES})), SIMPLES),
    "json sem espaço": ('{"token":"abc123' + 'def456"}', "abc123def456"),
    "json da aws": (json.dumps({"SecretAccessKey": AWS}), AWS),
    "frase com espaços entre aspas": ('{"senha": "um dois tres"}', "dois"),
    "senha só de letras": ("senha: " + FRASE, FRASE),
    "senha dita na fala": ("a senha do wifi é " + SIMPLES, SIMPLES),
    "senha sem sinal": ("password " + SIMPLES, SIMPLES),
    "bearer": ("Authorization: Bearer " + A[:20], A[:20]),
    "cookie": ("Cookie: sessionid=" + HEXA, HEXA),
}
EM_URL = {
    "banco": (f"postgres://app:{CURTA}@db.exemplo/x", CURTA),
    "site": (f"https://maria:{CURTA}@git.exemplo/r.git", CURTA),
    "só a chave": (f"https://{A}@git.exemplo/r.git", A),
    "parâmetro": ("https://a.exemplo/x?sig=" + "zzyyxx&b=1", "zzyyxx"),
}
SOLTOS = {
    "aws": (AWS, AWS),
    "hexadecimal": (HEXA, HEXA),
    "hexadecimal depois de igual": ("x=" + HEXA, HEXA),
    "no fim da frase": (f"usa {A}{A}.", A),
}
PARTIDOS = {
    "github cedo": ("gh" + "p_aB3dE5gH7j\nK9mN1pQ2rS4tU6vW8xY0", "K9mN1pQ2rS4tU6vW8xY0"),
    "anthropic, resto curto": ("sk" + "-ant-api03-" + A + "\n4tU6vW8xY0zAbCdEf12G", "4tU6vW8xY0zAbCdEf12G"),
    "google": ("AI" + "zaSyaB3dE5gH7jK9\nmN1pQ2rS4tU6vW8xY0zA", "mN1pQ2rS4tU6vW8xY0zA"),
    "três linhas citadas": ("sk" + f"-proj-{A[:16]}\n> {A[16:]}\n> {A[:12]}", A[:12]),
    "dentro de json": (json.dumps("sk" + "-ant-api03-" + A[:16] + "\n" + A[16:]), A[16:]),
    "variável": ("MEU_TOKEN=" + A[:20] + "\n" + A[20:], A[20:]),
    "jwt": (JWT.replace(".", "\n.", 1), JWT[-20:]),
}
FALA_NORMAL = (
    "a senha é a mesma de sempre",
    "a senha é obrigatória",
    "senha: obrigatória",
    "senha: incorreta",
    "o token acabou",
    "os tokens: 45000 por dia",
    "max_tokens=4096 e total_tokens: 120000",
    "o token é caro demais, usa o gpt-5.6-sol",
    "token: quanto a gente gasta por dia?",
    "segredo do vídeo: começar pelo resultado",
    "a api key eu mando depois",
    "o secret: guarda num arquivo, nunca no chat",
    "o basic do plano é suficiente",
    "cookie: aceita tudo e segue",
    "a chave é postar todo dia às 18:30",
    "risk-assessment-2026 e task-force-2026-final",
    "sk-learn e hf_hub_download",
    "video-1-cena-2-tomada-3-v4-final-2026-12-24",
    "scripts/video/cenas/abertura2026/PainelDeControle/quadro.html",
    "test_a_fala_do_dono_de_2026_continua_igual_ao_original_2",
    "https://github.com/dona/projeto/commit/" + "a1" * 20,
    "http://localhost:4388/session/0c20f4582b916823?pagina=2",
    "00000000-1111-4222-8333-" + "444455556666",
    "manda para dona@exemplo.com às 10:30",
    "SENHA=$MINHA_SENHA e TOKEN=<seu token>",
)


class SemSegredo(unittest.TestCase):
    def conferir(self, casos):
        for nome, (texto, valor) in casos.items():
            for inteiro in (texto, f"antes {texto} depois"):
                with self.subTest(caso=nome, inteiro=inteiro == texto):
                    limpo = segredo.sem_segredo(inteiro)
                    self.assertNotIn(valor, limpo)
                    self.assertIn("[segredo]", limpo)

    def test_chave_com_prefixo_conhecido(self):
        self.conferir(COM_PREFIXO)

    def test_prefixo_basta_mesmo_quando_o_resto_parece_palavra(self):
        for prefixo in SO_O_PREFIXO_DENUNCIA:
            with self.subTest(prefixo=prefixo):
                chave = prefixo + FRASE + FRASE
                self.assertEqual(segredo.sem_segredo(f"{chave} e {chave}"), "[segredo] e [segredo]")

    def test_valor_com_nome_de_segredo(self):
        self.conferir({nome: caso for nome, caso in NOMEADOS.items() if nome != "senha só de letras"})
        self.assertEqual(segredo.sem_segredo("senha: " + FRASE), "senha: [segredo]")

    def test_senha_em_endereco(self):
        self.conferir(EM_URL)

    def test_chave_solta(self):
        self.conferir(SOLTOS)

    def test_chave_partida_em_linhas(self):
        self.conferir(PARTIDOS)

    def test_chave_privada_em_varias_linhas(self):
        for especie in ("RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "PRIVATE KEY", "PGP PRIVATE KEY BLOCK"):
            inteira = f"-----BEGIN {especie}-----\n{CORPO}\n{CORPO[::-1]}\n-----END {especie}-----"
            for texto in (inteira, json.dumps(inteira), inteira.split("-----END")[0]):
                with self.subTest(especie=especie):
                    limpo = segredo.sem_segredo(texto)
                    self.assertNotIn(CORPO, limpo)
                    self.assertNotIn(CORPO[::-1], limpo)

    def test_tira_todos_e_deixa_o_resto(self):
        chave = "gh" + "p_" + A
        self.assertEqual(segredo.sem_segredo(f"use {chave} ou {chave} hoje"), "use [segredo] ou [segredo] hoje")
        self.assertEqual(segredo.sem_segredo(f"{chave}\nfaz isso agora"), "[segredo]\nfaz isso agora")

    def test_json_continua_valido(self):
        dados = json.loads(segredo.sem_segredo(json.dumps({"password": SIMPLES, "nota": "gostei"})))
        self.assertEqual(dados, {"password": "[segredo]", "nota": "gostei"})

    def test_fala_normal_fica_igual(self):
        for texto in FALA_NORMAL:
            with self.subTest(texto=texto):
                self.assertEqual(segredo.sem_segredo(texto), texto)

    def test_limpar_de_novo_nao_muda(self):
        for texto, _ in (*COM_PREFIXO.values(), *NOMEADOS.values(), *EM_URL.values(), *SOLTOS.values()):
            limpo = segredo.sem_segredo(texto)
            self.assertEqual(segredo.sem_segredo(limpo), limpo)

    def test_texto_enorme_nao_trava(self):
        inicio = time.monotonic()
        for texto in ("a" * 100_000, "a1-" * 30_000, "ey" + "J" * 60_000, "senha " * 20_000, "://a:" * 20_000):
            segredo.sem_segredo(texto)
        self.assertLess(time.monotonic() - inicio, 5)
