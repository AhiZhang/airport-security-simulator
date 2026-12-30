# Work on a copy, so a report that is open in Word or WPS cannot block the export.
param([switch]$Slides)
$ErrorActionPreference = 'Stop'
$name = '秋季大作业报告'
$source = Join-Path $PWD "提交材料\$name.docx"
$build = Join-Path $PWD 'output\build'
New-Item -ItemType Directory -Force $build | Out-Null
# Plain strings only. Word hangs in ExportAsFixedFormat on a path returned by Join-Path.
$docx = "$build\$name.docx"
$pdf = "$build\$name.pdf"

$in = [IO.File]::Open($source, 'Open', 'Read', 'ReadWrite,Delete')
try {
    $copy = [IO.File]::Create($docx)
    try { $in.CopyTo($copy) } finally { $copy.Close() }
} finally { $in.Close() }

$word = New-Object -ComObject Word.Application
$word.DisplayAlerts = 0
$doc = $null
try {
    $doc = $word.Documents.Open($docx, $false, $false, $false)
    foreach ($toc in $doc.TablesOfContents) {
        $toc.Update()
        # Word resets the TOC styles. Tight lines keep it on one page.
        $toc.Range.ParagraphFormat.LineSpacingRule = 0
        $toc.UpdatePageNumbers()
        $toc.Range.ParagraphFormat.LineSpacingRule = 0
    }
    $doc.Save()
    $doc.ExportAsFixedFormat($pdf, 17)
    "报告共 $($doc.ComputeStatistics(2)) 页"
} finally {
    # Close without saving first. A dirty document would leave a hidden prompt and a stuck Word.
    if ($doc) { $doc.Close(0) }
    $word.Quit()
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
}
try { Copy-Item -LiteralPath $pdf -Destination (Join-Path $PWD "提交材料\$name.pdf") -Force }
catch { "提交材料里的 PDF 正被打开，没有替换；压缩包里的是新的。" }

if ($Slides) {
    $out = "$env:TEMP\newppt\v5"
    New-Item -ItemType Directory -Force $out | Out-Null
    $app = New-Object -ComObject PowerPoint.Application
    try {
        $deck = $app.Presentations.Open((Join-Path $PWD '提交材料\秋季大作业PPT.pptx'), -1, 0, 0)
        foreach ($s in $deck.Slides) { $s.Export("$out\$($s.SlideIndex).png", 'PNG', 1280, 720) }
        "slides: $($deck.Slides.Count)"
        $deck.Close()
    } finally { if ($app.Presentations.Count -eq 0) { $app.Quit() } }
}
