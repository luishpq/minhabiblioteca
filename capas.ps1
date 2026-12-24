# Le trabalhos (JSON: src,out,tipo) e grava capas JPEG de 260px. PDF via Windows.Data.Pdf, sem instalar nada.
param([string]$Jobs)
Add-Type -AssemblyName System.Drawing, System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$ext=[System.WindowsRuntimeSystemExtensions].GetMethods()
$op=($ext|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
$ac=($ext|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'})[0]
function Wait-Op($o,$t){$k=$op.MakeGenericMethod($t).Invoke($null,@($o)); if(-not $k.Wait(20000)){throw 'tempo'}; $k.Result}
function Wait-Act($o){$k=$ac.Invoke($null,@($o)); if(-not $k.Wait(20000)){throw 'tempo'}}
$enc=[Drawing.Imaging.ImageCodecInfo]::GetImageEncoders()|?{$_.MimeType -eq 'image/jpeg'}
$ep=New-Object Drawing.Imaging.EncoderParameters 1; $ep.Param[0]=New-Object Drawing.Imaging.EncoderParameter ([Drawing.Imaging.Encoder]::Quality),([long]78)
$ok=0;$no=0
foreach($j in ([IO.File]::ReadAllText($Jobs)|ConvertFrom-Json)){
 if(Test-Path -LiteralPath $j.out){continue}
 try{
  if($j.tipo -eq 'pdf'){
   $f=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($j.src)) ([Windows.Storage.StorageFile])
   $d=Wait-Op ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($f)) ([Windows.Data.Pdf.PdfDocument])
   $p=$d.GetPage(0); $s=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
   $o=New-Object Windows.Data.Pdf.PdfPageRenderOptions; $o.DestinationWidth=520
   Wait-Act ($p.RenderToStreamAsync($s,$o)); $st=[IO.WindowsRuntimeStreamExtensions]::AsStream($s)
  } else {$st=New-Object IO.MemoryStream (,[IO.File]::ReadAllBytes($j.src))}
  $im=[Drawing.Image]::FromStream($st); $w=260; $h=[Math]::Min(520,[int]($im.Height*$w/$im.Width))
  $b=New-Object Drawing.Bitmap $w,$h; $g=[Drawing.Graphics]::FromImage($b); $g.InterpolationMode='HighQualityBicubic'; $g.Clear([Drawing.Color]::White); $g.DrawImage($im,0,0,$w,$h)
  $b.Save($j.out,$enc,$ep); $g.Dispose();$b.Dispose();$im.Dispose();$st.Dispose(); $ok++
 }catch{$no++}
}
"capas ok=$ok falhas=$no"
