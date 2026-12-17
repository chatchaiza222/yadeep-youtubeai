param([switch]$List, [string]$InputText, [string]$OutputWav, [string]$Voice)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
[void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType=WindowsRuntime]
function Receive-SpeechResult($Operation, $Type) {
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1
    } | Select-Object -First 1
    $job = $method.MakeGenericMethod($Type).Invoke($null, @($Operation))
    $job.Wait()
    $job.Result
}
$voices = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object Language -like 'th-*')
if ($List) { $voices | ForEach-Object { $_.DisplayName }; exit 0 }
if ($Voice) { $voices = @($voices | Where-Object DisplayName -eq $Voice) }
if (!$voices.Count) { throw 'ไม่พบเสียงภาษาไทยที่เลือก โปรดติดตั้งเสียงภาษาไทยใน Windows' }
$tts = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
try {
    $tts.Voice = $voices[0]
    $text = [IO.File]::ReadAllText($InputText, [Text.Encoding]::UTF8)
    $stream = Receive-SpeechResult $tts.SynthesizeTextToStreamAsync($text) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = [Windows.Storage.Streams.DataReader]::new($stream.GetInputStreamAt(0))
    [void](Receive-SpeechResult $reader.LoadAsync([uint32]$stream.Size) ([uint32]))
    $bytes = [byte[]]::new([int]$stream.Size)
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes($OutputWav, $bytes)
} finally {
    if ($reader) { $reader.Dispose() }
    if ($stream) { $stream.Dispose() }
    $tts.Dispose()
}
