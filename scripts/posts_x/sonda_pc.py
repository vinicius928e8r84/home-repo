import base64
import subprocess

HOST = "windows-pc"
JANELAS = """Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$a=[System.Windows.Automation.AutomationElement]
$n=@($a::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object { $_.Current.Name -match '( / X|^X) - Opera$' }).Count
$n | Out-File -Encoding ascii (Join-Path $env:USERPROFILE Downloads\\robo\\sonda.txt)"""
PEDIDO = """$ProgressPreference='SilentlyContinue'
if(Get-Process LogonUI -ErrorAction SilentlyContinue){ 'bloqueado'; exit }
$s="$env:USERPROFILE\\Downloads\\robo\\sonda.txt"
Remove-Item $s -ErrorAction SilentlyContinue
$eu=New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive
Register-ScheduledTask -TaskName robo-sonda -Action (New-ScheduledTaskAction -Execute conhost.exe -Argument "--headless powershell -NoProfile -STA -EncodedCommand {codigo}") -Principal $eu -Force | Out-Null
Start-ScheduledTask -TaskName robo-sonda
foreach($i in 1..40){{ if(Test-Path $s){{break}}; Start-Sleep -Milliseconds 500 }}
Start-Sleep -Milliseconds 300
Unregister-ScheduledTask -TaskName robo-sonda -Confirm:$false
if(Test-Path $s){{ 'janelas=' + (Get-Content $s); Remove-Item $s }}"""


def _codificado(script):
    return base64.b64encode(script.encode("utf-16-le")).decode()


def pedido():
    cabeca, resto = PEDIDO.split("$s=", 1)
    return cabeca + ("$s=" + resto).format(codigo=_codificado(JANELAS))


def entender(saida):
    linhas = [n.strip() for n in saida.splitlines()]
    if "bloqueado" in linhas:
        return "o seu PC está bloqueado"
    if "janelas=1" in linhas:
        return ""
    if "janelas=0" in linhas:
        return "não achei a janela do X no Opera do seu PC (fechada ou em outra aba)"
    if any(n.startswith("janelas=") for n in linhas):
        return "há mais de uma janela do X aberta no Opera do seu PC"
    return "não consegui ver as janelas do seu PC"


def motivo():
    comando = ["ssh", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", HOST, f"powershell -NoProfile -EncodedCommand {_codificado(pedido())}"]
    try:
        feito = subprocess.run(comando, capture_output=True, timeout=45, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "o seu PC não responde (desligado, dormindo ou sem rede)"
    if feito.returncode == 255:
        return "o seu PC não responde (desligado, dormindo ou sem rede)"
    return entender(feito.stdout.decode("utf-8", "replace"))
