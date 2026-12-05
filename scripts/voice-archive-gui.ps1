param([switch]$SelfTest)
$ErrorActionPreference = 'Stop'

function Quote-Argument([string]$Value) {
    if ($Value -and $Value -notmatch '[\s"]') { return $Value }
    # Double backslashes before quotes and at the end of a quoted Windows argument.
    '"' + (($Value -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
}

function Resolve-Checkout([string]$Folder) {
    if ($Folder -notmatch '^\\\\(?:wsl\$|wsl\.localhost)\\([^\\]+)(\\.+)\\scripts$') {
        throw 'Open Voice Archive.cmd from the WSL checkout in File Explorer.'
    }
    @{ Distro = $Matches[1]; Repo = $Matches[2].Replace('\', '/') }
}

if ($SelfTest) {
    $location = Resolve-Checkout '\\wsl.localhost\Ubuntu\home\tester\Voice Archive\scripts'
    if ($location.Distro -ne 'Ubuntu' -or $location.Repo -ne '/home/tester/Voice Archive') { throw 'Checkout path' }
    if ((Quote-Argument '--distribution') -ne '--distribution') { throw 'WSL switch quoting' }
    if ((Quote-Argument 'C:\my clips\') -ne '"C:\my clips\\"') { throw 'Folder quoting' }
    if ((Quote-Argument 'a"b') -ne '"a\"b"') { throw 'Quote escaping' }
    Write-Output 'Launcher path and quoting checks passed.'
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()

try { $checkout = Resolve-Checkout $PSScriptRoot }
catch {
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Voice Archive')
    exit 1
}

$form = New-Object Windows.Forms.Form
$form.Text = 'Voice Archive'
$form.ClientSize = [Drawing.Size]::new(970, 580)
$form.MinimumSize = [Drawing.Size]::new(725, 460)
$form.StartPosition = 'CenterScreen'
$form.Font = [Drawing.Font]::new('Segoe UI', 10)
$form.AutoScaleMode = 'Dpi'

$layout = New-Object Windows.Forms.TableLayoutPanel
$layout.Dock = 'Fill'
$layout.Padding = [Windows.Forms.Padding]::new(14)
$layout.RowCount = 4
$layout.ColumnCount = 1
[void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent', 100))
foreach ($height in @(44, 44)) {
    [void]$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', $height))
}
[void]$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent', 100))
[void]$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 34))
$form.Controls.Add($layout)

$toolbar = New-Object Windows.Forms.FlowLayoutPanel
$toolbar.Dock = 'Fill'
$toolbar.WrapContents = $false
$actions = New-Object Windows.Forms.FlowLayoutPanel
$actions.Dock = 'Fill'
$actions.WrapContents = $false
$layout.Controls.Add($toolbar, 0, 0)
$layout.Controls.Add($actions, 0, 1)

$split = New-Object Windows.Forms.SplitContainer
$split.Dock = 'Fill'
$split.Size = [Drawing.Size]::new(920, 420)
$split.SplitterDistance = 350
$split.SplitterWidth = 8
$layout.Controls.Add($split, 0, 2)

$records = New-Object Windows.Forms.ListView
$records.Dock = 'Fill'
$records.View = 'Details'
$records.FullRowSelect = $true
$records.MultiSelect = $false
$records.HideSelection = $false
$records.AccessibleName = 'Recordings'
[void]$records.Columns.Add('Recorded time (candidate)', 180)
[void]$records.Columns.Add('Record ID', 155)
$split.Panel1.Controls.Add($records)

$detail = New-Object Windows.Forms.TextBox
$detail.Multiline = $true
$detail.ReadOnly = $true
$detail.ScrollBars = 'Vertical'
$detail.Dock = 'Fill'
$detail.AccessibleName = 'Recording details and command output'
$detail.Text = 'Select a recording to see its Transcription and Items.'
$split.Panel2.Controls.Add($detail)

$status = New-Object Windows.Forms.Label
$status.Dock = 'Fill'
$status.TextAlign = 'MiddleLeft'
$status.AutoEllipsis = $true
$layout.Controls.Add($status, 0, 3)

$script:pending = $null
$script:archiveRoot = ''
$script:buttons = @()
$script:recordButtons = @()
$script:refreshing = $false

function Add-Action($Panel, [string]$Label, [scriptblock]$Handler, [switch]$NeedsRecord) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $Label
    $button.AutoSize = $true
    $button.MinimumSize = [Drawing.Size]::new(0, 32)
    $button.Add_Click($Handler)
    $Panel.Controls.Add($button)
    $script:buttons += $button
    if ($NeedsRecord) { $script:recordButtons += $button }
}

function Selected-Id {
    if ($records.SelectedItems.Count -eq 1) { return [string]$records.SelectedItems[0].Tag }
}

function Update-Actions {
    $idle = $null -eq $script:pending -and $script:archiveRoot
    $records.Enabled = $idle
    foreach ($button in $script:buttons) { $button.Enabled = $idle }
    foreach ($button in $script:recordButtons) {
        $button.Enabled = $idle -and $records.SelectedItems.Count -eq 1
    }
}

function Start-Wsl([string]$Label, [string[]]$Command, [scriptblock]$Complete) {
    if ($null -ne $script:pending) { return }
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = [IO.Path]::Combine($env:SystemRoot, 'System32', 'wsl.exe')
    $arguments = @('--distribution', $checkout.Distro, '--cd', $checkout.Repo, '--exec') + $Command
    $info.Arguments = ($arguments | ForEach-Object { Quote-Argument $_ }) -join ' '
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    $info.StandardErrorEncoding = [Text.Encoding]::UTF8
    try {
        $process = [Diagnostics.Process]::Start($info)
        $script:pending = @{
            Process = $process; Output = $process.StandardOutput.ReadToEndAsync()
            Errors = $process.StandardError.ReadToEndAsync(); Complete = $Complete; Label = $Label
        }
        $status.Text = "$Label in progress..."
        Update-Actions
    } catch { $status.Text = $_.Exception.Message }
}

function Start-Va([string]$Label, [string[]]$Arguments, [scriptblock]$Complete) {
    Start-Wsl $Label (@('./scripts/va') + $Arguments) $Complete
}

function Show-Result([string]$Output, [int]$ExitCode) {
    if ($Output.Trim()) { $detail.Text = $Output.TrimEnd() -replace '\r?\n', [Environment]::NewLine }
}

function Refresh-Records {
    Start-Va 'Load recordings' @('list', '--json') {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        $selected = Selected-Id
        $rows = ConvertFrom-Json -InputObject $output
        $script:refreshing = $true
        $records.BeginUpdate()
        try {
            $records.Items.Clear()
            foreach ($row in ($rows | Sort-Object recorded_at_candidate, first_imported_at -Descending)) {
                $date = if ($row.recorded_at_candidate) {
                    ([string]$row.recorded_at_candidate).Substring(0, 16).Replace('T', ' ')
                } else { 'Unknown' }
                $item = [Windows.Forms.ListViewItem]::new($date)
                $item.Tag = $row.id
                [void]$item.SubItems.Add($row.id)
                [void]$records.Items.Add($item)
                if ($row.id -eq $selected) { $item.Selected = $true }
            }
        } finally {
            $records.EndUpdate()
            $script:refreshing = $false
        }
        $status.Text = "$($records.Items.Count) recordings"
        if ($records.Items.Count -eq 0) { $detail.Text = 'Import a folder to add your first recordings.' }
    }
}

function Show-Selection {
    $id = Selected-Id
    if (-not $id -or $script:refreshing) { return }
    Start-Va 'Load recording' @('show', $id) {
        param($output, $code)
        Show-Result $output $code
    }
}

function Open-LinuxFile([string]$Path) {
    if (-not $Path.StartsWith('/')) { throw 'Voice Archive did not return an absolute file path.' }
    $share = '\\wsl.localhost\' + $checkout.Distro
    Start-Process -FilePath ($share + $Path.Replace('/', '\'))
}

function Play-Selection {
    $id = Selected-Id
    if (-not $id) { return }
    Start-Va 'Open audio' @('path', $id) {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        $line = ($output.Trim() -split '\s+', 2)[1]
        Open-LinuxFile $line
    }
}

Add-Action $toolbar 'Import folder...' {
    $picker = New-Object Windows.Forms.FolderBrowserDialog
    $picker.Description = 'Choose the folder with the recordings to copy.'
    $picker.ShowNewFolderButton = $false
    try {
        if ($picker.ShowDialog($form) -ne 'OK') { return }
        $folder = $picker.SelectedPath
    } finally { $picker.Dispose() }
    Start-Wsl 'Open import folder' @('wslpath', '-a', '-u', $folder) {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        Start-Va 'Import recordings' @('import', $output.Trim(), '--device', 'kodak-vrc550') {
            param($summary, $result)
            Show-Result $summary $result
            if ($result -eq 0) { Refresh-Records }
        }
    }
}
Add-Action $toolbar 'Transcribe pending' { Start-Va 'Transcribe pending' @('transcribe', '--pending') ${function:Show-Result} }
Add-Action $toolbar 'Suggest Items...' {
    $prompt = 'If cloud is enabled in items.toml, this sends eligible machine Transcriptions to Privatemode. Continue with up to 3 pending Records?'
    if ([Windows.Forms.MessageBox]::Show($form, $prompt, 'Suggest Items', 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Start-Va 'Suggest Items' @('items', '--pending', '--limit', '3') ${function:Show-Result}
    }
}
Add-Action $toolbar 'Back up...' {
    $prompt = "Back up $($script:archiveRoot) to the configured encrypted restic repository?"
    if ([Windows.Forms.MessageBox]::Show($form, $prompt, 'Back up', 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Start-Va 'Back up' @('backup') ${function:Show-Result}
    }
}
Add-Action $toolbar 'Test restore...' {
    $prompt = "Verify a temporary restore of the latest Snapshot for $($script:archiveRoot)?"
    if ([Windows.Forms.MessageBox]::Show($form, $prompt, 'Test restore', 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Start-Va 'Test restore' @('restore-test') ${function:Show-Result}
    }
}
Add-Action $actions 'Refresh list' { Refresh-Records }
Add-Action $actions 'Show recording' { Show-Selection } -NeedsRecord
Add-Action $actions 'Play audio' { Play-Selection } -NeedsRecord
Add-Action $actions 'Open reading page' {
    $id = Selected-Id
    if (-not $id) { return }
    Start-Va 'Build reading page' @('reading', $id) {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        if ($output -match '(?m)^\d+ page\(s\) written; open (/.+/index\.html)\r?$') {
            Open-LinuxFile $Matches[1].Trim()
        } else { Show-Result $output $code }
    }
} -NeedsRecord
$records.Add_SelectedIndexChanged({
    Update-Actions
    if ($null -eq $script:pending -and -not $script:refreshing) { Show-Selection }
})
$records.Add_DoubleClick({ Play-Selection })

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 120
$timer.Add_Tick({
    $job = $script:pending
    if ($null -eq $job -or -not $job.Process.HasExited -or
        -not $job.Output.IsCompleted -or -not $job.Errors.IsCompleted) { return }
    $script:pending = $null
    try {
        $code = $job.Process.ExitCode
        $output = $job.Output.GetAwaiter().GetResult()
        $errors = $job.Errors.GetAwaiter().GetResult()
        if ($code -ne 0 -and $errors.Trim()) { $output += [Environment]::NewLine + $errors }
        $status.Text = if ($code -eq 0) { "$($job.Label) complete" } else { "$($job.Label) failed (exit $code)" }
        & $job.Complete $output $code
    } catch {
        $status.Text = 'Voice Archive could not complete the action.'
        $detail.Text = $_.Exception.Message
    } finally {
        $job.Process.Dispose()
        Update-Actions
    }
})
$form.Add_FormClosing({
    param($sender, $event)
    if ($null -ne $script:pending) {
        $event.Cancel = $true
        $status.Text = 'Wait for the current action to finish before closing.'
    }
})
$form.Add_Shown({
    Start-Va 'Find Archive' @('help') {
        param($output, $code)
        if ($code -ne 0 -or $output -notmatch '(?m)^Archive root: (/.+)$') {
            $status.Text = 'Could not find the Archive. Check the WSL setup and reopen Voice Archive.'
            Show-Result $output $code
            return
        }
        $script:archiveRoot = $Matches[1].Trim()
        $form.Text = "Voice Archive - $($script:archiveRoot)"
        Refresh-Records
    }
})
Update-Actions
$timer.Start()
try { [void]$form.ShowDialog() }
finally { $timer.Dispose(); $form.Dispose() }
