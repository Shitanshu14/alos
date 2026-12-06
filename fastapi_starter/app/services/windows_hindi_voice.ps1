param([Parameter(Mandatory=$true)][string]$OutputPath)

$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$synthType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$voice = $synthType::AllVoices | Where-Object { $_.Language -eq 'hi-IN' -and $_.DisplayName -like '*Kalpana*' } | Select-Object -First 1
if (!$voice) {
    $voice = $synthType::AllVoices | Where-Object Language -eq 'hi-IN' | Select-Object -First 1
}
if (!$voice) { throw 'No Windows hi-IN voice is installed' }

$synth = New-Object $synthType.FullName
$synth.Voice = $voice
$operation = $synth.SynthesizeTextToStreamAsync([Console]::In.ReadToEnd())
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1
} | Select-Object -First 1
$task = $asTask.MakeGenericMethod($streamType).Invoke($null, @($operation))
$task.GetAwaiter().GetResult() | Out-Null
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
try {
    $output = [IO.File]::Create($OutputPath)
    try { $stream.CopyTo($output) } finally { $output.Dispose() }
} finally {
    $stream.Dispose()
    $synth.Dispose()
}
