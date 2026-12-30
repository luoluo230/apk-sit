"""Register an explicit per-user login or boot task, never a root portal process."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from tempfile import TemporaryDirectory


def task_id(home, boot):
    key = hashlib.sha256(str(home).encode()).hexdigest()[:12]
    return f"org.apksite.web.{'boot' if boot else 'login'}.{key}"


def command(home, windows=False):
    exe = home / ("venv/Scripts/python.exe" if windows else "venv/bin/python")
    return [str(exe), "-I", "-X", "utf8", str(Path(__file__).with_name("deploy_web.py").resolve()),
            "resume", "--install-dir", str(home)]


def mac_job(home, user, boot):
    job = dict(Label=task_id(home, boot), ProgramArguments=command(home), RunAtLoad=True,
               WorkingDirectory=str(home), StandardOutPath=str(home / "startup.log"),
               StandardErrorPath=str(home / "startup.log"), ThrottleInterval=30,
               KeepAlive={"SuccessfulExit": False})
    if boot:
        job["UserName"] = user
    return plistlib.dumps(job)


def linux_job(home, uid, boot):
    def quote(word):
        return json.dumps(word.replace("%", "%%").replace("$", "$$"), ensure_ascii=False)
    args = " ".join(map(quote, command(home)))
    user = f"User={uid}\n" if boot else ""
    target = "multi-user.target" if boot else "default.target"
    return (f"[Unit]\nDescription=ApkSite Web\nAfter=network-online.target\nWants=network-online.target\n"
            f"[Service]\n{user}ExecStart={args}\nRestart=on-failure\nRestartSec=20\nUMask=0077\n"
            f"[Install]\nWantedBy={target}\n").encode()


WINDOWS = r"""
$ErrorActionPreference = 'Stop'
$name = $env:PORTAL_JOB
if ($env:PORTAL_ENABLE -eq '0') {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
    }
    exit 0
}
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($env:PORTAL_BOOT -eq '1') {
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
} else {
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
}
$action = New-ScheduledTaskAction -Execute $env:PORTAL_EXE -Argument $env:PORTAL_ARGS
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
"""


def register(home, enable, boot):
    label = task_id(home, boot)
    if os.name == "nt":
        exe, *args = command(home, windows=True)
        env = dict(os.environ, PORTAL_JOB=label, PORTAL_ENABLE=str(int(enable)), PORTAL_BOOT=str(int(boot)),
                   PORTAL_EXE=exe, PORTAL_ARGS=subprocess.list2cmdline(args))
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS],
                       env=env, check=True)
    else:
        register_posix(home, label, enable, boot)
    print(f"[{'已登记' if enable else '已取消'}] {'开机启动' if boot else '登录启动'} {label}")


def register_posix(home, label, enable, boot):
    import pwd
    uid = os.getuid()
    if not uid:
        raise RuntimeError("请用普通用户执行，开机登记时再由 sudo 授权")
    if sys.platform == "darwin":
        folder = Path("/Library/LaunchDaemons") if boot else Path.home() / "Library/LaunchAgents"
        path = folder / (label + ".plist")
        content = mac_job(home, pwd.getpwuid(uid).pw_name, boot)
        systemctl = None
    elif sys.platform.startswith("linux"):
        folder = Path("/etc/systemd/system") if boot else Path.home() / ".config/systemd/user"
        path = folder / (label + ".service")
        content = linux_job(home, uid, boot)
        systemctl = ["sudo", "systemctl"] if boot else ["systemctl", "--user"]
    else:
        raise RuntimeError("此系统没有可用的自启动适配器")
    if enable:
        if boot:
            with TemporaryDirectory() as tmp:
                source = Path(tmp) / path.name
                source.write_bytes(content)
                subprocess.run(["sudo", "install", "-o", "root", "-m", "644", str(source), str(path)], check=True)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    elif path.exists():
        if systemctl:
            subprocess.run([*systemctl, "disable", path.name], check=True)
        if boot:
            subprocess.run(["sudo", "rm", str(path)], check=True)
        else:
            path.unlink()
    if systemctl:
        subprocess.run([*systemctl, "daemon-reload"], check=True)
        if enable:
            subprocess.run([*systemctl, "enable", path.name], check=True)
