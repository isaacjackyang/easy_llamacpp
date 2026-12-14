# Exercise selection without running the launcher or opening local models.
$ErrorActionPreference = 'Stop'
$ScriptRoot = Split-Path -Parent $PSScriptRoot
$Tokens = $Errors = $null
$Ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $ScriptRoot 'PS1/Start_LCPP.ps1'), [ref]$Tokens, [ref]$Errors)
if ($Errors.Count) { throw ($Errors | Out-String) }
foreach ($Statement in $Ast.EndBlock.Statements) {
    if ($Statement -is [Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($Statement.Extent.Text))
    }
}
$script:GgufMetadataCache = @{}
$script:GgufArchitectureCache = @{}
function Write-TestString([string]$Text) {
    $Bytes = [Text.Encoding]::UTF8.GetBytes($Text)
    $Writer.Write([uint64]$Bytes.Length)
    $Writer.Write($Bytes)
}
function Write-TestHeader([string]$Path, [string]$Case) {
    $Writer = [IO.BinaryWriter]::new([IO.File]::Create($Path))
    try {
        $Writer.Write([uint32]0x46554747)
        $Writer.Write([uint32]3)
        $Writer.Write([uint64]0)
        $Counts = @{ late=6; absent=3; corrupt=2; shard=1 }
        $Writer.Write([uint64]$Counts[$Case])
        Write-TestString 'general.architecture'
        $Writer.Write([uint32]8)
        Write-TestString 'demo'
        if ($Case -ne 'shard') {
            Write-TestString 'tokenizer.ggml.tokens'
            $Writer.Write([uint32]9)
            $Writer.Write([uint32]8)
            if ($Case -eq 'corrupt') {
                $Writer.Write([uint64]::MaxValue)
                return
            }
            $Writer.Write([uint64]200002)
            Write-TestString 'demo.nextn_predict_layers'
            $Writer.Write([byte[]]::new(200000 * 8))
            Write-TestString ('x' * 5000)
            Write-TestString 'tokenizer.ggml.scores'
            $Writer.Write([uint32]9)
            $Writer.Write([uint32]6)
            $Writer.Write([uint64]200002)
            $Writer.Write([byte[]]::new(200002 * 4))
        }
        if ($Case -eq 'late') {
            Write-TestString 'demo.nextn_predict_layers'
            $Writer.Write([uint32]4)
            $Writer.Write([uint32]1)
            Write-TestString 'demo.context_length'
            $Writer.Write([uint32]10)
            $Writer.Write([uint64]262144)
        }
        # In the absent and shard cases these bytes follow the metadata region.
        Write-TestString 'demo.block_count'
        $Writer.Write([uint32]4)
        $Writer.Write([uint32]64)
    } finally { $Writer.Dispose() }
}

foreach ($Case in 'late','absent','shard','corrupt') {
    $Path = [IO.Path]::GetTempFileName()
    try {
        Write-TestHeader $Path $Case
        if ((Get-GgufArchitectureHint $Path) -ne 'demo') { throw "$Case architecture" }
        $Timer = [Diagnostics.Stopwatch]::StartNew()
        $Layers = Get-ModelRepeatingLayerCount $Path
        # Even a negative result should be cached while changing settings.
        $Lock = [IO.File]::Open($Path, 'Open', 'ReadWrite', 'None')
        try {
            $Mtp = Test-HasEmbeddedMtpHead $Path
            $Context = Get-GgufTrainingContextSize $Path
        } finally { $Lock.Dispose() }
        if ($Case -eq 'late') {
            if (-not $Mtp -or $Layers -ne 64 -or $Context -ne 262144) { throw 'Fields after tokenizer were lost' }
        } elseif ($Mtp -or $null -ne $Layers -or $null -ne $Context) {
            throw "$Case unexpected metadata"
        }
        if ($Timer.ElapsedMilliseconds -gt 2000) { throw "$Case selection took $($Timer.ElapsedMilliseconds) ms" }
        Write-Output "PASS $Case ($($Timer.ElapsedMilliseconds) ms)"
    } finally { [IO.File]::Delete($Path) }
}
