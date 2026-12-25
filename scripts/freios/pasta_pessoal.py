from scripts.freios.contexto import Achado

ID = "pasta_pessoal"
TITULO = "Nenhum arquivo pessoal do dono entra no Git"
CONSERTO = (
    "Tire o arquivo do commit (git rm --cached <arquivo>). O que é pessoal fica fora do Git, na pasta que "
    "scripts/pessoal.py resolve. Este freio não tem exceção, e git add -f não passa por ele."
)
PASTAS = ("pessoal", "conteudo", "wiki/me", "docs/video/candidatas", "docs/video/provas")


def proibido(caminho):
    baixo = caminho.lower()
    return any(baixo == pasta or baixo.startswith(pasta + "/") for pasta in PASTAS)


def verificar(ctx):
    return [Achado(ID, e.caminho, "arquivo da pasta pessoal") for e in ctx.universo if proibido(e.caminho)]
