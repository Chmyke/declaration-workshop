# Fails when an interface drifts from the house style (Methode/modules/style-maison.md).
# Rules: literal-color, literal-duration, literal-curve (only the token file may hold them),
# transition-all, animated-layout (width, height, offsets, margin, padding, box-shadow animated),
# banned-effect (scanlines, flicker, CRT, screen sweep), no-reduced-motion (an infinite loop
# without a reduced-motion branch), missing-states (a clickable selector without :hover,
# :active and :focus-visible), violet (in the token file), and in strict mode low-contrast
# (text tokens under 4.5 on surface tokens) and tiny-text (literal font size under 11px).
# Mode strict: tool, dashboard, game. Mode ambient: a screen one looks at (contrast and size relaxed).
# Comments are ignored. A line meant as an exception carries the comment marker interface-ok.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File check-interface.ps1 [-Root dir]
#        [-TokensName maison.css] [-Mode strict|ambient] [-Exclude regex,...]
# Canonical copy: Methode/modeles/interface/check-interface.ps1. Keep this file pure ASCII.
param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [string]$TokensName = 'maison.css',
    [ValidateSet('strict', 'ambient')][string]$Mode = 'strict',
    [string[]]$Exclude = @()
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

$cssExt = @('.css', '.scss')
$jsExt = @('.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx')
$htmlExt = @('.html', '.htm', '.vue', '.svelte')
$skipDirs = '(^|/)(\.[^/]+|node_modules|dist|target|vendor|docs|tests?|examples|planches|[^/]*_ref)/'
$testFile = '([._](test|spec)\.[^/]+|(^|/)test_[^/]+)$'
$allowMarker = 'interface-ok'

# A hex colour in CSS: inside a property value (not a selector id), never in url(#id).
$hexValue = '#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![\w-])'
$hexCss = "(?i)(^|[;{\s])[\w-]+\s*:[^;{]*?(?<=[\s:(,])(?<!url\()$hexValue"
$funcColor = '(?i)(?<![\w-])(rgba?|hsla?|oklch|oklab|lab|lch|hwb)\(\s*[\d.]'
# In JS a 6 or 8 digit hex string is a colour; a 3 digit one only next to a colour word.
$hexJs = '[''"`]#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6})[''"`]'
$hexJsShort = '[''"`]#[0-9a-fA-F]{3}[''"`]'
$colourWord = '(?i)(fill|stroke|colou?r|style|background|shadow|addColorStop)'
$funcJs = '(?i)[''"`]\s*(rgba?|hsla?|oklch)\(\s*[\d.]'
$durDecl = '(?i)\b(transition|animation)(-duration|-delay)?\s*:[^;]*?(?<![\w.-])\d*\.?\d+m?s\b'
$curve = '(?i)cubic-bezier\(\s*[\d.-]'
$transAll = '(?i)\btransition(-property)?\s*:\s*all\b'
$layoutProps = '((max-|min-)?(width|height)|top|left|right|bottom|inset|margin[\w-]*|padding[\w-]*|box-shadow)'
$transLayout = "(?i)\btransition(-property)?\s*:[^;]*(?<![\w-])$layoutProps(?![\w-])"
$kfLayout = "(?i)(?<![\w-])$layoutProps\s*:"
# The same from JS: el.style.transition = 'width ...', el.animate([{ height: ... }]).
$jsLayoutProps = '((max|min)?(width|height|Width|Height)|top|left|right|bottom|inset|margin\w*|padding\w*|boxShadow)'
$jsTransLayout = "(?i)\.transition(Property)?\s*=\s*[^;]*(?<![\w-])(all|$layoutProps)(?![\w-])"
$jsAnimLayout = "\.animate\(\s*\[[^\]]*(?<![\w-])$jsLayoutProps\s*:"
$bannedName = '(?i)(scan-?lines?|flicker|crt|sweep)'
$bannedSel = "(?i)\.[\w-]*$bannedName[\w-]*"
$bannedAnim = "(?i)\banimation(-name)?\s*:[^;]*$bannedName"
# Horizontal stripes: to top/bottom, 0/180/360deg, or no direction at all (the default is to bottom).
$stripes = '(?i)repeating-linear-gradient\(\s*(to\s+(top|bottom)\b|(0|180|360)deg\b|(?!to\s|[-+]?[\d.]+(deg|turn|rad|grad)\b))'
$fontPx = '(?i)\bfont(-size)?\s*:[^;]*?(?<![\w.-])(\d*\.?\d+)px'

# Index of the first $token outside any string literal of $line, or -1.
function Find-Outside([string]$line, [string]$token) {
    $open = [char]0
    for ($i = 0; $i -lt $line.Length; $i++) {
        $c = $line[$i]
        if ($open -ne [char]0) {
            if ($c -eq '\') { $i++ } elseif ($c -eq $open) { $open = [char]0 }
            continue
        }
        if ('"''`'.IndexOf($c) -ge 0) { $open = $c; continue }
        if ([string]::CompareOrdinal($line, $i, $token, 0, $token.Length) -eq 0) {
            if ($token -eq '//' -and $i -gt 0 -and $line[$i - 1] -eq ':') { continue }
            # An escaped slash belongs to a regex literal (/\/*x/), not to a comment.
            if ($i -gt 0 -and $line[$i - 1] -eq '\') { continue }
            return $i
        }
    }
    return -1
}

# Markup split into three views of the same length and line count: the CSS of its <style>
# blocks, the JS of its <script> blocks, and the rest without HTML comments.
function Split-Markup([string]$text) {
    $blank = [regex]::Replace($text, '[^\n]', ' ')
    $noComments = [regex]::Replace($text, '(?s)<!--.*?-->', { param($m) [regex]::Replace($m.Value, '[^\n]', ' ') })
    $css = $blank.ToCharArray(); $js = $blank.ToCharArray(); $rest = $noComments.ToCharArray()
    foreach ($pair in @(@('style', $css), @('script', $js))) {
        foreach ($m in [regex]::Matches($noComments, "(?is)<$($pair[0])(\s[^>]*)?>(.*?)(</$($pair[0])>|\z)")) {
            $g = $m.Groups[2]
            $noComments.CopyTo($g.Index, $pair[1], $g.Index, $g.Length)
            for ($k = $g.Index; $k -lt $g.Index + $g.Length; $k++) { if ($rest[$k] -ne "`n") { $rest[$k] = ' ' } }
        }
    }
    return @{ css = (New-Object string (, $css)); js = (New-Object string (, $js)); markup = (New-Object string (, $rest)) }
}

# Lines of $text with comments blanked; line count is kept. CSS: /* */ only; JS: also //.
function Get-Visible([string]$text, [bool]$js, [bool]$markup = $false) {
    $out = New-Object System.Collections.Generic.List[string]
    $inBlock = $null
    foreach ($line in ($text -split "`n")) {
        $visible = ''
        $rest = $line.TrimEnd("`r")
        while ($rest.Length -gt 0) {
            if ($inBlock) {
                $end = $rest.IndexOf($inBlock)
                if ($end -lt 0) { $rest = ''; break }
                $rest = $rest.Substring($end + $inBlock.Length); $inBlock = $null; continue
            }
            $openC = Find-Outside $rest '/*'
            $openM = if ($markup) { $rest.IndexOf('<!--') } else { -1 }
            $at = if ($js) { Find-Outside $rest '//' } else { -1 }
            $first = @($openC, $openM, $at) | Where-Object { $_ -ge 0 } | Measure-Object -Minimum
            if ($first.Count -eq 0) { $visible += $rest; break }
            $cut = [int]$first.Minimum
            $visible += $rest.Substring(0, $cut)
            if ($cut -eq $at) { break }
            if ($cut -eq $openC) { $rest = $rest.Substring($cut + 2); $inBlock = '*/' }
            else { $rest = $rest.Substring($cut + 4); $inBlock = '-->' }
        }
        $out.Add($visible)
    }
    return , $out
}

function Get-Luminance([string]$hex) {
    $h = $hex.TrimStart('#')
    $sum = 0.0; $weights = @(0.2126, 0.7152, 0.0722)
    for ($k = 0; $k -lt 3; $k++) {
        $c = [Convert]::ToInt32($h.Substring($k * 2, 2), 16) / 255.0
        $lin = if ($c -le 0.03928) { $c / 12.92 } else { [Math]::Pow(($c + 0.055) / 1.055, 2.4) }
        $sum += $weights[$k] * $lin
    }
    return $sum
}

function Test-Violet([string]$hex) {
    $h = $hex.TrimStart('#')
    if ($h.Length -ne 6) { return $false }
    $r = [Convert]::ToInt32($h.Substring(0, 2), 16) / 255.0
    $g = [Convert]::ToInt32($h.Substring(2, 2), 16) / 255.0
    $b = [Convert]::ToInt32($h.Substring(4, 2), 16) / 255.0
    $max = [Math]::Max($r, [Math]::Max($g, $b)); $min = [Math]::Min($r, [Math]::Min($g, $b)); $d = $max - $min
    $l = ($max + $min) / 2
    if ($d -lt 0.0001) { return $false }
    $s = $d / (1 - [Math]::Abs(2 * $l - 1))
    $hue = if ($max -eq $r) { 60 * ((($g - $b) / $d) % 6) } elseif ($max -eq $g) { 60 * (($b - $r) / $d + 2) } else { 60 * (($r - $g) / $d + 4) }
    if ($hue -lt 0) { $hue += 360 }
    return ($hue -ge 255 -and $hue -le 320 -and $s -ge 0.25 -and $l -ge 0.2 -and $l -le 0.9)
}

$hits = New-Object System.Collections.Generic.List[string]
function Add-Hit([string]$file, [int]$n, [string]$rule, [string]$line) {
    $hits.Add(('{0}:{1}: {2}: {3}' -f $file, $n, $rule, $line.Trim()))
}

# CSS rules on one CSS-context fragment.
function Test-Css([string]$file, [int]$n, [string]$frag, [string]$line, [bool]$tokens) {
    $decl = if ($frag.Contains('{')) { $frag.Substring($frag.LastIndexOf('{') + 1) } else { $frag }
    # The token file may hold literals in its custom properties only; its recipes use the tokens.
    if (-not ($tokens -and $decl -match '^\s*--[\w-]+\s*:')) {
        if ($decl -match $hexCss -or $decl -match $funcColor) { Add-Hit $file $n 'literal-color' $line }
        if ($frag -match $durDecl) { Add-Hit $file $n 'literal-duration' $line }
        if ($frag -match $curve) { Add-Hit $file $n 'literal-curve' $line }
    }
    if ($frag -match $transAll) { Add-Hit $file $n 'transition-all' $line }
    elseif ($frag -match $transLayout) { Add-Hit $file $n 'animated-layout' $line }
    if ($frag -match $bannedSel -or $frag -match $bannedAnim -or $frag -match $stripes) { Add-Hit $file $n 'banned-effect' $line }
    # A px inside calc() is an offset, not the size.
    $sized = [regex]::Replace($frag, '(?i)calc\((?:[^()]|\([^()]*\))*\)', 'calc')
    if ($Mode -eq 'strict' -and $sized -match $fontPx -and [double]$Matches[2] -lt 11) { Add-Hit $file $n 'tiny-text' $line }
}

Push-Location $Root
try {
    # Inside git: tracked and new files, minus ignored ones. Outside git: every file of the folder.
    $previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $null = git rev-parse --is-inside-work-tree 2>&1
    $ErrorActionPreference = $previous
    if ($LASTEXITCODE -eq 0) {
        $files = @(git -c core.quotepath=off ls-files --cached --others --exclude-standard)
        if ($LASTEXITCODE -ne 0) { throw "git ls-files failed in $Root" }
    } else {
        $base = (Get-Location).Path.TrimEnd('\') + '\'
        $files = @(Get-ChildItem -LiteralPath $base -File -Recurse | ForEach-Object { $_.FullName.Substring($base.Length).Replace('\', '/') })
    }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $scanned = 0
    foreach ($file in $files) {
        $ext = [IO.Path]::GetExtension($file).ToLowerInvariant()
        $isCss = $cssExt -contains $ext; $isJs = $jsExt -contains $ext; $isHtml = $htmlExt -contains $ext
        if (-not ($isCss -or $isJs -or $isHtml)) { continue }
        if ($file -match $skipDirs -or $file -match $testFile) { continue }
        $skip = $false
        foreach ($pattern in $Exclude) { if ($file -match $pattern) { $skip = $true; break } }
        if ($skip -or -not (Test-Path -LiteralPath $file)) { continue }
        $tokens = ([IO.Path]::GetFileName($file) -eq $TokensName)
        $text = [IO.File]::ReadAllText((Join-Path $Root $file), $utf8)
        $raw = $text -split "`n"
        $scanned++
        # Each file gives up to three views (CSS, JS, markup) with the same line numbers.
        $empty = @('') * $raw.Count
        if ($isHtml) {
            $views = Split-Markup $text
            $cssLines = Get-Visible $views.css $false; $jsLines = Get-Visible $views.js $true
            $markLines = $views.markup -split "`n"
        } else {
            $cssLines = if ($isCss) { Get-Visible $text $false } else { $empty }
            $jsLines = if ($isJs) { Get-Visible $text $true } else { $empty }
            $markLines = $empty
        }
        $inKf = $false; $depth = 0; $loopAt = 0
        $cssText = New-Object System.Text.StringBuilder
        $visibleText = (($cssLines + $jsLines) -join "`n")
        for ($i = 0; $i -lt $raw.Count; $i++) {
            $n = $i + 1; $line = $raw[$i]
            $allowed = $line.Contains($allowMarker)
            $v = $cssLines[$i]
            [void]$cssText.AppendLine($v)
            if ($v.Trim()) {
                if (-not $allowed) { Test-Css $file $n $v $line $tokens }
                # Keyframes: a layout property animated inside them, or a banned name.
                $from = $v.IndexOf('@keyframes')
                if ($from -ge 0) { $inKf = $true; $depth = 0; if (-not $allowed -and $v -match "@keyframes\s+[\w-]*$bannedName") { Add-Hit $file $n 'banned-effect' $line } }
                if ($inKf) {
                    $part = if ($from -ge 0) { $v.Substring($from) } else { $v }
                    if (-not $allowed -and ($part -replace '@keyframes\s+[\w-]+', '') -match $kfLayout) { Add-Hit $file $n 'animated-layout' $line }
                    $depth += ([regex]::Matches($part, '\{')).Count - ([regex]::Matches($part, '\}')).Count
                    if ($depth -le 0 -and $part.Contains('}')) { $inKf = $false }
                }
                if (-not $loopAt -and $v -match '\binfinite\b') { $loopAt = $n }
            }
            $v = $jsLines[$i]
            if ($v.Trim()) {
                if (-not $allowed -and $v -notmatch 'querySelector|getElementById|closest\(|matches\(') {
                    if ($v -match $hexJs -or $v -match $funcJs -or ($v -match $hexJsShort -and $v -match $colourWord)) { Add-Hit $file $n 'literal-color' $line }
                }
                if (-not $allowed -and ($v -match $jsTransLayout -or $v -cmatch $jsAnimLayout)) { Add-Hit $file $n 'animated-layout' $line }
                if (-not $loopAt -and $v -match 'iterations\s*:\s*Infinity|\binfinite\b') { $loopAt = $n }
            }
            $v = $markLines[$i]
            if ($v.Trim()) {
                foreach ($m in [regex]::Matches($v, '(?i)\bstyle\s*=\s*("([^"]*)"|''([^'']*)'')')) {
                    if (-not $allowed) { Test-Css $file $n (' ' + $m.Groups[2].Value + $m.Groups[3].Value) $line $tokens }
                }
                if (-not $allowed -and $v -match "(?i)\b(fill|stroke|stop-color|flood-color|color)\s*=\s*[`"']\s*$hexValue") { Add-Hit $file $n 'literal-color' $line }
                if (-not $allowed -and $v -match "(?i)\bclass\s*=\s*[`"'][^`"']*$bannedName") { Add-Hit $file $n 'banned-effect' $line }
            }
        }
        if ($loopAt -and -not $visibleText.Contains('prefers-reduced-motion') -and -not $raw[$loopAt - 1].Contains($allowMarker)) {
            Add-Hit $file $loopAt 'no-reduced-motion' $raw[$loopAt - 1]
        }
        # Every clickable selector answers hover, press and keyboard focus.
        $css = $cssText.ToString()
        foreach ($m in [regex]::Matches($css, '([^{}]+)\{[^{}]*cursor\s*:\s*pointer[^{}]*\}')) {
            $lineNo = ($css.Substring(0, $m.Index + ($m.Groups[1].Value.Length - $m.Groups[1].Value.TrimStart().Length)) -split "`n").Count
            foreach ($sel in ($m.Groups[1].Value -split ',')) {
                $base = ($sel.Trim() -replace ':.*$', '')
                if (-not $base) { continue }
                $missing = @(':hover', ':active', ':focus-visible' | Where-Object { -not $css.Contains($base + $_) })
                if ($missing.Count -and -not $raw[[Math]::Min($lineNo, $raw.Count) - 1].Contains($allowMarker)) {
                    # Map back to the file line: in a CSS file both counts agree; in markup, approximate.
                    Add-Hit $file $lineNo 'missing-states' ("$base lacks " + ($missing -join ' '))
                }
            }
        }
        if ($tokens) {
            $found = @{}
            for ($i = 0; $i -lt $cssLines.Count; $i++) {
                foreach ($m in [regex]::Matches($cssLines[$i], '--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\b')) {
                    $found[$m.Groups[1].Value] = @{ hex = $m.Groups[2].Value; n = $i + 1 }
                    if ((Test-Violet $m.Groups[2].Value) -and -not $raw[$i].Contains($allowMarker)) { Add-Hit $file ($i + 1) 'violet' $raw[$i] }
                }
            }
            if ($Mode -eq 'strict') {
                foreach ($t in @('txt', 'dim')) {
                    if (-not $found.ContainsKey($t)) { continue }
                    foreach ($s in @('bg', 'card', 'card2')) {
                        if (-not $found.ContainsKey($s)) { continue }
                        $a = Get-Luminance $found[$t].hex; $b = Get-Luminance $found[$s].hex
                        $ratio = ([Math]::Max($a, $b) + 0.05) / ([Math]::Min($a, $b) + 0.05)
                        if ($ratio -lt 4.5) {
                            Add-Hit $file $found[$t].n 'low-contrast' ('--{0} on --{1}: {2:N2}' -f $t, $s, $ratio)
                            break
                        }
                    }
                }
            }
        }
    }
    if ($hits.Count -gt 0) {
        Write-Output 'Interface drifts from the house style (Methode/modules/style-maison.md):'
        $hits | ForEach-Object { Write-Output "  $_" }
        exit 1
    }
    if ($scanned -eq 0) {
        Write-Output 'check-interface: no interface file scanned (no CSS, JS or HTML here; Rust and Unity screens are judged by the reviewer and the GIF).'
        exit 0
    }
    Write-Output "check-interface: OK ($scanned files)."
} finally { Pop-Location }
