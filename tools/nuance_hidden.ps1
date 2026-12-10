# Run Nuance on a separate, invisible Windows desktop, so it can't take focus or move the
# mouse on the user's desktop.  Runs until the log beside the program contains -Pattern,
# or -Seconds pass, then kills it.
# usage: powershell -ExecutionPolicy Bypass -File nuance_hidden.ps1 -Program <cof> -Nuance <exe> [-Seconds 30] [-Pattern "done"] [-Log speedtest_log.txt] [-NoMute]
param([Parameter(Mandatory=$true)][string]$Program, [Parameter(Mandatory=$true)][string]$Nuance,
      [int]$Seconds = 30, [string]$Pattern = "", [string]$Log = "speedtest_log.txt", [switch]$NoMute)

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class HiddenDesk {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct STARTUPINFO {
        public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateDesktop(string name, IntPtr dev, IntPtr mode, int flags, uint access, IntPtr sa);
    [DllImport("user32.dll")] public static extern bool CloseDesktop(IntPtr h);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool CreateProcess(string app, string cmd, IntPtr pa, IntPtr ta, bool inherit, uint flags,
        IntPtr env, string dir, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
}
"@

$desk = [HiddenDesk]::CreateDesktop("NuanceTest", [IntPtr]::Zero, [IntPtr]::Zero, 0, 0x10000000, [IntPtr]::Zero)
if ($desk -eq [IntPtr]::Zero) { "CreateDesktop failed"; exit 1 }
$si = New-Object HiddenDesk+STARTUPINFO
$si.cb = [Runtime.InteropServices.Marshal]::SizeOf($si)
$si.lpDesktop = "NuanceTest"
$pi = New-Object HiddenDesk+PROCESS_INFORMATION
$cmd = '"' + $Nuance + '" '
if (-not $NoMute) { $cmd += '-mute ' }
$cmd += '"' + $Program + '"'
if (-not [HiddenDesk]::CreateProcess([NullString]::Value, $cmd, [IntPtr]::Zero, [IntPtr]::Zero, $false, 0, [IntPtr]::Zero,
                                     (Split-Path $Nuance), [ref]$si, [ref]$pi)) { "CreateProcess failed [" + $cmd + "] [" + (Split-Path $Nuance) + "]: " + [Runtime.InteropServices.Marshal]::GetLastWin32Error(); [HiddenDesk]::CloseDesktop($desk) | Out-Null; exit 1 }
$p = Get-Process -Id $pi.dwProcessId
$log = Join-Path (Split-Path $Program) $Log
$t = 0
while ($t -lt $Seconds -and -not $p.HasExited) {
    Start-Sleep -Seconds 1; $t++
    if ($Pattern -and (Test-Path $log) -and (Select-String -Path $log -Pattern $Pattern -Quiet)) { break }
}
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force; $how = "stopped" } else { $how = "exited ($($p.ExitCode))" }
[HiddenDesk]::CloseHandle($pi.hProcess) | Out-Null
[HiddenDesk]::CloseHandle($pi.hThread) | Out-Null
Start-Sleep -Milliseconds 300
[HiddenDesk]::CloseDesktop($desk) | Out-Null
"$how after $t s"
