# UI regression tests. Only load function definitions, never start the launcher.
. "$PSScriptRoot/Test-LauncherOptions.ps1"
# Exercise the fallback renderer and capture rows even from an interactive console.
function New-MenuFrame { return $null }
function Clear-Host {}
function Get-ConsoleWidth { $script:Columns }
function Get-ConsoleHeight { 24 }
function Write-Host {
    param($Object, $ForegroundColor, $BackgroundColor, [switch]$NoNewline)
    $script:Line += $Object
    if (-not $NoNewline) {
        if ((Get-TextDisplayWidth $script:Line) -gt $script:Columns) {
            throw "Line overflow at $script:Columns columns [$script:Line]"
        }
        $script:Rendered.Add($script:Line)
        $script:Line = ''
    }
}
function Set-TestKeys {
    param([int[]]$Codes)
    $script:Line = ''
    $script:Rendered = New-Object 'Collections.Generic.List[string]'
    $script:Queue = New-Object 'Collections.Generic.Queue[int]'
    foreach ($Code in $Codes) { $script:Queue.Enqueue($Code) }
}
function Read-ConsoleKey {
    $Code = $script:Queue.Dequeue()
    [pscustomobject]@{ VirtualKeyCode = $Code; Character = [char]$Code }
}
function Read-Host { '[missing' }
function Resolve-ModelPath { param($Path) $Path }
function Resolve-ModelEntryCapabilities { @{ chat=$true; tools=$true; vision=$true } }
function Get-ModelFileSizeLabel { '[--]' }
function Get-LaunchConfigValueText { '12345678' }
$Series = @(foreach ($i in 1..30) {
    [pscustomobject]@{ Name = "模型系列 $i"; Key = $i; Count = 2; AvailableCount = 1 }
})
$Models = @(foreach ($i in 1..20) {
    [pscustomobject]@{ name = "測試模型 $i"; path = "$Root\missing-$i.gguf"; switch_timing = $null; notes = '測試 ' * 15 }
})
$Entries = @(foreach ($i in 1..30) {
    [pscustomobject]@{ Name = "設定檔 $i"; Description = '參數 / Settings ' * 18; Value = $i }
})
foreach ($script:Columns in @(48,80,120,160)) {
    Set-TestKeys @(40,13)
    Assert-Equal (Show-MainLauncherMenu) 'TuneLaunch' 'Arrow and Enter'
    Set-TestKeys @(49)
    Assert-Equal (Show-MainLauncherMenu) 'QuickStart' 'Shortcut'
    Set-TestKeys @(27)
    Assert-Equal (Show-MainLauncherMenu) $null 'Escape'
    Set-TestKeys @(34,13)
    Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) 11 'Profiles page down'
    Set-TestKeys @(47,34,49,53,13)
    $Choice = Show-ModelSeriesMenu -Series $Series
    Assert-Equal $Choice.Group.Key 15 'Absolute series number across pages'
    if (-not ($script:Rendered -match '^>\s+\[15\]\s+模型系列 15')) { throw 'Series numbering restarted on page two' }
    if (-not ($script:Rendered -match 'No match')) { throw 'Missing search feedback' }
    Set-TestKeys @(34,40,32)
    $Choice = Show-ModelVariantMenu -SeriesEntry @{ Name='Test'; Models=$Models }
    Assert-Equal $Choice.Model.path $Models[8].path 'Select exact variant'
    if (-not ($script:Rendered -match 'Tools:Y') -or -not ($script:Rendered -match 'Rerank:N')) {
        throw 'Model capabilities incomplete'
    }
    Set-TestKeys @(27)
    $null = Show-LaunchConfigGrid @{} ''
    $Vision = @($Models | ForEach-Object { [pscustomobject]@{ MmprojPath=$_.path } })
    Set-TestKeys @(34,13)
    $Choice = Show-VisionCandidateMenu -VisionCandidates $Vision -PrimaryModelPath $Models[0].path
    Assert-Equal $Choice.Candidate.MmprojPath $Models[14].path 'Vision file page down'
    Write-Output "PASS: keyboard selection and CJK layout at $script:Columns columns"
}

# Returning one series must not confuse its variant count with the row count.
function Read-Host { '系列 23' }
Set-TestKeys @(47,40,13)
Assert-Equal (Show-ModelSeriesMenu $Series).Group.Key 23 'Keep search results on navigation'

# Navigation reuses display values. Both edit keys must invalidate the cache.
function Get-LaunchConfigValueText {
    param($Config,$Item)
    if ($Item.Key -eq 'Model') { $script:Reads++ }
    return $Config.ModelName
}
function Edit-LaunchConfigItem {
    param($Config,$Item,$IndexPath)
    $script:EditedKey = $Item.Key
    $Config.ModelName += 'X'
}
$script:Reads = 0
Set-TestKeys @(40,38,13,32,27)
$null = Show-LaunchConfigGrid @{ModelName='Initial'} ''
Assert-Equal $script:Reads 3 'One read initially and one after each edit'
if (-not ($script:Rendered -match 'InitialXX')) { throw 'Grid kept a stale value after editing' }
Assert-Equal (Get-FitText '中文AB測試' 7 -Ellipsis '') '中文AB' 'Do not split wide characters'
Write-Output 'PASS: search retention, value caching and edit invalidation'

# List paging must follow both ordinary navigation and page shortcuts.
Set-TestKeys @(40,32)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries 9) 11 'Down across a page then Space'
Set-TestKeys @(38,13)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries 10) 10 'Up across a page then Enter'
Set-TestKeys @(39,32)
Assert-Equal (Show-ModelSeriesMenu $Series).Group.Key 15 'Right to next series page'
Set-TestKeys @(49,53,13)
Assert-Equal (Show-ModelVariantMenu @{ Name='Test'; Models=$Models }).Model.path $Models[14].path 'Two-digit variant on last page'
if (-not ($script:Rendered -match '^>\s+\[15\]\s+測試模型 15')) { throw 'Variant label does not match selected number' }
Set-TestKeys @(39,32)
Assert-Equal (Show-VisionCandidateMenu $Vision).Candidate.MmprojPath $Models[14].path 'Right to next vision page'
Set-TestKeys @(40,38,32)
Assert-Equal (Read-MenuConfirmationKey) 32 'Navigation cannot confirm a benchmark'
Set-TestKeys @(32)
Assert-Equal (Wait-StatusViewAction) 'Exit' 'Space returns from status'

Set-TestKeys @(39)
Assert-Equal (Read-MenuConfirmationKey) 13 'Right confirms when no horizontal target exists'
Set-TestKeys @(39)
Assert-Equal (Wait-StatusViewAction) 'Exit' 'Right returns from status like Enter'
Set-TestKeys @(39)
Assert-Equal (Show-MainLauncherMenu) 'QuickStart' 'Right on single-page menu'
Set-TestKeys @(39,39,39)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries 3) 24 'Right pages twice then selects on last page'
if (-not ($script:Rendered -match '右鍵翻頁') -or -not ($script:Rendered -match '右鍵/Enter/Space')) {
    throw 'Footer does not track Right behavior'
}
Set-TestKeys @(39,39,37,13)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries 3) 14 'Left returns one page in the same row'
if (-not ($script:Rendered -match '左鍵上頁')) { throw 'Previous-page hint missing' }
Set-TestKeys @(39,37,37)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) $null 'Left goes back at first page'
Assert-Equal $script:Queue.Count 0 'Left did not exit early'
Set-TestKeys @(39,37,32)
Assert-Equal (Show-ModelSeriesMenu $Series).Group.Key 1 'Left pages back through series'
Set-TestKeys @(39,39,37,13)
Assert-Equal (Show-ModelVariantMenu @{Name='Test';Models=$Models}).Model.path $Models[7].path 'Left from final variant page'
Set-TestKeys @(39,37,13)
Assert-Equal (Show-VisionCandidateMenu $Vision).Candidate.MmprojPath $Models[0].path 'Left pages back through vision files'
Set-TestKeys @(39,39,39)
Assert-Equal (Show-ModelSeriesMenu $Series).Group.Key 29 'Right on partial final series page'
Set-TestKeys @(47,39)
Assert-Equal (Show-ModelSeriesMenu $Series).Group.Key 23 'Right on filtered single page'
Set-TestKeys @(39,39,39)
Assert-Equal (Show-ModelVariantMenu @{Name='Test';Models=$Models}).Model.path $Models[14].path 'Right on final variant page'
Set-TestKeys @(39,39)
Assert-Equal (Show-VisionCandidateMenu $Vision).Candidate.MmprojPath $Models[14].path 'Right on final vision page'
Set-TestKeys @(49,50,39)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) 12 'Right confirms number entry before final page'
Set-TestKeys @(57,57,39,8,39)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) 9 'Right validates number like Enter'

# Drive the grid without editing, saving or launching anything.
function Show-LaunchConfigItemHelp {
    param($Config,$Item,$CurrentValue)
    $script:Visited.Add($Item.Key)
}
function Test-GridPath([int[]]$Codes, [string[]]$Expected, [string]$Label) {
    Set-TestKeys ($Codes + 27)
    $script:Visited = New-Object 'Collections.Generic.List[string]'
    $null = Show-LaunchConfigGrid @{ModelName='Test'} ''
    Assert-Equal ($script:Visited -join ',') ($Expected -join ',') $Label
}
$GridItems = @(Get-LaunchConfigItems)
foreach ($script:Columns in @(48,120)) {
    $Size = if ($script:Columns -eq 48) { 4 } else { 8 }
    $Pages = @(Get-LaunchConfigPages $GridItems $Size)
    $script:EditedKey = ''
    if ($Size -eq 4) {
        Test-GridPath @(37) @('Model') 'Single column Left returns'
        Test-GridPath @(39) @('Model','Model') 'Single column Right edits current item'
        Assert-Equal $script:EditedKey 'Model' 'Single column edit'
    }
    else {
        Test-GridPath @(39,37,37) @('Model','LlamaBinDirectory','Model') 'Left moves to first column then returns'
        if (-not ($script:Rendered -match '左鍵移至左欄')) { throw 'Left-column hint missing' }
        Test-GridPath @(39,40,37) @('Model','LlamaBinDirectory','ContextSize','VisionModel') 'Left stays on the same row'
        Test-GridPath @(39,39) @('Model','LlamaBinDirectory','LlamaBinDirectory') 'Right moves then edits'
        Assert-Equal $script:EditedKey 'LlamaBinDirectory' 'Right column edit'
    }
    Test-GridPath @(38,40) @('Model','Back','Model') 'Up and down wrap across categories'
    Set-TestKeys @(38,39)
    $null = Show-LaunchConfigGrid @{ModelName='Test'} ''
    Assert-Equal $script:Queue.Count 0 'Right activates lone Back on final row'
    foreach ($Confirm in @(13,32,39)) {
        if ($Size -eq 4) { Set-TestKeys @(119,40,40,40,40,40,$Confirm) }
        else { Set-TestKeys @(119,39,40,40,$Confirm) }
        $Config = @{ModelName='Test'}
        $Result = Show-LaunchConfigGrid $Config ''
        if (-not [object]::ReferenceEquals($Result,$Config)) { throw 'Start confirmation failed' }
    }
}
$First = $Pages[0].Items
$Next = $Pages[1].Items
Test-GridPath @(39,40,40,40,38) @($First[0].Key,$First[1].Key,$First[3].Key,$First[5].Key,$Next[1].Key,$First[5].Key) 'Keep right column across groups'
Test-GridPath @(119,39,40,40,40,40) @('Model','ApplyAutoTune','SaveProfile','SaveDefault','Start','Back','Model') 'Right column reaches short final row'
Write-Output 'PASS: arrows and confirmation keys across lists, pages, categories and incomplete rows'

# Multi-digit rows align with single digits and keep their absolute indices.
$script:Columns = 80
$Hundred = @(foreach ($i in 1..105) {
    [pscustomobject]@{ Name="設定檔 $i"; Description=''; Value=$i }
})
Set-TestKeys @(49,48,48,32)
Assert-Equal (Show-ListMenu 'Profiles' '' $Hundred) 100 'Three-digit selection'
foreach ($n in @(1,9,10,100)) {
    $Row = $script:Rendered -match ("^.\s+\[{0}\]\s+設定檔 {0}\s*$" -f $n)
    if (-not $Row -or $Row[0].IndexOf('設定檔') -ne 9) { throw "Incorrect number or alignment for $n" }
}
Set-TestKeys @(57,57,13,8,32)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) 9 'Out-of-range input cannot confirm'
Set-TestKeys @(50)
Assert-Equal (Show-ModelVariantMenu @{Name='Test';Models=$Models[0..2]}).Model.path $Models[1].path 'Short list direct shortcut'
foreach ($Back in @(8,37)) {
    Set-TestKeys @(49,53,$Back,48,13)
    Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) 10 'Delete last digit'
    Set-TestKeys @($Back)
    Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) $null 'Return from profiles'
    Set-TestKeys @($Back)
    Assert-Equal (Show-ModelSeriesMenu $Series).Action 'Back' 'Return from series'
    Set-TestKeys @($Back)
    Assert-Equal (Show-ModelVariantMenu @{Name='Test';Models=$Models}).Action 'Back' 'Return from variants'
    Set-TestKeys @($Back)
    Assert-Equal (Show-VisionCandidateMenu $Vision).Action 'Back' 'Return from vision'
    Set-TestKeys @($Back)
    Assert-Equal (Show-LaunchConfigGrid @{ModelName='Test'} '') $null 'Return from grid'
    Set-TestKeys @($Back)
    Assert-Equal (Read-MenuConfirmationKey) 27 'Cancel a confirmation'
    Set-TestKeys @($Back)
    Assert-Equal (Wait-StatusViewAction) 'Exit' 'Return from status'
}
Set-TestKeys @(39,8)
Assert-Equal (Show-ListMenu 'Profiles' '' $Entries) $null 'Backspace exits directly on page two'
Test-GridPath @(39,8) @('Model','LlamaBinDirectory') 'Backspace exits directly from right column'
Write-Output 'PASS: absolute item numbers, contextual Left navigation and direct Backspace'
