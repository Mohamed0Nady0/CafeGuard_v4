import os, sys, json, time, shutil, winreg, ctypes, subprocess
import psutil

APP_DIR = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "CafeGuardPro")
os.makedirs(APP_DIR, exist_ok=True)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DNS_BACKUP = os.path.join(APP_DIR, "dns_backup.json")


def ps(cmd):
    return subprocess.check_output(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference='Stop'; " + cmd],
                                   creationflags=NOWIN, timeout=30).decode(errors="ignore").strip()

def format_size(num_bytes):
    if num_bytes <= 0:
        return "0 MB"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if num_bytes < 1024.0:
            return f"{num_bytes:.2f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} TB"

def get_dir_size(path):
    total = 0
    if not path or not os.path.exists(path):
        return 0
    if os.path.isfile(path):
        return os.path.getsize(path)
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            try:
                if not os.path.islink(fp):
                    total += os.path.getsize(fp)
            except Exception:
                pass
    return total


class EmulatorEngine:
    HOSTS_PATH = r"C:\Windows\System32\drivers\etc\hosts"

    BLOCK_DOMAINS = [
        "down.gameloop.com",
        "update.gameloop.com",
        "syzs.qq.com",
        "dlied1.qq.com",
        "dlied4.qq.com",
        "down.qq.com",
        "tgb.qq.com",
        "cloud.gsdk.qq.com",
        "intl-update.gameloop.com",
        "ap-update.gameloop.com",
        "dlied5.qq.com",
        "igamecj.com"
    ]

    @staticmethod
    def get_windows_version_label():
        try:
            build = sys.getwindowsversion().build
            return "Windows 11" if build >= 22000 else "Windows 10"
        except Exception:
            return "Windows 10/11"

    @classmethod
    def detect_all_paths(cls, sizes=False):
        """
        بحث ذكي وتلقائي عن:
        1. مجلد المحاكي الأساسي (TxGameAssistant / GameLoop القديم والجديد)
        2. مجلد ملفات اللعبة (MobileGamePCShared / OBB / APK)
        3. مجلد الخرائط والإضافات (Maps / Paks / ShadowTrackerExtra / ShaderCache)
        """
        result = {
            "install_dir": "",
            "ui_dir": "",
            "exe": "",
            "market_exe": "",
            "adb_exe": "",
            "game_files_dir": "",
            "maps_dir": "",
            "emulator_size": 0,
            "game_size": 0,
            "maps_size": 0
        }

        # 1. البحث في سجل الويندوز (Registry)
        reg_keys = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Tencent\MobileGamePC\UI"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Tencent\MobileGamePC\UI"),
            (winreg.HKEY_CURRENT_USER, r"Software\Tencent\MobileGamePC\UI"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Tencent\MobileGamePC\AppMarket"),
        ]
        for hive, subkey in reg_keys:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    install_path, _ = winreg.QueryValueEx(key, "InstallPath")
                    if install_path and os.path.exists(install_path):
                        result["ui_dir"] = install_path
                        result["install_dir"] = os.path.dirname(install_path)
                        break
            except Exception:
                continue

        # 2. البحث في الأقراص الصلبة إذا لم يُعثر عليه في الريجستري
        drives = [f"{d}:\\" for d in "CDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{d}:\\")]
        if not result["ui_dir"]:
            candidates = [
                os.path.join("Program Files", "TxGameAssistant", "UI"),
                os.path.join("Program Files (x86)", "TxGameAssistant", "UI"),
                os.path.join("TxGameAssistant", "UI"),
                os.path.join("GameLoop", "TxGameAssistant", "UI"),
            ]
            for drv in drives:
                for rel in candidates:
                    full_ui = os.path.join(drv, rel)
                    if os.path.exists(full_ui):
                        result["ui_dir"] = full_ui
                        result["install_dir"] = os.path.dirname(full_ui)
                        break
                if result["ui_dir"]:
                    break

        # تحديد ملفات التشغيل داخل مجلد UI (المحاكي الجديد والقديم)
        if result["ui_dir"]:
            for exe_name in ["AndroidEmulatorEx.exe", "AndroidEmulatorEn.exe", "AndroidEmulator.exe"]:
                p = os.path.join(result["ui_dir"], exe_name)
                if os.path.exists(p):
                    result["exe"] = p
                    break
            for m_name in ["AppMarket.exe", "GameLoader.exe"]:
                mp = os.path.join(result["ui_dir"], m_name)
                if os.path.exists(mp):
                    result["market_exe"] = mp
                    break
            adb_p = os.path.join(result["ui_dir"], "adb.exe")
            if os.path.exists(adb_p):
                result["adb_exe"] = adb_p

        # 3. البحث عن ملفات لعبة ببجي الأساسية (MobileGamePCShared / Temp / OBB)
        shared_candidates = []
        for drv in drives:
            shared_candidates.extend([
                os.path.join(drv, "Temp", "TxGameDownload", "MobileGamePCShared"),
                os.path.join(drv, "Program Files", "TxGameAssistant", "AOW_Rootfs_100"),
                os.path.join(drv, "TxGameDownload", "MobileGamePCShared"),
            ])
        if result["install_dir"]:
            shared_candidates.insert(0, os.path.join(result["install_dir"], "AOW_Rootfs_100"))
            shared_candidates.insert(1, os.path.join(os.path.dirname(result["install_dir"]), "TxGameDownload", "MobileGamePCShared"))

        for sc in shared_candidates:
            if os.path.exists(sc):
                result["game_files_dir"] = sc
                break

        # 4. البحث عن مجلد الخرائط والإضافات (Maps / Paks / ShaderCache / Data)
        maps_candidates = []
        if result["game_files_dir"]:
            maps_candidates.append(result["game_files_dir"])
        if result["ui_dir"]:
            maps_candidates.append(os.path.join(result["ui_dir"], "ShaderCache"))
        appdata_tx = os.path.join(os.environ.get("APPDATA", ""), "Tencent")
        if os.path.exists(appdata_tx):
            maps_candidates.append(appdata_tx)

        # البحث عن مجلد Paks أو ShadowTrackerExtra إذا كان مستخرجاً
        for base in maps_candidates:
            if os.path.exists(base):
                result["maps_dir"] = base
                for root, dirs, _ in os.walk(base):
                    for d in dirs:
                        if d.lower() in ["paks", "shadowtrackerextra", "obb", "shadercache"]:
                            result["maps_dir"] = os.path.join(root, d)
                            break
                    if result["maps_dir"] != base:
                        break
                break

        # حساب الأحجام
        if not sizes:
            return result
        result["emulator_size"] = get_dir_size(result["install_dir"])
        result["game_size"] = get_dir_size(result["game_files_dir"])
        result["maps_size"] = get_dir_size(result["maps_dir"])
        return result

    @staticmethod
    def check_vtx():
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).VirtualizationFirmwareEnabled"],
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4
            ).decode(errors="ignore").strip()
            return out.lower() == "true"
        except Exception:
            return True

    @classmethod
    def set_updates_state(cls, allow: bool):
        paths = cls.detect_all_paths()
        try:
            if os.path.exists(cls.HOSTS_PATH):
                with open(cls.HOSTS_PATH, "r", encoding="utf-8", errors="ignore") as f:
                    lines = f.readlines()
                clean_lines = [
                    l for l in lines
                    if not any(d in l for d in cls.BLOCK_DOMAINS) and "# CafeGuard Update Block" not in l
                ]
                if not allow:
                    clean_lines.append("\n# CafeGuard Update Block START\n")
                    for domain in cls.BLOCK_DOMAINS:
                        clean_lines.append(f"127.0.0.1 {domain}\n")
                    clean_lines.append("# CafeGuard Update Block END\n")
                with open(cls.HOSTS_PATH, "w", encoding="utf-8") as f:
                    f.writelines(clean_lines)
        except Exception:
            pass

        rule_name = "CafeGuard_Block_GameLoop_Update"
        subprocess.run(
            f'netsh advfirewall firewall delete rule name="{rule_name}"',
            shell=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        if not allow and paths["market_exe"]:
            subprocess.run(
                f'netsh advfirewall firewall add rule name="{rule_name}" dir=out action=block program="{paths["market_exe"]}" enable=yes',
                shell=True, creationflags=subprocess.CREATE_NO_WINDOW
            )
            if paths["install_dir"]:
                self_update = os.path.join(paths["install_dir"], "SelfUpdate")
                if os.path.exists(self_update):
                    shutil.rmtree(self_update, ignore_errors=True)
        subprocess.run("ipconfig /flushdns", shell=True, creationflags=subprocess.CREATE_NO_WINDOW)

    @staticmethod
    def kill_emulator_processes():
        targets = ["AndroidEmulator", "AppMarket", "aow_exe", "QMEmulatorService", "adb.exe", "TBSWebRenderer", "GameLoader"]
        for proc in psutil.process_iter(['name']):
            try:
                pname = proc.info['name'] or ""
                if any(t.lower() in pname.lower() for t in targets):
                    proc.kill()
            except Exception:
                pass

    @staticmethod
    def optimize_gpu_and_power():
        subprocess.run(
            "powercfg -setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
            shell=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        gpu_name = "Integrated"
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"],
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=4
            ).decode(errors="ignore")
            if "NVIDIA" in out.upper() or "AMD" in out.upper() or "RADEON" in out.upper():
                gpu_name = "Dedicated (DirectX+)"
            else:
                gpu_name = "Intel HD (OpenGL+)"
        except Exception:
            pass
        render_val = 4 if "DirectX" in gpu_name else 2
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Tencent\MobileGamePC", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "RenderEngine", 0, winreg.REG_DWORD, render_val)
        except Exception:
            pass
        return gpu_name

    @staticmethod
    def restart_audio_services():
        cmds = [
            "net stop Audiosrv /y",
            "net stop AudioEndpointBuilder /y",
            "net start AudioEndpointBuilder",
            "net start Audiosrv"
        ]
        for c in cmds:
            subprocess.run(c, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)

    @staticmethod
    def boost_ram():
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                if proc.info['name'] not in ["System", "Idle", "explorer.exe"]:
                    handle = ctypes.windll.kernel32.OpenProcess(0x001F0FFF, False, proc.info['pid'])
                    if handle:
                        ctypes.windll.psapi.EmptyWorkingSet(handle)
                        ctypes.windll.kernel32.CloseHandle(handle)
            except Exception:
                pass

    @classmethod
    def launch_pubg_direct(cls):
        cls.boost_ram()
        cls.optimize_gpu_and_power()
        paths = cls.detect_all_paths()
        if paths["exe"]:
            subprocess.Popen([paths["exe"], "-vm", "100", "-pkg", "com.tencent.ig"], cwd=paths["ui_dir"])
            return True
        return False

    @staticmethod
    def optimize_dns_ping():
        # DNS only: never resets TCP/IP, so static IPs stay as they are
        rows = ps("Get-NetAdapter -Physical | ? Status -eq 'Up' | % { \"$($_.ifIndex)|$($_.InterfaceGuid)\" }").split()
        saved = {}
        for row in rows:
            idx, guid = row.split("|")
            key = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces" + "\\" + guid
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                try:
                    saved[idx] = winreg.QueryValueEx(k, "NameServer")[0]
                except OSError:
                    saved[idx] = ""
        if not os.path.exists(DNS_BACKUP):
            with open(DNS_BACKUP, "w") as f:
                json.dump(saved, f)
        for idx in saved:
            ps(f"Set-DnsClientServerAddress -InterfaceIndex {int(idx)} -ServerAddresses 1.1.1.1,8.8.8.8")
        ps("Clear-DnsClientCache")

    @staticmethod
    def restore_dns():
        if not os.path.exists(DNS_BACKUP):
            raise RuntimeError("لا توجد نسخة محفوظة من الإعدادات")
        with open(DNS_BACKUP) as f:
            saved = json.load(f)
        for idx, val in saved.items():
            arg = "-ServerAddresses " + ",".join(f"'{v}'" for v in val.replace(" ", ",").split(",") if v) if val else "-ResetServerAddresses"
            ps(f"Set-DnsClientServerAddress -InterfaceIndex {int(idx)} {arg}")
        os.remove(DNS_BACKUP)

    @classmethod
    def fix_98_and_clean(cls):
        cls.kill_emulator_processes()
        time.sleep(1)
        ui = cls.detect_all_paths()["ui_dir"]
        targets = [os.path.join(ui, n) for n in ("ShaderCache", "Logs")] if ui else []
        for var in ("APPDATA", "LOCALAPPDATA"):
            base = os.path.join(os.environ.get(var, ""), "Tencent")
            if os.path.isdir(base):
                targets += [e.path for e in os.scandir(base) if e.is_dir() and any(w in e.name.lower() for w in ("cache", "log", "temp"))]
        for t in targets:
            shutil.rmtree(t, ignore_errors=True)

    @classmethod
    def keymap_files(cls):
        ui = cls.detect_all_paths()["ui_dir"]
        roots = {"appdata": os.path.join(os.environ.get("APPDATA", ""), "Tencent"), "ui": ui}
        out = []
        for tag, base in roots.items():
            if base and os.path.isdir(base):
                for r, _, files in os.walk(base):
                    for f in files:
                        low = f.lower()
                        if low.endswith((".xml", ".ini", ".cfg")) and any(w in low for w in ("key", "map", "custom")):
                            full = os.path.join(r, f)
                            out.append((full, os.path.join(tag, os.path.relpath(full, base))))
        return roots, out

    @staticmethod
    def file_list(src):
        return [(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, _, fs in os.walk(src) for f in fs]

    @staticmethod
    def copy_files(pairs, progress, cancel):
        """pairs: (source, target). Returns the list of files that failed."""
        sizes = [os.path.getsize(s) if os.path.exists(s) else 0 for s, _ in pairs]
        total, done, failed, start, last = sum(sizes) or 1, 0, [], time.time(), 0
        for (src, dst), size in zip(pairs, sizes):
            tmp = dst + ".part"
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(src, "rb") as a, open(tmp, "wb") as b:
                    while chunk := a.read(4 * 1024 * 1024):
                        if cancel.is_set():
                            break
                        b.write(chunk)
                        done += len(chunk)
                        now = time.time()
                        if now - last > 0.2:
                            last = now
                            speed = done / max(now - start, 0.1)
                            progress(min(done / total, 1), speed, (total - done) / max(speed, 1))
                if cancel.is_set():
                    os.remove(tmp)
                    break
                if os.path.getsize(tmp) != size:
                    raise OSError("size mismatch")
                shutil.copystat(src, tmp)
                os.replace(tmp, dst)
            except OSError:
                failed.append(src)
                if os.path.exists(tmp):
                    os.remove(tmp)
        return failed
