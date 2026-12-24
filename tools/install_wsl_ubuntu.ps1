# 以管理员身份运行：安装 WSL 与 Ubuntu。
# 用法：右键 PowerShell -> 以管理员身份运行，然后执行本脚本。
$ErrorActionPreference = "Stop"

$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "请用管理员身份运行 PowerShell 后再执行本脚本。"
    exit 1
}

Write-Host "正在安装 WSL 与 Ubuntu；过程中可能需要确认 UAC，并需要重启。" -ForegroundColor Cyan
wsl --install -d Ubuntu
if ($LASTEXITCODE -ne 0) {
    Write-Host "自动安装失败。可以尝试手动启用功能：" -ForegroundColor Yellow
    Write-Host "  dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart"
    Write-Host "  dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart"
    Write-Host "重启后再运行：wsl --install -d Ubuntu"
    exit $LASTEXITCODE
}
Write-Host "安装命令已完成。若系统提示重启，请先重启；重启后按提示设置 Ubuntu 用户名和密码。" -ForegroundColor Green
