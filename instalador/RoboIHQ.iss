; Instalador do Robô IHQ para Windows (Inno Setup 6).
; Não compile à mão: rode instalador\construir.ps1, que prepara a pasta "montagem" (Python, navegador e painel)
; e chama o ISCC com /DVersao=... e /DMontagem=...

#ifndef Versao
  #define Versao "0.0.0"
#endif
#ifndef Montagem
  #define Montagem "..\montagem"
#endif

[Setup]
AppId={{6F1D3C52-6C55-4C1B-9D0E-7B3A8C1E2F45}
AppName=Robô IHQ
AppVersion={#Versao}
AppVerName=Robô IHQ {#Versao}
AppPublisher=Lapp
DefaultDirName={autopf}\Robo IHQ
DefaultGroupName=Robô IHQ
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\saida
OutputBaseFilename=RoboIHQ-Setup-{#Versao}
SetupIconFile=robo-ihq.ico
UninstallDisplayIcon={app}\robo-ihq.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
; O atalho de iniciar com o Windows é do usuário que instala (é ele quem roda o robô)
UsedUserAreasWarning=no

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "comwindows"; Description: "Ligar o robô sozinho quando eu entrar no Windows"
Name: "desktop"; Description: "Criar atalho na Área de Trabalho"
Name: "rede"; Description: "Abrir o painel para os outros computadores da rede do laboratório (só rede privada)"; Flags: unchecked

[Files]
Source: "{#Montagem}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "robo-ihq.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Atualização: tira o código antigo para não sobrar arquivo de versão anterior (os dados ficam em ProgramData)
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\frontend"

[Icons]
Name: "{group}\Robô IHQ"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\windows\abrir.ps1"""; IconFilename: "{app}\robo-ihq.ico"; Comment: "Liga o robô e abre o painel"
Name: "{group}\Parar o Robô IHQ"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\windows\parar.ps1"""; IconFilename: "{app}\robo-ihq.ico"
Name: "{group}\Dados e logs do Robô IHQ"; Filename: "{commonappdata}\Robo IHQ"
Name: "{group}\Desinstalar o Robô IHQ"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Robô IHQ"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\windows\abrir.ps1"""; IconFilename: "{app}\robo-ihq.ico"; Tasks: desktop
Name: "{userstartup}\Robô IHQ"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\windows\abrir.ps1"" -SemNavegador"; IconFilename: "{app}\robo-ihq.ico"; Tasks: comwindows

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\windows\abrir.ps1"""; Description: "Abrir o Robô IHQ agora"; Flags: postinstall nowait runasoriginaluser skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\windows\remover.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoverRoboIHQ"

[Code]
var
  PaginaConfig: TInputQueryWizardPage;
  ModoReal: TNewCheckBox;

function PastaDados(): String;
begin
  Result := ExpandConstant('{commonappdata}\Robo IHQ');
end;

function JaConfigurado(): Boolean;
begin
  Result := FileExists(PastaDados() + '\.env');
end;

procedure InitializeWizard();
begin
  PaginaConfig := CreateInputQueryPage(wpSelectTasks, 'Acesso ao painel',
    'Quem administra o Robô IHQ?',
    'Informe os usuários do apLIS que entram no painel como administradores (separe por vírgula). ' +
    'Os demais usuários do apLIS entram como operadores: rodam listas, mas não mudam configurações.');
  PaginaConfig.Add('Usuários administradores do apLIS:', False);
  ModoReal := TNewCheckBox.Create(PaginaConfig);
  ModoReal.Parent := PaginaConfig.Surface;
  ModoReal.Top := PaginaConfig.Edits[0].Top + PaginaConfig.Edits[0].Height + ScaleY(16);
  ModoReal.Width := PaginaConfig.SurfaceWidth;
  ModoReal.Height := ScaleY(24);
  ModoReal.Caption := 'Operar o apLIS de verdade (desmarcado = só simulação, para testar)';
  ModoReal.Checked := False;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { Atualização: a configuração que já existe é mantida }
  Result := (PageID = PaginaConfig.ID) and JaConfigurado();
end;

function SemAspas(const S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '"', '', True);
end;

function ParametrosConfigurar(Param: String): String;
begin
  Result := '-Usuario "' + SemAspas(GetUserNameString()) + '" -Admins "' + SemAspas(PaginaConfig.Values[0]) + '"';
  if ModoReal.Checked then
    Result := Result + ' -Modo real'
  else
    Result := Result + ' -Modo simulacao';
  if WizardIsTaskSelected('rede') then
    Result := Result + ' -Rede';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
  Parar: String;
begin
  { Atualização: desliga o robô antes de trocar os arquivos }
  Parar := ExpandConstant('{app}\windows\parar.ps1');
  if FileExists(Parar) then
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + Parar + '" -Silencioso', '',
      SW_HIDE, ewWaitUntilTerminated, Codigo);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Codigo: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := 'Preparando dados, configuração e HTTPS...';
    if not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
        ExpandConstant('{app}\windows\configurar.ps1') + '" ' + ParametrosConfigurar(''), '',
        SW_HIDE, ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
      SuppressibleMsgBox('A configuração do Robô IHQ não terminou (código ' + IntToStr(Codigo) + '). ' +
        'Veja o arquivo ' + PastaDados() + '\logs\configurar.log e rode o instalador de novo.',
        mbError, MB_OK, IDOK);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  ArqSenha: String;
  Senha: AnsiString;
begin
  if CurPageID = wpFinished then
  begin
    ArqSenha := PastaDados() + '\senha-admin-inicial.txt';
    if LoadStringFromFile(ArqSenha, Senha) then
    begin
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
        'Painel: https://localhost:8000' + #13#10 +
        'Entre com o seu usuário e senha do apLIS.' + #13#10#13#10 +
        'Conta reserva do painel: usuário "admin", senha "' + String(Senha) + '". ' +
        'Anote agora; ela também fica no arquivo .env em ' + PastaDados() + '.';
      DeleteFile(ArqSenha);
      WizardForm.AdjustLabelHeight(WizardForm.FinishedLabel);
      WizardForm.RunList.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(12);
    end;
  end;
end;
