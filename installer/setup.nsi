; 安装包：只装给当前用户，不需要管理员权限。记录在 %LOCALAPPDATA%\ResearchSecretary，升级和卸载都不碰
Unicode true
!include MUI2.nsh
!include LogicLib.nsh
!define NAME "科研管理系统"
!define EXE "ResearchSecretary.exe"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ResearchSecretary"
Name "${NAME}"
OutFile "${OUT}"
RequestExecutionLevel user
ManifestDPIAware true
ShowInstDetails nevershow
ShowUninstDetails nevershow
InstallDir "$LOCALAPPDATA\Programs\ResearchSecretary"
!ifdef FAST
  SetCompressor zlib
!else
  SetCompressor /SOLID lzma
  SetCompressorDictSize 64
!endif
BrandingText "${NAME} ${VER}"
VIProductVersion "${VER}.0.0"
VIAddVersionKey /LANG=2052 ProductName "${NAME}"
VIAddVersionKey /LANG=2052 FileDescription "${NAME}安装程序"
VIAddVersionKey /LANG=2052 FileVersion "${VER}"
VIAddVersionKey /LANG=2052 ProductVersion "${VER}"
VIAddVersionKey /LANG=2052 LegalCopyright ""
!define MUI_ICON "${SRC}\resources\core\web\icon.ico"
!define MUI_UNICON "${SRC}\resources\core\web\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "打开${NAME}"
!define MUI_WELCOMEPAGE_TITLE "安装${NAME} ${VER}"
!define MUI_WELCOMEPAGE_TEXT "只安装到当前账户，不需要管理员权限，也不需要另装其他软件。$\r$\n$\r$\n点击“安装”开始。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

; 正在运行的先存好数据退出，再替换程序文件
!macro Quit
  ; 1.2 早期的版本，窗口由 Edge 打开
  IfFileExists "$INSTDIR\python\pythonw.exe" 0 +3
    DetailPrint "正在退出运行中的${NAME}"
    ExecWait '"$INSTDIR\python\pythonw.exe" "$INSTDIR\server.py" --quit'
  ${If} ${FileExists} "$INSTDIR\${EXE}"
    DetailPrint "正在退出运行中的${NAME}"
    ExecWait '"$INSTDIR\${EXE}" --quit'
    StrCpy $1 0
    ${Do}
      ClearErrors
      FileOpen $0 "$INSTDIR\${EXE}" a
      ${IfNot} ${Errors}
        FileClose $0
        ${ExitDo}
      ${EndIf}
      Sleep 500
      IntOp $1 $1 + 1
      ${If} $1 >= 40
        MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${NAME}仍在运行，请先关闭窗口。" /SD IDCANCEL IDRETRY +2
        Abort
        StrCpy $1 0
      ${EndIf}
    ${Loop}
  ${EndIf}
!macroend

!macro Clean
  RMDir /r "$INSTDIR\resources"
  RMDir /r "$INSTDIR\locales"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\*.dll"
  Delete "$INSTDIR\*.pak"
  Delete "$INSTDIR\*.bin"
  Delete "$INSTDIR\icudtl.dat"
  Delete "$INSTDIR\vk_swiftshader_icd.json"
  Delete "$INSTDIR\version"
  Delete "$INSTDIR\debug.log"
  Delete "$INSTDIR\LICENSE.electron.txt"
  Delete "$INSTDIR\LICENSES.chromium.html"
  ; 1.2 早期的版本留下的
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\web"
  RMDir /r "$INSTDIR\__pycache__"
  Delete "$INSTDIR\*.py"
  Delete "$INSTDIR\*.md"
  Delete "$INSTDIR\seed.json"
  Delete "$INSTDIR\installed"
!macroend

Section
  SetOutPath "$INSTDIR"
  !insertmacro Quit
  !insertmacro Clean
  File /r "${SRC}\*.*"
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${EXE}"
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${EXE}"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VER}"
  WriteRegStr HKCU "${KEY}" "Publisher" "furuibao"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  SectionGetSize 0 $0
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $0
SectionEnd

Section Uninstall
  !insertmacro Quit
  !insertmacro Clean
  ; 窗口的缓存，不是记录
  RMDir /r "$LOCALAPPDATA\ResearchSecretary\window"
  ; 只删自己装的文件
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\${NAME}.lnk"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
