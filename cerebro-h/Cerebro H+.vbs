' Cerebro H+ - abre el aplicativo SIN mostrar la ventana negra.
' Lo usa el acceso directo del Escritorio (crear_acceso_directo.bat).
Set fso = CreateObject("Scripting.FileSystemObject")
carpeta = fso.GetParentFolderName(WScript.ScriptFullName)
CreateObject("WScript.Shell").Run """" & carpeta & "\iniciar.bat"" app", 0, False
