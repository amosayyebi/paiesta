param(
    [int]$Port = 18893,
    [int]$InferencePort = 19933,
    [string]$LlamaServer,
    [string]$Model,
    [string]$Alias = "local-model",
    [string]$DataDir,
    [string]$CreateAccount,
    [int]$Context = 4096
)
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Install Python 3.10 or later and make python available on PATH."
    }
    if ($CreateAccount) {
        $options = @("-m", "team.server", "create-account", $CreateAccount)
    } else {
        $options = @("-m", "team.server", "serve", "--setup", "--port", "$Port", "--inference-port", "$InferencePort", "--alias", $Alias, "--context", "$Context")
        if ($LlamaServer -or $Model) {
            if (-not ($LlamaServer -and $Model)) { throw "Provide both -LlamaServer and -Model." }
            $options += @("--llama-server", $LlamaServer, "--gguf", $Model)
        }
    }
    if ($DataDir) { $options += @("--data", $DataDir) }
    & python @options
    if ($LASTEXITCODE -ne 0) { throw "Paiesta exited with status $LASTEXITCODE." }
} finally {
    Pop-Location
}
