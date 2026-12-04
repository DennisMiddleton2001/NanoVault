<#
.SYNOPSIS
    Installer script for NanoVault Sanctuary v1.3.0 on Windows.
#>
[CmdletBinding()]
param (
    [string]$PythonVersion = "3.12",
    [string]$VenvDir = "venv"
)

$ErrorActionPreference = "Stop"
$AppName = "NanoVault Sanctuary"
$Version = "1.3.0"
$RequiredPythonMajor = 3
$RequiredPythonMinor = 12
$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }

function Write-Info($Message) {
    Write-Host "[INFO] $Message" -ForegroundColor Cyan
}

function Write-Warn($Message) {
    Write-Host "[WARN] $Message" -ForegroundColor Yellow
}

function Write-Err($Message) {
    Write-Host "[ERROR] $Message" -ForegroundColor Red
    exit 1
}

function Refresh-SessionPath {
    $machinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
}

function Ensure-Winget {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Err "winget was not found. Please install 'App Installer' from the Microsoft Store or install wget and Python $RequiredPythonMajor.$RequiredPythonMinor+ manually."
    }
}

function Ensure-Wget {
    if (Get-Command wget.exe -ErrorAction SilentlyContinue) {
        Write-Info "wget found: $((wget.exe --version | Select-Object -First 1))"
        return
    }

    Write-Warn "wget not found. Installing via winget..."
    Ensure-Winget

    winget install --id GNU.Wget2 --exact --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "GNU.Wget2 install failed; falling back to JernejSimoncic.Wget..."
        winget install --id JernejSimoncic.Wget --exact --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -ne 0) {
            Write-Warn "Could not automatically install wget via winget. Continuing without wget."
        }
    }

    Refresh-SessionPath

    if (-not (Get-Command wget.exe -ErrorAction SilentlyContinue)) {
        Write-Warn "wget installed, but you may need to restart your terminal so PATH updates take effect."
    } else {
        Write-Info "wget ready: $((wget.exe --version | Select-Object -First 1))"
    }
}

function Test-CompatiblePython([string]$ExePath) {
    if (-not $ExePath) {
        return $false
    }
    if (-not (Test-Path $ExePath) -and -not (Get-Command $ExePath -ErrorAction SilentlyContinue)) {
        return $false
    }
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $ExePath -c "import sys; sys.exit(0 if sys.version_info >= ($RequiredPythonMajor, $RequiredPythonMinor) else 1)" 2>$null
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prevPref
    }
}

function Find-CompatiblePython {
    # Prefer py launcher for the requested version (handles side-by-side 3.11 + 3.12 installs)
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $pyExe = (& py "-$PythonVersion" -c "import sys; print(sys.executable)" 2>$null)
            $pyExit = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevPref
        }
        if ($pyExit -eq 0 -and $pyExe) {
            $pyExe = ($pyExe | Select-Object -First 1).Trim()
            if (Test-CompatiblePython $pyExe) {
                return $pyExe
            }
        }
    }

    foreach ($cmd in @("python", "python3")) {
        foreach ($found in @(Get-Command $cmd -CommandType Application -All -ErrorAction SilentlyContinue)) {
            if ($found -and $found.Source -and (Test-CompatiblePython $found.Source)) {
                return $found.Source
            }
        }
    }

    return $null
}

function Ensure-Python {
    $pyFull = Find-CompatiblePython
    if ($pyFull) {
        $verText = & $pyFull --version
        Write-Info "Using compatible Python: $pyFull ($verText)"
        return $pyFull
    }

    Write-Warn "Compatible Python ($RequiredPythonMajor.$RequiredPythonMinor+) not found. Installing Python $PythonVersion via winget..."
    Ensure-Winget
    winget install --id "Python.Python.$PythonVersion" --exact --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Err "Failed to install Python $PythonVersion via winget."
    }

    Refresh-SessionPath

    $pyFull = Find-CompatiblePython
    if ($pyFull) {
        Write-Info "Python ready: $pyFull ($(& $pyFull --version))"
        return $pyFull
    }

    Write-Err "Python installation completed, but no $RequiredPythonMajor.$RequiredPythonMinor+ executable was detected in PATH. Open a new PowerShell window and run this script again."
}

function Setup-VenvAndDeps([string]$PythonExe) {
    $venvPath = Join-Path $ScriptDir $VenvDir
    Write-Info "Creating virtual environment in '$venvPath'..."
    & $PythonExe -m venv $venvPath
    if ($LASTEXITCODE -ne 0) {
        Write-Err "Failed to create virtual environment at '$venvPath'."
    }

    $venvPython = Join-Path $venvPath "Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        Write-Err "Virtual environment python not found at '$venvPython'."
    }

    & $venvPython -m pip install --upgrade pip

    $reqFile = Join-Path $ScriptDir "requirements.txt"
    $pyprojectFile = Join-Path $ScriptDir "pyproject.toml"

    if (Test-Path $reqFile) {
        Write-Info "Installing dependencies from requirements.txt..."
        & $venvPython -m pip install -r $reqFile
    } elseif (Test-Path $pyprojectFile) {
        Write-Info "Installing project dependencies from pyproject.toml..."
        & $venvPython -m pip install -e $ScriptDir
    } else {
        Write-Warn "No requirements.txt or pyproject.toml found; skipping package install."
    }

    if ($LASTEXITCODE -ne 0) {
        Write-Err "Dependency installation failed."
    }
}

function Show-LaunchInstructions {
    Write-Host ""
    Write-Host "====================================================================" -ForegroundColor Green
    Write-Host "  $AppName v$Version - Installation Complete" -ForegroundColor Green
    Write-Host "====================================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "To configure the application:"
    Write-Host ""
    Write-Host "  1. Activate the virtual environment:"
    Write-Host "     .\$VenvDir\Scripts\Activate.ps1" -ForegroundColor White
    Write-Host ""
    Write-Host "  2. Launch config_ui.py in your browser (http://127.0.0.1:8080):"
    Write-Host "     python config_ui.py" -ForegroundColor White
    Write-Host ""
    Write-Host "  3. Click 'Apply' in the UI to write your configuration to config.json."
    Write-Host ""
    Write-Host "To start the server:"
    Write-Host ""
    Write-Host "  1. Activate the virtual environment:"
    Write-Host "     .\$VenvDir\Scripts\Activate.ps1" -ForegroundColor White
    Write-Host ""
    Write-Host "  2. Launch the FastAPI server:"
    Write-Host "     python main.py" -ForegroundColor White
    Write-Host ""
    Write-Host "  3. Open your browser to:"
    Write-Host "     http://127.0.0.1:8000" -ForegroundColor White
    Write-Host ""
    Write-Host "====================================================================" -ForegroundColor Green
}

Write-Info "Starting $AppName v$Version Windows installer..."
Ensure-Wget
$pythonExe = Ensure-Python
Setup-VenvAndDeps $pythonExe
Show-LaunchInstructions