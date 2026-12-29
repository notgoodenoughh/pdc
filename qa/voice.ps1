$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
$fmt=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,16,1)
New-Item -ItemType Directory -Force private/phrases | Out-Null
$i=0
foreach ($speaker in 'Microsoft Irina Desktop','Microsoft Pavel'){
  $voice.SelectVoice($speaker)
  foreach ($line in Get-Content qa/phrases.md -Encoding UTF8){
    $voice.SetOutputToWaveFile("$pwd\private\phrases\$i.wav",$fmt)
    $voice.Speak($line.Split('|')[0])
    $voice.SetOutputToNull()
    $i++
  }
}
$voice.Dispose()
