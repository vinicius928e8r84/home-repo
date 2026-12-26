$ProgressPreference='SilentlyContinue'
$saida="$env:USERPROFILE\Downloads\robo\coleta-saida.txt"
$log=New-Object System.Collections.ArrayList
function diz($t){ [void]$log.Add($t) }
function fim { @($log)+'fim' | Out-File -Encoding utf8 $saida; exit }
function para($codigo){ diz "PAREI: $codigo"; fim }
function espera($codigo){ diz "ESPERA: $codigo"; fim }
trap { diz 'PAREI: erro'; fim }
if(-not ('System.Windows.Automation.AutomationElement' -as [type])){ Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes }
if(-not ('E' -as [type])){ Add-Type 'using System;using System.Runtime.InteropServices;public class E{[StructLayout(LayoutKind.Sequential)]public struct L{public uint c,t;}[DllImport("user32.dll")]static extern bool GetLastInputInfo(ref L l);public static uint Ultimo(){L l=new L();l.c=8;GetLastInputInfo(ref l);return l.t;}public static uint Parado(){return (uint)Environment.TickCount-Ultimo();}[DllImport("user32.dll")]public static extern bool IsIconic(IntPtr h);[DllImport("user32.dll")]public static extern bool ShowWindow(IntPtr h,int c);}' }
if([E]::Parado() -lt 600000){ espera 'uso' }
if(Get-ScheduledTask -TaskName 'robo-pc' -ErrorAction SilentlyContinue){ espera 'post' }
$t0=[E]::Ultimo()
function dele_voltou(){ if([E]::Ultimo() -ne $script:t0){ espera 'voltou' } }

$UIA=[System.Windows.Automation.AutomationElement]; $ESC=[System.Windows.Automation.TreeScope]; $TUDO=[System.Windows.Automation.Condition]::TrueCondition
$IP=[System.Windows.Automation.InvokePattern]::Pattern
$SP=[System.Windows.Automation.SelectionItemPattern]::Pattern
$ROLAR=[System.Windows.Automation.ScrollItemPattern]::Pattern
$ENDERECO_DE_POST='^https://x\.com/\w{1,15}/status/\d+$'
$ALERTA='captcha|arkose|verification challenge|authenticate your account|verify your identity|are you (a )?human|rate limit|limite de taxa|temporarily limited|atividade incomum|unusual activity|account (has been )?(locked|suspended)|conta (foi )?(bloqueada|suspensa)|something went wrong|algo deu errado'
$LOGIN='^(Log in|Sign in|Sign up|Entrar|Inscrever-se|Create account|Criar conta)$'
$VAZIO='Save posts for later|Salve posts para depois|Nothing to see here|Nada para ver'
$PODE=@(
  @('Hyperlink','^(Bookmarks|Itens salvos|Salvos)$'),
  @('Hyperlink','^(Home|P.gina Inicial)( \(.*)?$'),
  @('Hyperlink','^(Notifications|Notifica..es)( \(.*)?$'),
  @('TabItem','^(Following|Seguindo)$'),
  @('MenuItem','^(Recent|Recentes)$'),
  @('Hyperlink|Group|ListItem','^(New post notifications for|Novas notifica..es de posts? de)\b')
)

function tipo($x){ $x.Current.ControlType.ProgrammaticName -replace 'ControlType\.','' }
function valor($x){ $o=$null; if($x.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$o)){ $o.Current.Value } else { '' } }
function chave($x){ $x.GetRuntimeId() -join '.' }
function janela(){
  if($falso){ return @($UIA::RootElement.FindAll($ESC::Children,$TUDO) | Where-Object { $_.Current.Name -match '^X falso' }) | Select-Object -First 1 }
  foreach($j in $UIA::RootElement.FindAll($ESC::Children,$TUDO)){
    if($j.Current.Name -notmatch '( / X|^X).*Opera'){ continue }
    if(@($j.FindAll($ESC::Descendants,$TUDO) | ForEach-Object { $_.Current.Name }) -match '^(Privado|Private)$'){ return $j }
  }
}
function documento(){ $w.FindAll($ESC::Descendants,(New-Object System.Windows.Automation.PropertyCondition($UIA::ControlTypeProperty,[System.Windows.Automation.ControlType]::Document))) | Where-Object { -not $_.Current.IsOffscreen } | Select-Object -First 1 }
function els(){ $d=documento; if($d){ @($d.FindAll($ESC::Descendants,$TUDO)) } }
function artigos($todos){ @($todos | Where-Object { $_.Current.LocalizedControlType -match '^(article|artigo)$' }) }
function conferir($todos){
  $dentro=@{}
  foreach($art in artigos $todos){ $dentro[(chave $art)]=1; foreach($f in $art.FindAll($ESC::Descendants,$TUDO)){ $dentro[(chave $f)]=1 } }
  foreach($e in $todos){
    if($dentro[(chave $e)]){ continue }
    if($e.Current.Name -match $ALERTA){ para 'alerta' }
    if($e.Current.Name -match $LOGIN -and (tipo $e) -match '^(Button|Hyperlink)$'){ para 'login' }
  }
}

function abrir($i){
  dele_voltou
  $e=els | Where-Object { (tipo $_) -match ('^(' + $PODE[$i][0] + ')$') -and $_.Current.Name -match $PODE[$i][1] } | Select-Object -First 1
  if(-not $e){ return $false }
  $o=$null
  if($e.TryGetCurrentPattern($IP,[ref]$o)){ $o.Invoke() } elseif($e.TryGetCurrentPattern($SP,[ref]$o)){ $o.Select() } else { return $false }
  Start-Sleep 6
  conferir (els)
  return $true
}
function ir($i,$endereco){
  if(-not (abrir $i)){ para 'tela' }
  if(-not $falso -and (valor (documento)) -notmatch ('^https://x\.com/' + $endereco)){ para 'tela' }
}

function ler_secao($secao,$teto,$conhecidos){
  $vistos=@{}; $sem_novo=0
  foreach($volta in 1..15){
    dele_voltou
    $todos=els; conferir $todos
    $novos=0; $ultimo=$null
    foreach($art in artigos $todos){
      $ultimo=$art
      $dentro=@($art.FindAll($ESC::Descendants,$TUDO))
      $link=$dentro | Where-Object { (tipo $_) -eq 'Hyperlink' } | ForEach-Object { valor $_ } | Where-Object { $_ -match $ENDERECO_DE_POST } | Select-Object -First 1
      if(-not $link -or $vistos[$link]){ continue }
      if($conhecidos -contains ($link -replace '.*/','')){ diz "FEITO $secao"; return }
      $vistos[$link]=1; $novos++
      $textos=@($dentro | Where-Object { (tipo $_) -eq 'Text' } | ForEach-Object { $_.Current.Name })
      $json=ConvertTo-Json -Compress @{link=$link; textos=$textos}
      diz ("ITEM $secao " + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json)))
      if($vistos.Count -ge $teto){ diz "FEITO $secao"; return }
    }
    if($novos -eq 0){ $sem_novo++ } else { $sem_novo=0 }
    if($sem_novo -ge 2){ break }
    $o=$null
    if($ultimo -and $ultimo.TryGetCurrentPattern($ROLAR,[ref]$o)){ $o.ScrollIntoView() }
    Start-Sleep 3
  }
  if($vistos.Count -eq 0 -and -not (els | Where-Object { $_.Current.Name -match $VAZIO })){ para 'tela' }
  diz "FEITO $secao"
}

$w=janela
if(-not $w){ espera 'janela' }
$h=[IntPtr]$w.Current.NativeWindowHandle
if([E]::IsIconic($h)){ [void][E]::ShowWindow($h,4); Start-Sleep 3 }
$todos=els; conferir $todos
$perfil=$todos | Where-Object { (tipo $_) -eq 'Hyperlink' -and $_.Current.Name -match '^(Profile|Perfil)$' } | Select-Object -First 1
if(-not $falso -and (-not $perfil -or (valor $perfil) -cne 'https://x.com/fromvinicius')){ para 'conta' }

ir 0 'i/bookmarks'
ler_secao 'bookmarks' $tetoBookmarks $conhecidos
ir 1 'home'
if(-not (abrir 3)){ para 'tela' }
[void](abrir 3)
if(abrir 4){ diz 'ORDEM recente' } else { diz 'ORDEM como estava' }
ler_secao 'seguindo' $tetoSeguindo @()
ir 2 'notifications'
if(abrir 5){ ler_secao 'marcados' $tetoMarcados @() } else { diz 'FEITO marcados' }
[void](abrir 1)
fim
