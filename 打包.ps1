# 填好并保存“提交材料”里的 Word 和 PPT 后运行：更新目录、导出 PDF、打包。不会改动原文件。
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& .\output\handin_build\export.ps1
& .\.venv\Scripts\python.exe output\handin_build\pack.py
