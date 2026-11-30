param(
    [Parameter(Mandatory = $true)][string]$Dir,
    [string]$PdfDir = $env:TEMP
)

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0

$results = @()
foreach ($file in Get-ChildItem -LiteralPath $Dir -Filter *.docx | Sort-Object Name) {
    $doc = $word.Documents.Open($file.FullName, $false, $false)
    try {
        $doc.Fields.Update() | Out-Null
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        $doc.Repaginate()
        $doc.Save()
        $pages = $doc.ComputeStatistics(2)
        $pdf = Join-Path $PdfDir ($file.BaseName + "_preview.pdf")
        $doc.ExportAsFixedFormat($pdf, 17)
        $results += [pscustomobject]@{ Name = $file.Name; Pages = $pages; Pdf = $pdf }
    }
    finally {
        $doc.Close(0)
    }
}
$word.Quit()
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null

$results | ForEach-Object { "{0}`t{1} pages`t{2}" -f $_.Name, $_.Pages, $_.Pdf }
