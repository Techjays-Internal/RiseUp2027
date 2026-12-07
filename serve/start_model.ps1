# Start a local open model with llama.cpp's llama-server, on this machine only (127.0.0.1).
#   powershell -ExecutionPolicy Bypass -File serve\start_model.ps1 -Model models\Qwen3.5-2B-Q4_K_M.gguf -Server llama.cpp\llama-server.exe
# Get llama-server from the official llama.cpp release (llama-<build>-bin-win-cpu-x64.zip,
# github.com/ggml-org/llama.cpp/releases) and a 4-bit GGUF model from Hugging Face; check each
# file's SHA-256 against the published one before running it.
param(
    [Parameter(Mandatory = $true)][string]$Model,
    [string]$Server = "llama.cpp\llama-server.exe",
    [int]$Port = 8091,
    [int]$Threads = 8,
    [int]$Context = 8192
)
if (-not (Test-Path $Server)) { throw "llama-server not found at $Server" }
if (-not (Test-Path $Model)) { throw "model not found at $Model" }
# --jinja: the model's own chat template, needed for tool calls (the linking agent, agent/)
& $Server -m $Model --host 127.0.0.1 --port $Port -c $Context -t $Threads --jinja
