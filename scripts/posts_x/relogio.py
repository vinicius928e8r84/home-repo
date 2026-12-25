import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts.posts_x import fila, item

UNIDADES = Path.home() / ".config/systemd/user"
RELOGIO, SERVICO, APP = "posts-x-publicar.timer", "posts-x-publicar.service", "meus-posts.service"
AJUSTE = "50-separa-as-redes.conf"
ACABADOS = ("publicado", "recusado")
ESPERA_S, PASSO_S = 46 * 60, 5
SEPARA = """
from scripts.posts_x import fila, redes
estado = {"posts": [{"id": "a", "estado": "aprovado", "quando": "2027-01-01T00:00:00+00:00", "rede": "tiktok"}]}
raise SystemExit(0 if fila.com(estado, "aprovado") == [] else 1)
"""


class NaoDeu(RuntimeError):
    pass


def rodar(comando, **opcoes):
    return subprocess.run(comando, capture_output=True, text=True, check=False, **opcoes)


class Troca:
    def __init__(self, codigo, com_app=False, pasta=fila.PASTA, unidades=UNIDADES):
        self.codigo, self.pasta, self.unidades = codigo and Path(codigo).resolve(), pasta, unidades
        self.servicos = [SERVICO, APP] if com_app else [SERVICO]
        self.rodar, self.dormir = rodar, time.sleep

    def systemctl(self, *partes, falha=True):
        feito = self.rodar(["systemctl", "--user", *partes])
        if falha and feito.returncode:
            raise NaoDeu(f"systemctl {' '.join(partes)}: {feito.stderr.strip()[:200]}")
        return feito.stdout.strip()

    def onde(self, servico):
        return self.systemctl("show", servico, "--property=WorkingDirectory", "--value")

    def python(self):
        partes = self.systemctl("cat", SERVICO).split("ExecStart=")
        return partes[-1].split()[0]

    def git(self, *partes):
        return self.rodar(["git", "-C", str(self.codigo), *partes])

    def problemas(self):
        if not self.codigo or not (self.codigo / "scripts/posts_x/redes.py").is_file():
            return ["a pasta não tem o código que separa as redes"]
        achados = []
        if self.git("status", "--porcelain").stdout.strip():
            achados.append("a pasta tem mudança sem commit")
        for servico in self.servicos:
            atual = self.rodar(["git", "-C", self.onde(servico), "rev-parse", "HEAD"]).stdout.strip()
            if not atual or self.git("merge-base", "--is-ancestor", atual, "HEAD").returncode:
                achados.append(f"o código novo não contém o que o {servico} roda hoje ({atual[:8]})")
        ligadas = [rede for rede in item.REDES if (self.pasta / f"LIGADO-{rede}").exists()]
        if ligadas:
            achados.append(f"desligue antes: {', '.join(ligadas)}")
        return achados + self.ensaio()

    def ensaio(self):
        with tempfile.TemporaryDirectory() as casa:
            copia = Path(casa) / "video-dados/persona/posts"
            copia.mkdir(parents=True)
            if (self.pasta / "fila.json").exists():
                (copia / "fila.json").write_bytes((self.pasta / "fila.json").read_bytes())
            opcoes = {"cwd": self.codigo, "env": {"HOME": casa, "PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"}}
            passos = {"não separa as redes": ["-c", SEPARA], "o comando de publicar quebra": ["-m", "scripts.posts_x", "publicar"]}
            feitos = {nome: self.rodar([self.python(), *resto], **opcoes) for nome, resto in passos.items()}
        return [f"{nome}: {feito.stderr.strip()[-200:]}" for nome, feito in feitos.items() if feito.returncode]

    def esperar_o_envio(self):
        for _ in range(ESPERA_S // PASSO_S):
            if self.systemctl("is-active", SERVICO, falha=False) not in ("active", "activating", "deactivating"):
                return
            self.dormir(PASSO_S)
        raise NaoDeu("um envio não terminou; nada foi trocado")

    def parar_o_relogio(self):
        ligado = self.systemctl("is-active", RELOGIO, falha=False) == "active"
        self.systemctl("stop", RELOGIO)
        return ligado

    def devolver_o_relogio(self, ligado):
        if ligado:
            self.systemctl("start", RELOGIO)

    def ajuste(self, servico):
        return self.unidades / f"{servico}.d" / AJUSTE

    def texto_do_ajuste(self, servico):
        antiga, comando = self.onde(servico), self.systemctl("cat", servico).split("ExecStart=")[-1].splitlines()[0]
        linhas = ["[Service]", f"WorkingDirectory={self.codigo}"]
        if antiga in comando:
            linhas += ["ExecStart=", f"ExecStart={comando.replace(antiga, str(self.codigo))}"]
        return "\n".join(linhas) + "\n"

    def _recarregar(self, servicos):
        self.systemctl("daemon-reload")
        if APP in servicos:
            self.systemctl("restart", APP)

    def trocar(self):
        achados = self.problemas()
        if achados:
            raise NaoDeu("; ".join(achados))
        ligado = self.parar_o_relogio()
        try:
            self.esperar_o_envio()
            for servico in self.servicos:
                self.ajuste(servico).parent.mkdir(exist_ok=True)
                self.ajuste(servico).write_text(self.texto_do_ajuste(servico), encoding="utf-8")
            self._recarregar(self.servicos)
            errados = [servico for servico in self.servicos if self.onde(servico) != str(self.codigo)]
            if errados:
                raise NaoDeu(f"não pegou em {', '.join(errados)}")
        except Exception:
            self.tirar_o_ajuste()
            raise
        finally:
            self.devolver_o_relogio(ligado)
        return f"trocado para {self.codigo}; para voltar: python -m scripts.posts_x.relogio voltar"

    def tirar_o_ajuste(self):
        postos = [servico for servico in (SERVICO, APP) if self.ajuste(servico).exists()]
        for servico in postos:
            self.ajuste(servico).unlink()
        self._recarregar(postos)
        return postos

    def de_outras_redes(self):
        return [p["id"] for p in fila.ler(self.pasta)["posts"] if fila.rede_de(p) != fila.DO_X and p["estado"] not in ACABADOS]

    def voltar(self):
        ligado = self.parar_o_relogio()
        try:
            self.esperar_o_envio()
            presos = self.de_outras_redes()
            if presos:
                (self.pasta / "PARAR").touch()
            self.tirar_o_ajuste()
        finally:
            self.devolver_o_relogio(ligado)
        aviso = f"; há {len(presos)} item de outra rede na fila, então PAREI TUDO, o X também (PARAR)" if presos else ""
        return f"voltou para {self.onde(SERVICO)}{aviso}"


def main():
    argumentos = argparse.ArgumentParser(prog="python -m scripts.posts_x.relogio")
    argumentos.add_argument("acao", choices=("conferir", "trocar", "voltar"))
    argumentos.add_argument("--codigo", help="pasta com o código novo, parada num commit")
    argumentos.add_argument("--com-app", action="store_true", help=f"leva também o {APP}")
    opcoes = argumentos.parse_args()
    troca = Troca(opcoes.codigo, opcoes.com_app)
    if opcoes.acao == "conferir":
        achados = troca.problemas()
        print(json.dumps({"pronto": not achados, "problemas": achados, "hoje": {s: troca.onde(s) for s in troca.servicos}}, ensure_ascii=False, indent=1))
        return int(bool(achados))
    try:
        print(getattr(troca, opcoes.acao)())
    except NaoDeu as erro:
        print(f"NÃO TROQUEI: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
