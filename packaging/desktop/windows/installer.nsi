; NSIS installer for MijiaApiApp (Windows)
; Build with: makensis /DPRODUCT_VERSION=1.0.0 /DSOURCE_DIR=<dist/windows> installer.nsi

!define PRODUCT_NAME "MijiaApiApp"
!ifndef PRODUCT_VERSION
!define PRODUCT_VERSION "1.0.0"
!endif
!ifndef SOURCE_DIR
!define SOURCE_DIR "..\..\..\dist\windows"
!endif

Name "${PRODUCT_NAME} ${PRODUCT_VERSION}"
OutFile "${SOURCE_DIR}\MijiaApiApp-setup-${PRODUCT_VERSION}.exe"
InstallDir "$LOCALAPPDATA\${PRODUCT_NAME}"
InstallDirRegKey HKCU "Software\${PRODUCT_NAME}" "InstallDir"
RequestExecutionLevel user
ShowInstDetails show
SetCompressor /SOLID lzma

Page Directory
Page InstFiles
UninstPage UninstConfirm
UninstPage InstFiles

Section "Main"
  SetOutPath "$INSTDIR"
  File "${SOURCE_DIR}\mijia-api-app.exe"
  File "${SOURCE_DIR}\NOTICE.md"
  File "${SOURCE_DIR}\LICENSE.upstream"
  WriteUninstaller "$INSTDIR\uninstall.exe"

  WriteRegStr HKCU "Software\${PRODUCT_NAME}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}" "DisplayName" "${PRODUCT_NAME}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}" "UninstallString" "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}" "DisplayVersion" "${PRODUCT_VERSION}"

  CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
  CreateShortcut "$SMPROGRAMS\${PRODUCT_NAME}\Start MijiaApiApp.lnk" "$INSTDIR\mijia-api-app.exe" "serve"
  CreateShortcut "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk" "$INSTDIR\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\mijia-api-app.exe"
  Delete "$INSTDIR\NOTICE.md"
  Delete "$INSTDIR\LICENSE.upstream"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\Start MijiaApiApp.lnk"
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk"
  RMDir "$SMPROGRAMS\${PRODUCT_NAME}"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}"
  DeleteRegKey HKCU "Software\${PRODUCT_NAME}"
SectionEnd
