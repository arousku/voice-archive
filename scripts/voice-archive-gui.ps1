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
    # Keep the script readable by Windows PowerShell 5.1 regardless of code page.
    $name = ([string][char]0x00C4) + ([char]0x00E4) + 'ni ' + ([char]0x010D) + 'erven'
    $legacy = Resolve-Checkout ('\\wsl$\Ubuntu-24.04\home\tester\' + $name + '\scripts')
    if ($legacy.Distro -ne 'Ubuntu-24.04' -or $legacy.Repo -cne "/home/tester/$name") { throw 'WSL share' }
    if ((Quote-Argument $legacy.Repo) -cne ('"/home/tester/' + $name + '"')) { throw 'Unicode path' }
    $rejected = $false
    try { $null = Resolve-Checkout 'C:\Voice Archive\scripts' } catch { $rejected = $true }
    if (-not $rejected) { throw 'Expected a WSL checkout' }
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
$form.ClientSize = [Drawing.Size]::new(1170, 580)
$form.MinimumSize = [Drawing.Size]::new(900, 460)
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
$split.Size = [Drawing.Size]::new(1050, 420)
$split.SplitterDistance = 675
$split.Panel1MinSize = 610
$split.Panel2MinSize = 230
$split.SplitterWidth = 8
$layout.Controls.Add($split, 0, 2)

$records = New-Object Windows.Forms.ListView
$records.Dock = 'Fill'
$records.View = 'Details'
$records.FullRowSelect = $true
$records.MultiSelect = $false
$records.HideSelection = $false
$records.ShowItemToolTips = $true
$records.AccessibleName = 'Recordings'
$itemColumns = @('Todo', 'Memo', 'Memory')
$columnNames = @('Suggested topics', 'Recorded time (candidate)') + $itemColumns + @('Items source')
[void]$records.Columns.Add($columnNames[0], 175)
[void]$records.Columns.Add($columnNames[1], 181)
foreach ($name in $itemColumns) {
    $width = if ($name -eq 'Memory') { 75 } else { 54 }
    [void]$records.Columns.Add($name, $width, 'Right')
}
[void]$records.Columns.Add($columnNames[-1], 134)
$records.Add_Resize({ $records.Columns[0].Width = [Math]::Max(94, $records.ClientSize.Width - 518) })

$tabs = New-Object Windows.Forms.TabControl
$tabs.Dock = 'Fill'
$recordingsTab = New-Object Windows.Forms.TabPage
$recordingsTab.Text = 'Recordings'
$linesTab = New-Object Windows.Forms.TabPage
$linesTab.Text = 'Summary lines'
$tabs.TabPages.AddRange(@($recordingsTab, $linesTab))
$split.Panel1.Controls.Add($tabs)

$library = New-Object Windows.Forms.TableLayoutPanel
$library.Dock = 'Fill'
$library.RowCount = 3
$library.ColumnCount = 1
[void]$library.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent', 100))
[void]$library.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 23))
[void]$library.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 34))
[void]$library.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent', 100))
$recordingsTab.Controls.Add($library)

$searchLabel = New-Object Windows.Forms.Label
$searchLabel.Text = 'Search &topics, dates, source or Record ID'
$searchLabel.AutoSize = $true
$library.Controls.Add($searchLabel, 0, 0)
$search = New-Object Windows.Forms.TextBox
$search.Dock = 'Fill'
$search.AccessibleName = 'Search topics, dates, source or Record ID'
$library.Controls.Add($search, 0, 1)
$library.Controls.Add($records, 0, 2)

$lines = New-Object Windows.Forms.ListView
$lines.Dock = 'Fill'
$lines.View = 'Details'
$lines.FullRowSelect = $true
$lines.MultiSelect = $false
$lines.HideSelection = $false
$lines.ShowItemToolTips = $true
$lines.AccessibleName = 'Summary lines'
$lineColumnNames = @('Summary line', 'Type', 'Recorded time (candidate)', 'Decision', 'Flags')
foreach ($column in @(@(240, 'Left'), @(70, 'Left'), @(181, 'Left'), @(80, 'Left'), @(110, 'Left'))) {
    [void]$lines.Columns.Add('', $column[0], $column[1])
}
$lines.Add_Resize({ $lines.Columns[0].Width = [Math]::Max(120, $lines.ClientSize.Width - 441) })

$linesPanel = New-Object Windows.Forms.TableLayoutPanel
$linesPanel.Dock = 'Fill'
$linesPanel.RowCount = 4
$linesPanel.ColumnCount = 1
[void]$linesPanel.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent', 100))
[void]$linesPanel.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 23))
[void]$linesPanel.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 34))
[void]$linesPanel.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 34))
[void]$linesPanel.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent', 100))
$linesTab.Controls.Add($linesPanel)

$lineSearchLabel = New-Object Windows.Forms.Label
$lineSearchLabel.Text = 'Search Summary lines, Spans, types or topics'
$lineSearchLabel.AutoSize = $true
$linesPanel.Controls.Add($lineSearchLabel, 0, 0)
$lineSearch = New-Object Windows.Forms.TextBox
$lineSearch.Dock = 'Fill'
$lineSearch.AccessibleName = 'Search Summary lines, Spans, types or topics'
$linesPanel.Controls.Add($lineSearch, 0, 1)
$lineFilters = New-Object Windows.Forms.FlowLayoutPanel
$lineFilters.Dock = 'Fill'
$lineFilters.WrapContents = $false
$linesPanel.Controls.Add($lineFilters, 0, 2)
$typeBoxes = @{}
foreach ($name in @('Todo', 'Memo', 'Memory', 'Show dismissed')) {
    $box = New-Object Windows.Forms.CheckBox
    $box.Text = $name
    $box.AutoSize = $true
    $box.Checked = $name -ne 'Show dismissed'
    $lineFilters.Controls.Add($box)
    $typeBoxes[$name] = $box
}
$linesPanel.Controls.Add($lines, 0, 3)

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
$script:libraryRows = @()
$script:sortColumn = 1
$script:sortDescending = $true
$script:buttons = @()
$script:recordButtons = @()
$script:cloudRerunButton = $null
$script:refreshing = $false
$script:lineRows = @()
$script:lineSortColumn = 2
$script:lineSortDescending = $true
$script:jumping = $false
$pilotStart = '2026-12-06'

function Add-Action($Panel, [string]$Label, [scriptblock]$Handler, [switch]$NeedsRecord, [switch]$CloudRerun) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $Label
    $button.AutoSize = $true
    $button.MinimumSize = [Drawing.Size]::new(0, 32)
    $button.Add_Click($Handler)
    $Panel.Controls.Add($button)
    $script:buttons += $button
    if ($NeedsRecord) { $script:recordButtons += $button }
    if ($CloudRerun) { $script:cloudRerunButton = $button }
}

function Selected-Row {
    if ($records.SelectedItems.Count -eq 1) { return $records.SelectedItems[0].Tag }
}

function Selected-LibraryId {
    $row = Selected-Row
    if ($row) { return [string]$row.id }
}

function Selected-Line {
    if ($lines.SelectedItems.Count -eq 1) { return $lines.SelectedItems[0].Tag }
}

function On-LinesTab { $tabs.SelectedTab -eq $linesTab }

function Selected-Id {
    if (On-LinesTab) {
        $line = Selected-Line
        if ($line) { return [string]$line.record_id }
        return
    }
    Selected-LibraryId
}

function Update-Actions {
    $idle = $null -eq $script:pending -and $script:archiveRoot
    $records.Enabled = $idle
    $search.Enabled = $idle
    $lines.Enabled = $idle
    $lineSearch.Enabled = $idle
    $lineFilters.Enabled = $idle
    foreach ($button in $script:buttons) { $button.Enabled = $idle }
    foreach ($button in $script:recordButtons) {
        $button.Enabled = $idle -and [bool](Selected-Id)
    }
    if ($script:cloudRerunButton) {
        $row = if (On-LinesTab) { $null } else { Selected-Row }
        $script:cloudRerunButton.Enabled = $idle -and $row -and -not $row.items_reviewed -and
            $row.items_source -in @('local', 'retry_cloud')
    }
}

function Start-Wsl([string]$Label, [string[]]$Command, [scriptblock]$Complete, [switch]$TrackItems) {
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
            Process = $process
            Output = if ($TrackItems) { $process.StandardOutput.ReadLineAsync() } else { $process.StandardOutput.ReadToEndAsync() }
            Errors = $process.StandardError.ReadToEndAsync(); Complete = $Complete; Label = $Label
            TrackItems = $TrackItems.IsPresent; Lines = [Text.StringBuilder]::new()
            Total = 0; Finished = 0
        }
        $status.Text = "$Label in progress..."
        Update-Actions
    } catch { $status.Text = $_.Exception.Message }
}

function Start-Va([string]$Label, [string[]]$Arguments, [scriptblock]$Complete, [switch]$TrackItems) {
    Start-Wsl $Label (@('./scripts/va') + $Arguments) $Complete -TrackItems:$TrackItems
}

function Read-ItemsProgress($Job) {
    while ($Job.Output -and $Job.Output.IsCompleted) {
        $line = $Job.Output.GetAwaiter().GetResult()
        if ($null -eq $line) {
            $Job.Output = $null
            return
        }
        [void]$Job.Lines.AppendLine($line)
        if ($line -match '^(\d+) Record\(s\), ') {
            $Job.Total = [int]$Matches[1]
        } elseif ($line -match '^rec-[a-f0-9]{16}  ') {
            $Job.Finished += 1
        }
        if ($Job.Total) { $status.Text = "Suggest Items: $($Job.Finished) of $($Job.Total) processed" }
        $Job.Output = $Job.Process.StandardOutput.ReadLineAsync()
    }
}

function Show-Result([string]$Output, [int]$ExitCode) {
    if ($Output.Trim()) { $detail.Text = $Output.TrimEnd() -replace '\r?\n', [Environment]::NewLine }
}

function Get-TopicText($Row) {
    ([string]$Row.gist -replace '\s+', ' ').Trim()
}

function Get-ItemsSourceText($Row) {
    if ($Row.items_reviewed -and $Row.items_source -in @('local', 'retry_cloud')) {
        return 'Local (reviewed)'
    }
    switch ($Row.items_source) {
        'cloud' { 'Cloud' }
        'local' { 'Local' }
        'local_only' { 'Local only' }
        'retry_cloud' { 'Local (retry cloud)' }
        'empty' { 'Empty transcript' }
        'unknown' { 'Unknown' }
        default { 'No run' }
    }
}

function Get-RecordedTicks($Row) {
    $stamp = [DateTimeOffset]::MinValue
    if ([DateTimeOffset]::TryParse([string]$Row.recorded_at_candidate, [Globalization.CultureInfo]::InvariantCulture,
                                   [Globalization.DateTimeStyles]::AssumeUniversal, [ref]$stamp)) {
        return $stamp.UtcTicks
    }
}

function Sort-LibraryRows {
    $recorded = @{ Expression = { Get-RecordedTicks $_ }; Descending = $true }
    $timeMissing = @{ Expression = { $null -eq (Get-RecordedTicks $_) }; Ascending = $true }
    $ties = @(
        @{ Expression = 'first_imported_at'; Descending = $true }
        'id'
    )
    $order = switch ($script:sortColumn) {
        0 {
            @{ Expression = { -not (Get-TopicText $_) }; Ascending = $true }
            @{ Expression = { Get-TopicText $_ }; Descending = $script:sortDescending }
            $timeMissing
            $recorded
        }
        1 {
            $timeMissing
            @{ Expression = $recorded.Expression; Descending = $script:sortDescending }
        }
        5 {
            @{ Expression = { Get-ItemsSourceText $_ }; Descending = $script:sortDescending }
            $timeMissing
            $recorded
        }
        default {
            $type = $itemColumns[$script:sortColumn - 2].ToLowerInvariant()
            @{ Expression = { [int]$_.item_counts.$type }; Descending = $script:sortDescending }
            $timeMissing
            $recorded
        }
    }
    $script:libraryRows = @($script:libraryRows | Sort-Object -Property ($order + $ties))
    for ($i = 0; $i -lt $columnNames.Count; $i++) {
        $header = $columnNames[$i]
        if ($i -eq $script:sortColumn) {
            $arrow = if ($script:sortDescending) { [char]0x2193 } else { [char]0x2191 }
            $header += " $arrow"
        }
        $records.Columns[$i].Text = $header
    }
}

function Get-DateText($Row) {
    $candidate = [string]$Row.recorded_at_candidate
    if ($candidate.Length -ge 16 -and $null -ne (Get-RecordedTicks $Row)) {
        return $candidate.Substring(0, 16).Replace('T', ' ')
    }
}

function Show-LibraryRows([switch]$SearchChanged) {
    $selected = Selected-LibraryId
    $query = $search.Text.Trim()
    $script:refreshing = $true
    $records.BeginUpdate()
    try {
        $records.Items.Clear()
        foreach ($row in $script:libraryRows) {
            $date = Get-DateText $row
            if (-not $date) { $date = 'Unknown' }
            $gist = Get-TopicText $row
            $itemsSource = Get-ItemsSourceText $row
            $text = "$gist $date $itemsSource $($row.id)"
            if ($text.IndexOf($query, [StringComparison]::OrdinalIgnoreCase) -lt 0) { continue }
            $topics = if ($gist) { $gist } else { 'No topics saved' }
            $item = [Windows.Forms.ListViewItem]::new($topics)
            $item.Tag = $row
            $item.ToolTipText = "$topics`r`n$($row.id)"
            [void]$item.SubItems.Add($date)
            foreach ($name in $itemColumns) { [void]$item.SubItems.Add([string]$row.item_counts.($name.ToLowerInvariant())) }
            [void]$item.SubItems.Add($itemsSource)
            [void]$records.Items.Add($item)
            if ($row.id -eq $selected) { $item.Selected = $true }
        }
    } finally {
        $records.EndUpdate()
        $script:refreshing = $false
    }
    if (On-LinesTab) { Update-Actions; return }
    $status.Text = if ($query) { "$($records.Items.Count) matching recordings" } else { "$($records.Items.Count) recordings" }
    if ($script:libraryRows.Count -eq 0) {
        $detail.Text = 'Import a folder to add your first recordings.'
    } elseif ($query -and $records.Items.Count -eq 0) {
        $detail.Text = 'No recordings match. Try another search or clear the search box.'
    } elseif (($SearchChanged -or $selected) -and -not (Selected-LibraryId)) {
        $detail.Text = 'Select a recording to see its Transcription and Items.'
    }
    Update-Actions
}

function Get-TypeText([string]$Type) {
    if ($Type) { return $Type.Substring(0, 1).ToUpperInvariant() + $Type.Substring(1) }
}

function Get-LineText($Line) {
    if ($null -ne $Line.summary) { return ([string]$Line.summary -replace '\s+', ' ').Trim() }
    '"' + (([string]$Line.span -replace '\s+', ' ').Trim()) + '"'
}

function Get-FlagText($Line) { (@($Line.flags) | Where-Object { $_ }) -join ', ' }

function Format-Seconds($Value) {
    if ($null -eq $Value) { return '?' }
    $whole = [int][Math]::Floor([double]$Value)
    '{0}:{1:00}' -f [int][Math]::Floor($whole / 60), ($whole % 60)
}

function Sort-LineRows {
    $timeMissing = @{ Expression = { $null -eq (Get-RecordedTicks $_) }; Ascending = $true }
    $recorded = @{ Expression = { Get-RecordedTicks $_ }; Descending = $true }
    $ties = @('record_id', 'order')
    $direction = $script:lineSortDescending
    $order = switch ($script:lineSortColumn) {
        0 { @{ Expression = { Get-LineText $_ }; Descending = $direction }; $timeMissing; $recorded }
        1 { @{ Expression = 'type'; Descending = $direction }; $timeMissing; $recorded }
        2 { $timeMissing; @{ Expression = $recorded.Expression; Descending = $direction } }
        3 { @{ Expression = 'decision'; Descending = $direction }; $timeMissing; $recorded }
        default { @{ Expression = { Get-FlagText $_ }; Descending = $direction }; $timeMissing; $recorded }
    }
    $script:lineRows = @($script:lineRows | Sort-Object -Property ($order + $ties))
    for ($i = 0; $i -lt $lineColumnNames.Count; $i++) {
        $header = $lineColumnNames[$i]
        if ($i -eq $script:lineSortColumn) {
            $arrow = if ($script:lineSortDescending) { [char]0x2193 } else { [char]0x2191 }
            $header += " $arrow"
        }
        $lines.Columns[$i].Text = $header
    }
}

function Show-LineDetail {
    $line = Selected-Line
    if (-not $line) {
        $detail.Text = 'Select a Summary line to see its Span and source recording.'
        return
    }
    $date = Get-DateText $line
    $text = @(
        if ($null -ne $line.summary) { "Summary line: $(Get-LineText $line)" } else { 'Summary line: none (dropped); the Span is shown' }
        "Type: $(Get-TypeText $line.type)"
        "Decision: $($line.decision)"
    )
    if ($null -ne $line.model_summary) { $text += "Model's line: $($line.model_summary)" }
    $flags = Get-FlagText $line
    if ($flags) { $text += "Flags: $flags" }
    $text += ''
    $text += "Span: `"$($line.span)`""
    $text += "Span at $(Format-Seconds $line.start)-$(Format-Seconds $line.end) (Play audio opens the whole clip)"
    $text += ''
    $text += "Recorded time (candidate): $(if ($date) { $date } else { 'Unknown' })"
    if ($line.topics) { $text += "Suggested topics: $(([string]$line.topics -replace '\s+', ' ').Trim())" }
    $text += "Record: $($line.record_id)  Item: $($line.item_id)"
    $detail.Text = $text -join [Environment]::NewLine
}

function Show-LineRows([switch]$FilterChanged) {
    $selected = Selected-Line
    $selectedKey = if ($selected) { "$($selected.record_id)/$($selected.item_id)" }
    $query = $lineSearch.Text.Trim()
    $script:refreshing = $true
    $lines.BeginUpdate()
    try {
        $lines.Items.Clear()
        foreach ($row in $script:lineRows) {
            $type = Get-TypeText $row.type
            if ($typeBoxes.ContainsKey($type) -and -not $typeBoxes[$type].Checked) { continue }
            if ($row.decision -eq 'dismissed' -and -not $typeBoxes['Show dismissed'].Checked) { continue }
            $text = "$($row.summary) $($row.span) $type $($row.topics)"
            if ($text.IndexOf($query, [StringComparison]::OrdinalIgnoreCase) -lt 0) { continue }
            $lineText = Get-LineText $row
            $item = [Windows.Forms.ListViewItem]::new($lineText)
            $item.Tag = $row
            $item.ToolTipText = $lineText
            $date = Get-DateText $row
            [void]$item.SubItems.Add($type)
            [void]$item.SubItems.Add($(if ($date) { $date } else { 'Unknown' }))
            [void]$item.SubItems.Add([string]$row.decision)
            [void]$item.SubItems.Add((Get-FlagText $row))
            [void]$lines.Items.Add($item)
            if ("$($row.record_id)/$($row.item_id)" -eq $selectedKey) { $item.Selected = $true }
        }
    } finally {
        $lines.EndUpdate()
        $script:refreshing = $false
    }
    if (-not (On-LinesTab)) {
        $query = $search.Text.Trim()
        $status.Text = if ($query) { "$($records.Items.Count) matching recordings" } else { "$($records.Items.Count) recordings" }
        Update-Actions
        return
    }
    $status.Text = "$($lines.Items.Count) Summary lines shown of $($script:lineRows.Count)"
    if ($script:lineRows.Count -eq 0) {
        $detail.Text = 'No Summary lines yet. Use Suggest Items first.'
    } elseif ($lines.Items.Count -eq 0) {
        $detail.Text = 'No Summary lines match. Change the search or the filters.'
    } elseif ($FilterChanged -or $selectedKey) {
        Show-LineDetail
    }
    Update-Actions
}

function Refresh-Lines {
    Start-Va 'Load Summary lines' @('list', '--lines') {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        $rows = ConvertFrom-Json -InputObject $output
        $index = 0
        $script:lineRows = @(foreach ($row in $rows) {
            $row | Add-Member -NotePropertyName order -NotePropertyValue $index
            $index += 1
            $row
        })
        Sort-LineRows
        Show-LineRows
    }
}

function Refresh-Records {
    Start-Va 'Load recordings' @('list', '--library') {
        param($output, $code)
        if ($code -ne 0) { Show-Result $output $code; return }
        $script:libraryRows = ConvertFrom-Json -InputObject $output
        Sort-LibraryRows
        Show-LibraryRows
        Refresh-Lines
    }
}

function Show-SourceRecording {
    $line = Selected-Line
    if (-not $line) { return }
    $id = [string]$line.record_id
    # Switch tabs without the tab handler loading the old selection; then select to load this one.
    $script:jumping = $true
    try { $tabs.SelectedTab = $recordingsTab }
    finally { $script:jumping = $false }
    if ($search.Text) { $search.Text = '' }
    $records.SelectedItems.Clear()
    foreach ($item in $records.Items) {
        if ($item.Tag.id -eq $id) {
            $item.Selected = $true
            $item.EnsureVisible()
            [void]$records.Focus()
            return
        }
    }
    $status.Text = "Recording $id is not in the list. Use Refresh list."
}

function Show-ResultAndRefresh([string]$Output, [int]$ExitCode) {
    Show-Result $Output $ExitCode
    if ($ExitCode -eq 0) { Refresh-Records }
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
        Start-Va 'Import recordings' @('import', $output.Trim(), '--device', 'kodak-vrc550') ${function:Show-ResultAndRefresh}
    }
}
Add-Action $toolbar 'Transcribe pending' {
    Start-Va 'Transcribe pending' @('transcribe', '--pending') ${function:Show-ResultAndRefresh}
}
Add-Action $toolbar 'Suggest Items...' {
    $prompt = 'Process all pending recordings outside the reserved holdout? If cloud is enabled, eligible machine Transcriptions go to Privatemode. If the Todo pass is also on, they may also go to the model glm-5.3 there, to find more Todos.'
    if ([Windows.Forms.MessageBox]::Show($form, $prompt, 'Suggest Items', 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Start-Va 'Suggest Items' @('items', '--pending', '--keep-unread-before', $pilotStart) ${function:Show-ResultAndRefresh} -TrackItems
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
Add-Action $actions 'Show recording' { if (On-LinesTab) { Show-SourceRecording } else { Show-Selection } } -NeedsRecord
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
Add-Action $actions 'Rerun in cloud...' {
    $id = Selected-Id
    if (-not $id -or -not $script:cloudRerunButton.Enabled) { return }
    $prompt = "Send the machine Transcription for $id and any matching Name list entries to Privatemode? If the Todo pass is on and still due for this recording, they also go to the model glm-5.3 there. A successful run replaces its local Items and gist."
    if ([Windows.Forms.MessageBox]::Show($form, $prompt, 'Rerun in cloud', 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Start-Va 'Rerun in cloud' @('items', '--again', '--cloud-only', $id) ${function:Show-ResultAndRefresh}
    }
} -CloudRerun
$records.Add_SelectedIndexChanged({
    Update-Actions
    if ($null -eq $script:pending -and -not $script:refreshing) { Show-Selection }
})
$records.Add_DoubleClick({ Play-Selection })
$records.Add_ColumnClick({
    param($sender, $event)
    if ($null -ne $script:pending) { return }
    if ($script:sortColumn -eq $event.Column) {
        $script:sortDescending = -not $script:sortDescending
    } else {
        $script:sortDescending = $event.Column -notin @(0, 5)
    }
    $script:sortColumn = $event.Column
    Sort-LibraryRows
    Show-LibraryRows
})
$search.Add_TextChanged({
    if ($null -eq $script:pending -and $script:archiveRoot) { Show-LibraryRows -SearchChanged }
})
$lines.Add_SelectedIndexChanged({
    if ($script:refreshing) { return }
    Update-Actions
    Show-LineDetail
})
$lines.Add_DoubleClick({ Play-Selection })
$lines.Add_ColumnClick({
    param($sender, $event)
    if ($null -ne $script:pending) { return }
    if ($script:lineSortColumn -eq $event.Column) {
        $script:lineSortDescending = -not $script:lineSortDescending
    } else {
        $script:lineSortDescending = $event.Column -eq 2
    }
    $script:lineSortColumn = $event.Column
    Sort-LineRows
    Show-LineRows
})
$lineSearch.Add_TextChanged({
    if ($null -eq $script:pending -and $script:archiveRoot) { Show-LineRows -FilterChanged }
})
foreach ($box in $typeBoxes.Values) {
    $box.Add_CheckedChanged({
        if ($null -eq $script:pending -and $script:archiveRoot) { Show-LineRows -FilterChanged }
    })
}
$tabs.Add_SelectedIndexChanged({
    if ($script:jumping) { Update-Actions; return }
    if (On-LinesTab) {
        Show-LineRows
        if (-not (Selected-Line) -and $script:lineRows.Count -gt 0 -and $lines.Items.Count -gt 0) { Show-LineDetail }
    } else {
        $status.Text = if ($search.Text.Trim()) { "$($records.Items.Count) matching recordings" } else { "$($records.Items.Count) recordings" }
        if (Selected-LibraryId) { Show-Selection } else { $detail.Text = 'Select a recording to see its Transcription and Items.' }
    }
    Update-Actions
})

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 120
$timer.Add_Tick({
    $job = $script:pending
    if ($null -eq $job) { return }
    if ($job.TrackItems) {
        try { Read-ItemsProgress $job }
        catch {
            $job.Output = $null
            [void]$job.Lines.AppendLine('Could not read live progress.')
        }
        if ($job.Output) { return }
    } elseif (-not $job.Output.IsCompleted) { return }
    if (-not $job.Process.HasExited -or -not $job.Errors.IsCompleted) { return }
    $script:pending = $null
    try {
        $code = $job.Process.ExitCode
        $output = if ($job.TrackItems) { $job.Lines.ToString() } else { $job.Output.GetAwaiter().GetResult() }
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
