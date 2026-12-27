# Starts the local model server from D:. Keep this window open; press Ctrl+C to stop it.
$env:OLLAMA_MODELS = "D:\ollama\models"
$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
& "D:\ollama\app\ollama.exe" serve
