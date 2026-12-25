import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import jornada
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

VOTAR = ("scripts/video/dados_de_teste/votar/unico.html", "scripts/video/dados_de_teste/votar/quadro.html", "scripts/video/dados_de_teste/votar/audio.html")


def video_com_som(destino, segundos=8, tom=440):
    entrada = ["-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={segundos}", "-f", "lavfi", "-i", f"sine=frequency={tom}:duration={segundos}"]
    codec = ["-c:v", "libvpx", "-b:v", "300k", "-c:a", "libopus", "-shortest", str(destino)]
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *entrada, *codec], check=False).returncode == 0


def sessao_do_lavish(saida):
    achou = re.search(r"/session/([0-9a-f]+)", saida)
    return achou.group(1) if achou else None


def tem_o_seletor(quadro, seletor):
    try:
        return quadro.locator(seletor).count() > 0
    except PlaywrightError:
        return False


def quadro_com(pagina, seletor):
    for _ in range(80):
        for quadro in pagina.frames:
            if tem_o_seletor(quadro, seletor):
                return quadro
        time.sleep(0.5)
    raise AssertionError(f"{seletor} não apareceu em nenhum quadro da sessão do Lavish")


def estado_do_lavish(corrida):
    arquivo = Path(corrida["raiz"]) / "lavish-estado" / "state.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.is_file() else {}


def pedidos_enviados(corrida, etiqueta):
    achados = []
    for sessao in estado_do_lavish(corrida).get("sessions", {}).values():
        achados += [(sessao.get("file"), p) for p in sessao.get("prompts", []) if p.get("tag") == etiqueta]
    return achados


def preparar_videos(j, trabalho):
    novo, antes = trabalho / "parte-1-v2.webm", trabalho / "parte-1-v1.webm"
    j.exigir(video_com_som(novo, tom=440) and video_com_som(antes, tom=880), "ffmpeg gerou as duas versões de 8 s com imagem e som")
    (trabalho / "ouvido.json").write_text(json.dumps([{"w": "hello", "s": 0.5, "e": 1.0}, {"w": "world", "s": 1.2, "e": 1.8}]), encoding="utf-8")
    for nome, corte in (("parte-1-v1", "00:10.00 – 00:18.00"), ("parte-1-v2", "00:12.00 – 00:20.00")):
        (trabalho / f"{nome}-lista-de-cortes.md").write_text(f"| 1 | 1 | `/o/a.mp4` | {corte} | 00:00.00 | mapa | 100% | `.` | oi |\n", encoding="utf-8")
    (trabalho / "feedback-dono-parte-1-v1-2012.md").write_text("1. 0:04.00 (frame 120) · FIX · nota velha que ainda vale\n2. 0:00.50 (frame 15) · FIX · nota velha de trecho cortado\n", encoding="utf-8")
    conferido = trabalho / "trabalho" / "parte-1-v2"
    conferido.mkdir(parents=True, exist_ok=True)
    (conferido / "conferir.json").write_text(json.dumps({"video": str(novo), "itens": []}), encoding="utf-8")
    (trabalho / "ia.json").write_text(json.dumps([{"t": "00:06.0", "o_que": "o revisor viu isto", "conserto": "troque", "gravidade": "alta", "tipo": "audio"}]), encoding="utf-8")
    return novo, antes


def decidir_levadas(j, pagina, quadro):
    quadro.click(".nota.herdada")
    j.exigir(quadro.locator("#comparar").is_visible() and "0:04.00" in quadro.inner_text("#cmp-old-nome") and "0:02.00" in quadro.inner_text("#cmp-new-nome"), "a nota velha caiu na mesma fala (4,00 s → 2,00 s) e mostra o velho e o novo lado a lado", quadro.inner_text("#cmp-new-nome"))
    j.foto(pagina, "comparar-velho-e-novo")
    quadro.click("#cmp-errado")
    quadro.click(".nota.ia .ia-confirmar")
    j.exigir("Could not place (1)" in quadro.inner_text("#sem-lugar"), "a nota de um trecho cortado vai para a lista a parte", quadro.inner_text("#sem-lugar"))
    tela_cheia_e_velocidade(j, pagina, quadro)


def tela_cheia_e_velocidade(j, pagina, quadro):
    quadro.click("#velocidade")
    quadro.click("[data-velocidade='1.5']")
    tempo = quadro.evaluate("R.player.agora()")
    with pagina.expect_popup() as aberta:
        quadro.click("#tela-cheia")
    janela = aberta.value
    janela.wait_for_function("window.R && document.querySelector('.app.grande') && document.getElementById('video-new').readyState >= 2")
    j.exigir(abs(janela.evaluate("R.player.agora()") - tempo) < 0.1 and janela.inner_text("#velocidade") == "1.5x", "o botão Full screen abre o vídeo grande no mesmo tempo e velocidade", tempo)
    janela.keyboard.press("ArrowRight")
    janela.wait_for_function("document.fullscreenElement !== null")
    j.foto(janela, "tela-cheia")
    with janela.expect_event("close"):
        janela.keyboard.press("f")
    quadro.locator("#fora").wait_for(state="hidden")
    j.exigir(abs(quadro.evaluate("R.player.agora()") - tempo - 1) < 0.1, "F sai da tela cheia e o Lavish volta no tempo em que a janela estava", tempo)


def tocar_e_medir(j, pagina, quadro):
    quadro.locator("body").click(position={"x": 5, "y": 5})
    quadro.locator("body").press("Space")
    pagina.wait_for_timeout(1800)
    medida = quadro.evaluate("(() => { const v = document.getElementById('video-new'); return {paused: v.paused, t: v.currentTime, muted: v.muted, volume: v.volume, audio: v.webkitAudioDecodedByteCount, video: v.webkitVideoDecodedByteCount}; })()")
    j.efeito("reproducao", medida)
    j.exigir(not medida["paused"] and medida["t"] > 0.5, "Space toca o vídeo e o tempo anda", medida)
    j.exigir(not medida["muted"] and medida["volume"] > 0 and medida["audio"] > 0, "o áudio foi decodificado de verdade e não está mudo", medida)
    quadro.locator("body").press("Space")
    j.exigir(quadro.evaluate("document.getElementById('video-new').paused"), "Space de novo pausa")


def escrever_nota(j, pagina, quadro, texto):
    quadro.locator("body").press("n")
    quadro.type("#editor-texto", texto)
    caixa = quadro.locator("#camada").bounding_box()
    pagina.mouse.move(caixa["x"] + caixa["width"] * 0.25, caixa["y"] + caixa["height"] * 0.25)
    pagina.mouse.down()
    pagina.mouse.move(caixa["x"] + caixa["width"] * 0.5, caixa["y"] + caixa["height"] * 0.4)
    pagina.mouse.move(caixa["x"] + caixa["width"] * 0.75, caixa["y"] + caixa["height"] * 0.5)
    pagina.mouse.up()
    j.foto(pagina, "nota-aberta-com-caixa")
    j.exigir("1 note not sent" == quadro.inner_text("#nao-enviadas"), "o selo diz 1 note not sent antes do envio", quadro.inner_text("#nao-enviadas"))
    quadro.press("#editor-texto", "Enter")


def revisar(j, corrida):
    trabalho = jornada.pasta_limpa(corrida, "revisar")
    shutil.rmtree(Path(corrida["raiz"]) / "video-dados" / "retro-respostas", ignore_errors=True)
    (Path(corrida["raiz"]) / "video-dados" / "retro-respostas").mkdir(parents=True)
    novo, antes = preparar_videos(j, trabalho)
    env = jornada.ambiente_da_corrida(corrida)
    j.comando("entregar-antes-da-pagina", [jornada.PYTHON, "-m", "scripts.video", "entregar", str(novo)], cwd=trabalho, env=env, esperado=(1, 2))
    aberto = j.comando("revisar", [jornada.PYTHON, "-m", "scripts.video", "revisar", str(novo), "--antes", str(antes), "--notas", str(trabalho / "feedback-dono-parte-1-v1-2012.md"), "--ia", str(trabalho / "ia.json"), "--palavras", str(trabalho / "ouvido.json")], cwd=trabalho, env=env, timeout=180)
    sessao = sessao_do_lavish(aberto.stdout)
    j.exigir(sessao, "o revisar abriu uma sessão no Lavish próprio", aberto.stdout[-300:])
    url = f"http://127.0.0.1:{corrida['portas']['lavish']}/session/{sessao}"
    j.efeito("url", url)
    with sync_playwright() as p:
        navegador = jornada.navegador(p)
        pagina = navegador.new_context(viewport={"width": 1500, "height": 950}).new_page()
        pagina.set_default_timeout(10000)
        pagina.goto(url)
        quadro = quadro_com(pagina, "#enviar")
        quadro.wait_for_function("window.R && R.notas && document.getElementById('video-new').readyState >= 2 && document.getElementById('video-old').readyState >= 2", timeout=30000)
        j.foto(pagina, "pagina-aberta")
        tocar_e_medir(j, pagina, quadro)
        j.foto(pagina, "depois-de-tocar")
        antes_da_troca = quadro.evaluate("document.body.className + '|' + (document.getElementById('video-old').offsetParent !== null)")
        quadro.locator("body").press("o")
        pagina.wait_for_timeout(300)
        depois = quadro.evaluate("document.body.className + '|' + (document.getElementById('video-old').offsetParent !== null)")
        j.exigir(antes_da_troca != depois, "O troca para a versão anterior", (antes_da_troca, depois))
        quadro.locator("body").press("o")
        escrever_nota(j, pagina, quadro, "nota da prova verify-video: a cena engasga aqui")
        quadro.click("#enviar")
        pagina.wait_for_timeout(2500)
        j.foto(pagina, "depois-do-envio")
        j.exigir(not quadro.locator("#nao-enviadas").is_visible(), "o selo some depois do Send notes")
        decidir_levadas(j, pagina, quadro)
        quadro.click("#enviar")
        pagina.wait_for_timeout(2500)
        navegador.close()
    enviados = pedidos_enviados(corrida, "video-review")
    j.efeito("pedidos_no_state_json", [{"arquivo": a, "inicio": p.get("prompt", "")[:300]} for a, p in enviados])
    texto = enviados[-1][1].get("prompt", "") if enviados else ""
    j.exigir(enviados and "nota da prova verify-video" in texto and "parte-1-v2.webm" in texto, "o state.json do Lavish guarda a nota enviada com o nome do vídeo", texto[:200])
    j.exigir("carried from v1 (was 0:04.00 there), kept as still wrong" in texto and "IA note, confirmed by the owner" in texto and "nota velha de trecho cortado" not in texto, "o pedido leva a nota velha marcada ainda errada e a da IA confirmada, e não a que não coube", texto[-900:])
    guardado = j.comando("revisar-guardar", [jornada.PYTHON, "-m", "scripts.video", "revisar", str(novo), "--guardar"], cwd=trabalho, env=env)
    arquivos = sorted((Path(corrida["raiz"]) / "video-dados" / "retro-respostas").glob("feedback-dono-parte-1-v2-*.md"))
    j.exigir(arquivos and "nota da prova verify-video" in arquivos[-1].read_text(encoding="utf-8"), "o --guardar gravou o feedback-dono na pasta de dados da corrida", guardado.stdout[-200:])
    if arquivos:
        shutil.copy(arquivos[-1], j.pasta / "feedback-guardado.md")
    j.comando("entregar-depois-da-pagina", [jornada.PYTHON, "-m", "scripts.video", "entregar", str(novo)], cwd=trabalho, env=env, esperado=0)


def votar_na_pagina(j, pagina, nome):
    itens = json.loads(pagina.locator("[data-voto-itens]").first.get_attribute("data-voto-itens"))
    votados = []
    for _ in range(len(itens) + 2):
        opcoes = pagina.locator("[data-voto-opcao]:visible:enabled")
        if not opcoes.count():
            break
        votados.append(opcoes.first.get_attribute("data-voto-opcao"))
        opcoes.first.click()
        for atributo in ("data-voto-avancar", "data-voto-concluir"):
            botao = pagina.locator(f"[{atributo}]:visible:enabled")
            if botao.count():
                botao.first.click()
        pagina.wait_for_timeout(150)
    j.exigir(len(votados) == len(itens), f"{nome}: o contrato tem {len(itens)} itens e a página ofereceu {len(votados)} cartões para votar", votados)
    resumo = pagina.locator("[data-voto-resumo]:visible").first
    texto = resumo.input_value() if resumo.evaluate("e => 'value' in e") else resumo.inner_text()
    linhas = texto.splitlines()
    faltam = [item for k, item in enumerate(itens) if not any(item in linha and k < len(votados) and votados[k] in linha for linha in linhas)]
    j.exigir(not faltam, f"{nome}: o resumo traz cada item com o voto dado a ele", {"sem_linha_com_o_voto": faltam, "resumo": texto[:200]})
    return texto


def voto(j, corrida):
    codigo = Path(corrida["codigo"])
    env = jornada.ambiente_da_corrida(corrida)
    paginas = [str(codigo / p) for p in VOTAR]
    j.comando("votar-as-tres-formas", [jornada.PYTHON, "-m", "scripts.video.votar", *paginas], env=env, esperado=0)
    quebrada = jornada.pasta_limpa(corrida, "voto") / "quebrada.html"
    quebrada.write_text("<style>[data-voto-resumo], #fim, #final {display:none !important}</style>" + (codigo / VOTAR[1]).read_text(encoding="utf-8"), encoding="utf-8")
    j.comando("votar-pagina-que-esconde-o-resumo", [jornada.PYTHON, "-m", "scripts.video.votar", str(quebrada)], env=env, esperado=1)
    with sync_playwright() as p:
        navegador = jornada.navegador(p)
        for caminho in paginas[1:]:
            nome = Path(caminho).stem
            pagina = navegador.new_context(viewport={"width": 1200, "height": 900}).new_page()
            pagina.set_default_timeout(8000)
            pagina.goto(Path(caminho).as_uri())
            j.foto(pagina, f"{nome}-aberta")
            votar_na_pagina(j, pagina, nome)
            j.foto(pagina, f"{nome}-resumo")
        navegador.close()
    aberto = j.comando("lavish-abre-pagina-de-voto", ["npx", "-y", "lavish-axi", paginas[1]], env=env, timeout=120)
    sessao = sessao_do_lavish(aberto.stdout)
    j.exigir(sessao, "o Lavish próprio abriu a página de voto", aberto.stdout[-200:])
    if sessao:
        with sync_playwright() as p:
            navegador = jornada.navegador(p)
            pagina = navegador.new_context(viewport={"width": 1300, "height": 900}).new_page()
            pagina.set_default_timeout(10000)
            pagina.goto(f"http://127.0.0.1:{corrida['portas']['lavish']}/session/{sessao}")
            quadro = quadro_com(pagina, "[data-voto-itens]")
            votar_na_pagina(j, quadro, "quadro-no-lavish")
            j.foto(pagina, "quadro-no-lavish")
            navegador.close()
