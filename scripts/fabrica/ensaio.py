import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts.freios.instalar import RAIZ, Falha, rodar
from scripts.freios.skills import VALIDADOR

FALHARAM = re.compile(r"^\d+ verificação\(ões\) falharam: (.+)$", re.M)
PULADA = re.compile(r"^aviso: .*pulado", re.M)
PLANTADOS = {
    "ensaio_plantado.py": "import os\n\n# comentário\nprint('esquecido')\n",
    "ensaio_plantado.js": "const sobra = 1;\n",
}
TEM_DE_BARRAR = ("✗ comentarios", "✗ depuracao", "ensaio_plantado.py:1: ruff: ", "ensaio_plantado.js:1: eslint: ")


@dataclass
class Veredito:
    slug: str
    ligado: bool
    problema: str = ""
    reprovadas: str = ""

    def linha(self):
        if self.problema:
            return f"✗ {self.slug}: {self.problema}"
        if self.reprovadas:
            return f"- {self.slug} (ainda desligado): reprovaria em {self.reprovadas}"
        return f"✓ {self.slug}: passa como está e barra o erro plantado"


def preparar_fabrica(commit, destino, rodar_=rodar):
    destino.mkdir(parents=True)
    pacote = destino.with_suffix(".tar")
    levados = ("scripts/__init__.py", "scripts/freios", "scripts/fabrica", VALIDADOR)
    rodar_(["git", "archive", "-o", str(pacote), commit, *levados], cwd=RAIZ)
    rodar_(["tar", "-xf", str(pacote), "-C", str(destino)])
    rodar_(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--prefix", str(destino / "scripts/freios")])


def rodar_freios(fabrica, clone, slug):
    comando = [sys.executable, "-I", "-B", str(fabrica / "scripts/freios/freios.py"), "--tudo", "--sem-testes",
               "--raiz", str(clone), "--repo", slug, "--base", "origin/HEAD"]
    feito = subprocess.run(comando, cwd=clone, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return feito.returncode, feito.stdout + feito.stderr


def plantar(clone, rodar_=rodar):
    for nome, texto in PLANTADOS.items():
        (Path(clone) / nome).write_text(texto, encoding="utf-8")
    rodar_(["git", "add", "-f", "--", *PLANTADOS], cwd=clone)


def problema_do_estado(codigo, saida, ligado):
    falharam = FALHARAM.search(saida)
    if codigo != 0 and not falharam:
        return "os freios quebraram: " + (saida.strip().splitlines() or ["sem saída"])[-1]
    if PULADA.search(saida):
        return "uma ferramenta foi pulada"
    if codigo != 0 and ligado:
        return f"a main dele, que está boa, seria barrada em {falharam.group(1)}"
    return ""


def ensaiar_repo(fabrica, clone, slug, ligado):
    codigo, saida = rodar_freios(fabrica, clone, slug)
    problema = problema_do_estado(codigo, saida, ligado)
    if problema:
        return Veredito(slug, ligado, problema)
    falharam = FALHARAM.search(saida)
    plantar(clone)
    _, com_erro = rodar_freios(fabrica, clone, slug)
    passou = [marca for marca in TEM_DE_BARRAR if marca not in com_erro]
    if passou:
        return Veredito(slug, ligado, f"o erro plantado passou sem: {', '.join(passou)}")
    return Veredito(slug, ligado, reprovadas=falharam.group(1) if falharam else "")


def clonar(slug, destino, rodar_=rodar):
    rodar_(["gh", "repo", "clone", slug, str(destino), "--", "-q", "--depth", "1"])


def ensaiar(commit, repos, pasta, saida=sys.stdout):
    fabrica = Path(pasta) / "fabrica"
    preparar_fabrica(commit, fabrica)
    vereditos = []
    for numero, (slug, dados) in enumerate(repos.items()):
        clone = Path(pasta) / f"clone-{numero}"
        try:
            clonar(slug, clone)
            veredito = ensaiar_repo(fabrica, clone, slug, dados["ligado"])
        except Falha as erro:
            veredito = Veredito(slug, dados["ligado"], str(erro))
        saida.write(veredito.linha() + "\n")
        saida.flush()
        vereditos.append(veredito)
    return bool(vereditos) and not any(v.problema for v in vereditos)
