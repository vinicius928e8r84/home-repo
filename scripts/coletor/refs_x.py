import os
import re
from contextlib import suppress
from pathlib import Path

from scripts.coletor import guarda, vps_chrome
from scripts.coletor import refs_x_campos as campos

TETO = 20


def perfis(persona):
    lista = (persona / "posts/referencias-imagem/perfis-x.md").read_text(encoding="utf-8")
    return list(dict.fromkeys(re.findall(r"https://x\.com/(\w{1,15})\b", lista)))


def _fotografar(aba, link, arquivo):
    imagem = None
    with suppress(Exception):
        imagem = aba.locator(f'article[data-testid="tweet"]:has(a[href="{link}"])').first.screenshot(type="jpeg", quality=70, timeout=5000)
    if imagem is None:
        return None
    guarda.pasta_privada(arquivo.parent)
    with open(os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as saida:
        saida.write(imagem)
    return f"prints/{arquivo.name}"


def _proprios(vistos):
    return sum(campos.proprio(item) for item in vistos.values())


def colher(sessao, destino, vistos):
    pasta, perfil = destino

    def colhe(brutos):
        novos = 0
        for bruto in brutos:
            if _proprios(vistos) >= TETO:
                break
            item = campos.post(bruto, perfil, sessao.mundo.agora().isoformat())
            if not item or item["id"] in vistos:
                continue
            if pasta:
                arquivo = Path(pasta) / "prints" / f"{item['id'].split(':')[1]}.jpg"
                item["print"] = _fotografar(sessao.aba, bruto["link"], arquivo) if campos.com_midia(item) else None
            vistos[item["id"]] = item
            novos += 1
        return novos, _proprios(vistos) >= TETO

    return colhe


def abrir_perfil(sessao, perfil):
    estado = sessao.abrir(perfil)
    if not re.match(rf"https://x\.com/{perfil}(\?|$)", sessao.aba.url, re.IGNORECASE):
        raise vps_chrome.Parar("tela")
    return estado


def rolar_posts(sessao, destino):
    vistos = {}
    estado = sessao.rolar(colher(sessao, destino, vistos))
    if not vistos and not estado["vazio"]:
        raise vps_chrome.Parar("tela")
    return vistos


def ler_perfil(sessao, pasta, perfil):
    estado = abrir_perfil(sessao, perfil)
    ficha = {"seguidores": campos.numero(estado["seguidores"]), "lido_em": sessao.mundo.agora().isoformat()}
    if vps_chrome.INEXISTENTE.search(estado["vazio"]):
        return ficha | {"estado": "indisponível"}
    vistos = rolar_posts(sessao, (pasta, perfil))
    if estado["destaques"]:
        sessao.abrir(f"{perfil}/highlights")
        for chave, item in rolar_posts(sessao, (pasta, perfil)).items():
            vistos.setdefault(chave, item)["destaque"] = True
    posts = [{"destaque": False} | item for item in vistos.values()]
    guarda.acrescentar(pasta / "posts.jsonl", posts)
    return ficha | {"estado": "ok", "destaques": estado["destaques"], "posts": len(posts), "proprios": sum(map(campos.proprio, posts))}
