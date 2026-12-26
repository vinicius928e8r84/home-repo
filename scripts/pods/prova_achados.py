import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.dirname(AQUI)
DESFEITOS = (
    ("2: fecha mesmo sem salvar nem buscar", "entrega.py", "    if not (salvou and buscou):", "    if False:", "Despedida.test_02_com_o_ssh_caido_nao_fecha_nem_apaga_e_depois_entrega_tudo"),
    ("2: ignora que salvar falhou", "entrega.py", "    if not (salvou and buscou):", "    if not buscou:", "Despedida.test_02_salvou_mas_nao_buscou_tambem_nao_fecha"),
    ("3: a reserva caída não procura o agente", "trabalho.py", '            achou = adotar(tarefa, "a rodada', '            achou = False and adotar(tarefa, "a rodada', "EmDobro.test_03_queda_antes_de_anotar_adota_o_agente"),
    ("3: a abertura que falhou não procura o agente", "trabalho.py", "        if not adotar(proxima, ", "        if True or not adotar(proxima, ", "EmDobro.test_03_abertura_que_falhou_no_fim_adota_o_agente"),
    ("3: não olha a fila do crew", "trabalho.py", " if worker in na_fila else None", " if False else None", "EmDobro.test_03_agente_na_fila_do_crew_tambem_e_adotado"),
    ("3: na dúvida, solta a reserva", "trabalho.py", "            continue\n        if not achou", "            achou = False\n        if not achou", "EmDobro.test_03_sem_ler_a_fila_nao_abre_outro"),
    ("4: GitHub mudo recusa a tarefa", "trabalho.py", "return None if feito.returncode else bool(", "return True if feito.returncode else bool(", "Ligar.test_04_github_sem_resposta_deixa_a_tarefa_em_espera"),
    ("5: ssh mudo conta como coletado", "entrega.py", "    return lido.returncode in (0, SEM_RELATORIO)", "    return True", "Despedida.test_05_ssh_mudo_no_relatorio_nao_conta_como_coletado"),
    ("6: o livro de revisões sem trava", "../crew_uma_revisao.py", '    with crew.module("crew_fila").trancar(caminho_do_livro(), "revisao", "o livro de revisões está trancado"):', "    if True:", "Gravacoes.test_06_vps_e_pod_juntos_nao_perdem_registro_de_revisao"),
    ("da #534: o lançador ignora os que já estavam abertos", "fila_dos_pods.py", "    fila.recem_abertos = abertos_nesta_rodada\n", "", "Gravacoes.test_o_respiro_curto_vale_na_fila_de_verdade"),
    ("7: push que falhou conta como publicado", "entrega.py", "        certo = not motivo\n", "        certo = True\n", "Despedida.test_07_push_que_falhou_e_tentado_de_novo"),
    ("8: só vale a última pasta", "entrega.py", "exit $falhou", "exit 0", "Despedida.test_08_uma_pasta_quebrada_aparece_e_as_outras_sao_salvas"),
    ("9: ligar de novo esquece as tarefas", "pods.py", "estado.update(tarefas=sobras, ", "estado.update(tarefas=[], ", "Ligar.test_09_ligar_depois_de_apagar_mantem_o_que_nao_rodou"),
    ("10: vale relatório de antes", "trabalho.py", " and os.path.getmtime(arquivo) >= desde", "", "EmDobro.test_10_relatorio_de_antes_nao_da_a_tarefa_por_pronta"),
    ("11: máquina sem id não é completada", "escada.py", "    completar_as_sem_id()\n    vazias", "    vazias", "Ligar.test_11_runpod_muda_na_criacao_e_ligar_de_novo_continua"),
    ("12: a cota avisa uma vez só", "trabalho.py", '    if base.ler().get("cota_avisada") != aviso:', '    if aviso and base.ler().get("cota_avisada") != aviso:', "Ligar.test_12_a_cota_que_enche_de_novo_avisa_de_novo"),
    ("novo: avisa antes de apagar", "pods.py", "        apagou = apagar_tudo(", '        base.avisar("ocioso")\n        apagou = apagar_tudo(', "Ligar.test_ocioso_apaga_mesmo_que_o_aviso_nao_saia"),
    ("novo: aviso vencido derruba a rodada", "base.py", "    except (OSError, subprocess.SubprocessError) as e:", "    except ZeroDivisionError as e:", "Ligar.test_aviso_que_vence_o_prazo_nao_derruba_a_rodada"),
    ("teste que faltava: a rodada não solta as reservas", "pods.py", "    trabalho.soltar_as_reservas()\n", "", "EmDobro.test_a_rodada_solta_as_reservas"),
    ("teste que faltava: falha ao abrir não volta", "trabalho.py", '            devolver(proxima, "não abriu: "', '            str("não abriu: "', "EmDobro.test_falha_ao_abrir_sem_agente_volta_para_a_fila"),
    ("teste que faltava: vale evento antigo", "trabalho.py", " >= int(desde) - 1]", " >= 0]", "EmDobro.test_evento_antigo_nao_conta_como_falha_ao_abrir"),
    ("teste que faltava: estado.json não atômico", "base.py", 'open(caminho("estado.novo")', 'open(caminho("estado.json")', "Gravacoes.test_queda_no_meio_da_gravacao_nao_estraga_o_estado"),
    ("teste que faltava: a cópia do relógio sem base.py", "relogio.py", 'so_daqui = (', 'so_daqui = ("base.py", ', "Gravacoes.test_a_copia_do_relogio_roda_sozinha"),
)


def rodar(pasta, *testes):
    return subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", *testes], cwd=os.path.join(pasta, "scripts", "pods"), capture_output=True, text=True, check=False)


def copiar(pasta):
    shutil.copytree(SCRIPTS, os.path.join(pasta, "scripts"), ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
    for nome in os.listdir(os.path.dirname(SCRIPTS)):
        if nome.endswith(".json"):
            shutil.copy(os.path.join(os.path.dirname(SCRIPTS), nome), pasta)


def desfazer(pasta, desfeito):
    arquivo, certo, estragado, teste = desfeito
    caminho = os.path.join(pasta, "scripts", "pods", arquivo)
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()
    if texto.count(certo) != 1:
        return "o trecho mudou: atualize esta prova"
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto.replace(certo, estragado))
    feito = rodar(pasta, "test_achados." + teste)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)
    if "Ran 1 test" not in feito.stderr or "SyntaxError" in feito.stderr:
        return "o teste não rodou"
    return None if feito.returncode else "o teste passou sem o conserto"


def main():
    with tempfile.TemporaryDirectory() as pasta:
        copiar(pasta)
        com = rodar(pasta, "test_achados")
        sys.stdout.write("com os consertos: %s\n" % com.stderr.strip().splitlines()[-1])
        falhas = com.returncode
        for titulo, *desfeito in DESFEITOS:
            problema = desfazer(pasta, desfeito)
            falhas += bool(problema)
            sys.stdout.write("%s %s: %s\n" % ("ERRO" if problema else "ok  ", titulo, problema or "sem o conserto, o teste falha"))
    sys.exit(bool(falhas))


if __name__ == "__main__":
    main()
