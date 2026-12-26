import argparse
import hashlib
import json
import re
import sys
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import guarda, refs_x, robo_x, robo_x_assuntos, vps_chrome
from scripts.coletor import refs_x_campos as campos

AVISO_DE_POST = re.compile(r"New post notifications? for|Novas? notifica\S+ de posts?", re.IGNORECASE)
ENTRE_SECOES = 60
TETO_DOS_MEUS = 20
REABRIR_O_AVISO = timedelta(hours=3)
ABA_DOS_SALVOS = re.compile(r"bookmarks|itens salvos|salvos|marcadores", re.IGNORECASE)
ENDERECO_DA_PARTE = {"marcados": "notifications", "bookmarks": "i/bookmarks"}


def _conhecidos(persona, secao):
    registros = guarda.ler(persona / "bruto/x-robo.jsonl")
    return {r["id"].rsplit(":", 1)[1] for r in registros if r.get("secao") == secao}


def _guardar_secao(sessao, secao):
    achados, teto = {}, robo_x.TETOS[secao]
    conhecidos, encontrados = _conhecidos(sessao.persona, secao), []

    def colhe(brutos):
        novos = 0
        for bruto in brutos:
            item = campos.post(bruto, "", sessao.mundo.agora().isoformat())
            if not item or bruto["anuncio"] or item["id"] in achados:
                continue
            if secao != "seguindo" and item["id"].split(":")[1] in conhecidos:
                encontrados.append(item["id"])
                return novos, True
            if len(achados) >= teto:
                break
            achados[item["id"]] = item
            novos += 1
        return novos, len(achados) >= teto

    estado = sessao.rolar(colhe)
    registros = []
    for item in achados.values():
        if item["autor"].lower() == robo_x.DELE and secao != "bookmarks":
            continue
        numero = item["id"].split(":")[1]
        campos_da_secao = {"id": f"x-robo:{secao}:{numero}", "fonte": "x-robo", "secao": secao, "visto_em": item.pop("lido_em")}
        item.pop("perfil"), item.pop("repost")
        registros.append(item | campos_da_secao | {"texto": item["texto"][:2000]})
    guarda.acrescentar(sessao.persona / "bruto/x-robo.jsonl", registros)
    return len(registros), bool(achados or encontrados or estado["vazio"])


def _aviso_ja_lido(sessao, marca):
    lido = _ler_json(sessao.persona / "robo-coleta/sininho.json")
    if lido.get("marca") != marca:
        return False
    return sessao.mundo.agora() - guarda.momento(lido["aberto_em"]) < REABRIR_O_AVISO


def ler_marcados(sessao):
    sessao.abrir("notifications")
    avisos = sessao.aba.locator('article[data-testid="notification"]')
    aviso = avisos.filter(has_text=AVISO_DE_POST)
    if not aviso.count():
        if not avisos.count():
            raise vps_chrome.Parar("tela")
        return {"posts": 0, "nota": "sem aviso de post novo na página de notificações"}
    marca = hashlib.sha256(aviso.first.inner_text().encode()).hexdigest()
    if _aviso_ja_lido(sessao, marca):
        return {"posts": 0, "nota": "sem novidade"}
    aviso.first.get_by_text(AVISO_DE_POST).first.click(timeout=10_000)
    sessao.esperar_tela()
    quantos, visto = _guardar_secao(sessao, "marcados")
    if not visto:
        raise vps_chrome.Parar("tela")
    _trocar_json(sessao.persona / "robo-coleta/sininho.json", {"marca": marca, "aberto_em": sessao.mundo.agora().isoformat()})
    return {"posts": quantos}


def ler_bookmarks(sessao):
    estado = sessao.abrir("i/bookmarks")
    if "/i/history" in sessao.aba.url and not ABA_DOS_SALVOS.search(estado.get("aba", "")):
        raise vps_chrome.Parar("tela")
    quantos, visto = _guardar_secao(sessao, "bookmarks")
    if not visto:
        raise vps_chrome.Parar("tela")
    return {"posts": quantos}


def _clicar(sessao, papel, nome):
    alvo = sessao.aba.get_by_role(papel, name=re.compile(nome))
    if not alvo.count():
        return False
    alvo.first.click(timeout=10_000)
    sessao.mundo.dormir(vps_chrome.ENTRE_ROLAGENS)
    sessao.conferir()
    return True


def ler_seguindo(sessao):
    sessao.abrir("home")
    aba_seguindo = ("tab", r"^(Following|Seguindo)$")
    if not _clicar(sessao, *aba_seguindo):
        raise vps_chrome.Parar("tela")
    _clicar(sessao, *aba_seguindo)
    recente = _clicar(sessao, "menuitem", r"^(Recent|Recentes)$")
    quantos, visto = _guardar_secao(sessao, "seguindo")
    if not visto:
        raise vps_chrome.Parar("tela")
    return {"posts": quantos, "ordem": "recente" if recente else "como estava"}


def ler_meus(sessao):
    estado = refs_x.abrir_perfil(sessao, robo_x.DELE)
    vistos = refs_x.rolar_posts(sessao, (None, robo_x.DELE))
    lido_em = sessao.mundo.agora().isoformat()
    meus = [item for item in vistos.values() if not item["repost"]][: TETO_DOS_MEUS * 2]
    seguidores = campos.numero(estado["seguidores"])
    registros = [item | {"id": f"{item['id']}:{lido_em[:13]}", "fonte": "x-meu", "seguidores": seguidores} for item in meus]
    guarda.acrescentar(sessao.persona / "robo-coleta/meus-posts.jsonl", registros)
    return {"posts": len(registros), "seguidores": seguidores}


SECOES = {"marcados": ler_marcados, "bookmarks": ler_bookmarks, "seguindo": ler_seguindo, "meus": ler_meus}


def _passos(persona):
    fichas = _ler_json(persona / "referencias-x/perfis.json")
    perfis = [p for p in refs_x.perfis(persona) if p not in fichas]
    return [*SECOES, *(f"perfil:{p}" for p in perfis)]


def _ler_json(caminho):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _trocar_json(caminho, dados):
    guarda.trocar(caminho, json.dumps(dados, ensure_ascii=False, indent=1))


def ler_passo(passo, persona, mundo, espera=vps_chrome.ESPERA_DA_VEZ):
    with vps_chrome.vez(persona, mundo, ENDERECO_DA_PARTE.get(passo, ""), espera) as sessao:
        if not passo.startswith("perfil:"):
            return SECOES[passo](sessao)
        perfil = passo.partition(":")[2]
        pasta = guarda.pasta_privada(persona / "referencias-x")
        ficha = refs_x.ler_perfil(sessao, pasta, perfil)
    _trocar_json(pasta / "perfis.json", _ler_json(pasta / "perfis.json") | {perfil: ficha})
    return ficha


def _resumo(feitas):
    perfis = [ficha for passo, ficha in feitas.items() if passo.startswith("perfil:")]
    secoes = ", ".join(f"{passo} {feitas[passo]['posts']}" for passo in SECOES if passo in feitas)
    return f"{secoes}; perfis {len(perfis)} ({sum(f.get('posts', 0) for f in perfis)} posts)"


def _visitar(persona, mundo, dia):
    pasta = persona / "robo-coleta"
    estado = _ler_json(pasta / "leitura-vps.json")
    if estado.get("dia") != dia:
        if any(v["dia"] == dia for v in robo_x.visitas(pasta)):
            return "já houve visita hoje", {}
        estado = {"dia": dia, "feitas": {}, "fim": False}
        _trocar_json(pasta / "leitura-vps.json", estado)
    if estado["fim"]:
        return "já houve visita hoje", {}
    robo_x._anotar(pasta, {"dia": dia, "resultado": "começou na VPS"})
    for passo in _passos(persona):
        if passo in estado["feitas"]:
            continue
        estado["feitas"][passo] = ler_passo(passo, persona, mundo)
        _trocar_json(pasta / "leitura-vps.json", estado)
        mundo.dormir(ENTRE_SECOES)
    _trocar_json(pasta / "leitura-vps.json", estado | {"fim": True})
    robo_x._anotar(pasta, {"dia": dia, "resultado": "ok", "motivo": "VPS"})
    return "ok", estado["feitas"]


def _fechar_visita(persona, mundo, feitas):
    try:
        ganchos = robo_x_assuntos.montar(persona, mundo.agora())
    except Exception as erro:  # noqa: BLE001
        ganchos = f"falharam ({type(erro).__name__})"
    mundo.avisar(f"coletor-audio: leitura do X pela VPS terminou: {_resumo(feitas)}; ganchos {ganchos}.")


def parar(persona, mundo, dia, erro):
    codigo = str(erro) if isinstance(erro, vps_chrome.Parar) else "erro"
    motivo = vps_chrome.PAREI[codigo]
    if codigo == "erro":
        motivo += f" ({type(erro).__name__})"
    guarda.trocar(persona / "robo-coleta/PARADO", f"{dia}: {motivo}\n")
    mundo.avisar(f"coletor-audio: a leitura do X pela VPS parou e não tenta de novo: {motivo}.")


def dia_dele(persona, agora):
    fuso = ZoneInfo((persona / "fuso.txt").read_text(encoding="utf-8").strip())
    return agora.astimezone(fuso)


def ler(persona, mundo):
    pasta = guarda.pasta_privada(persona / "robo-coleta")
    if (pasta / "PARADO").exists():
        return "parado até alguém olhar"
    dia = dia_dele(persona, mundo.agora()).date().isoformat()
    try:
        with guarda.tranca(pasta):
            resultado, feitas = _visitar(persona, mundo, dia)
    except vps_chrome.Adiar as motivo:
        mundo.avisar(f"coletor-audio: a leitura do X pela VPS não terminou e pode ser retomada: {motivo}.")
        return "adiado"
    except Exception as erro:  # noqa: BLE001
        parar(persona, mundo, dia, erro)
        return "parou"
    if resultado == "ok":
        _fechar_visita(persona, mundo, feitas)
    return resultado


def main(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.leitor_vps")
    analisador.add_argument("acao", choices=("ler", "liberar"))
    analisador.add_argument("--pasta", type=Path, default=robo_x.PERSONA)
    opcoes = analisador.parse_args(lista)
    if opcoes.acao == "liberar":
        (opcoes.pasta / "robo-coleta/PARADO").unlink(missing_ok=True)
        return 0
    resultado = ler(opcoes.pasta, vps_chrome.Mundo())
    print(resultado)
    return int(resultado == "parou")


if __name__ == "__main__":
    sys.exit(main())
