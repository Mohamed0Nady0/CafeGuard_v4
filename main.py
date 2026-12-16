import os, sys, json, ctypes, hashlib, shutil, threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
import pystray
from PIL import Image
import updater
from version import VERSION
from engine import EmulatorEngine as E, APP_DIR, get_dir_size, format_size

CONFIG = os.path.join(APP_DIR, "config.json")
BG, SIDE, CARD, LINE = "#0B0D17", "#11142A", "#171B33", "#2B3158"
ACCENT, HOVER, GOOD, BAD, MUTED = "#7C5CFF", "#6344E0", "#2DD4A7", "#FF5C7A", "#9AA0C3"
ITEMS = [("install_dir", "ملفات المحاكي", "Emulator"), ("game_files_dir", "ملفات اللعبة", "PUBG_Game"),
         ("maps_dir", "الخرائط والإضافات", "Maps_Addons"), ("keymaps", "أزرار الكيبورد", "Keymaps")]


def font(size, bold=False):
    return ctk.CTkFont("Segoe UI", size, "bold" if bold else "normal")


def label(parent, text, size=13, color="#FFFFFF", bold=False, **kw):
    return ctk.CTkLabel(parent, text=text, font=font(size, bold), text_color=color, anchor="e", justify="right", **kw)


def button(parent, text, cmd, color=ACCENT, width=150):
    return ctk.CTkButton(parent, text=text, command=cmd, width=width, height=38, corner_radius=19,
                         fg_color=color, hover_color=HOVER, font=font(13, True))


def card(parent):
    f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
    f.pack(fill="x", pady=6)
    return f


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        try:
            with open(CONFIG, encoding="utf-8") as f:
                self.cfg = json.load(f)
        except (OSError, ValueError):
            self.cfg = {}
        self.admin, self.busy, self.cancel, self.paths, self.tray = False, False, threading.Event(), {}, None
        self.title(f"CafeGuard {VERSION}")
        self.geometry("1040x720")
        self.minsize(940, 640)
        side = ctk.CTkFrame(self, width=220, fg_color=SIDE, corner_radius=0)
        side.pack(side="right", fill="y")
        label(side, "CafeGuard", 26, ACCENT, True).pack(padx=30, pady=(28, 24))
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=20, pady=12)
        self.status = label(bottom, "جاهز", color=MUTED)
        self.status.pack(fill="x")
        self.bar = ctk.CTkProgressBar(bottom, height=8, progress_color=GOOD, fg_color=LINE)
        self.bar.pack(fill="x", pady=4)
        self.bar.set(0)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=20, pady=(16, 0))
        self.pages, self.nav = {}, {}
        for name, build in [("الرئيسية", self.home), ("نقل الملفات", self.transfer), ("الإصلاحات", self.fixes), ("الإعدادات", self.settings)]:
            page = ctk.CTkScrollableFrame(self.body, fg_color="transparent")
            label(page, name, 24, bold=True).pack(fill="x", pady=(0, 10))
            build(page)
            self.pages[name] = page
            self.nav[name] = button(side, name, lambda n=name: self.show(n), "transparent", 180)
            self.nav[name].pack(pady=4, padx=18)
        button(side, "دخول / خروج الأدمن", self.toggle_admin, LINE, 180).pack(side="bottom", pady=20)
        self.show("الرئيسية")
        self.protocol("WM_DELETE_WINDOW", self.to_tray)
        self.run("جاري الفحص...", self.startup)

    def show(self, name):
        for n, p in self.pages.items():
            p.pack_forget()
            self.nav[n].configure(fg_color=ACCENT if n == name else "transparent")
        self.pages[name].pack(fill="both", expand=True)

    def save(self):
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2)

    def say(self, text):
        self.after(0, lambda: self.status.configure(text=text))

    def run(self, msg, func, done="تم بنجاح"):
        if self.busy:
            return messagebox.showinfo("انتظر", "هناك عملية شغالة حالياً")
        self.busy = True
        self.say(msg)

        def work():
            try:
                result = func()
                self.say(result if isinstance(result, str) else done)
            except Exception as e:
                self.say(f"فشلت العملية: {e}")
            finally:
                self.busy = False
        threading.Thread(target=work, daemon=True).start()

    def startup(self):
        if "updates_allowed" in self.cfg:
            E.set_updates_state(self.cfg["updates_allowed"])
        vt = "مفعّل" if E.check_vtx() else "معطّل من البيوس"
        self.after(0, lambda: self.info.configure(text=f"{E.get_windows_version_label()}  •  VT-x {vt}"))
        return "جاهز"

    # ---------- admin ----------
    def ask_pin(self, text):
        return simpledialog.askstring("الأدمن", text, show="●", parent=self)

    def new_pin(self):
        pin = self.ask_pin("اكتب رمز جديد (4 أحرف على الأقل)")
        if not pin or len(pin) < 4 or pin == "1234":
            return False
        self.cfg["pin_hash"] = hashlib.sha256(pin.encode()).hexdigest()
        self.save()
        return True

    def toggle_admin(self):
        if self.admin:
            self.admin = False
        elif self.cfg.get("pin_hash") in (None, hashlib.sha256(b"1234").hexdigest()):
            self.admin = self.new_pin()
        else:
            pin = self.ask_pin("اكتب رمز الأدمن")
            self.admin = bool(pin) and hashlib.sha256(pin.encode()).hexdigest() == self.cfg["pin_hash"]
        self.say("وضع الأدمن مفتوح" if self.admin else "وضع الأدمن مقفول")

    def guard(self):
        if not self.admin:
            messagebox.showwarning("الأدمن", "افتح وضع الأدمن أولاً")
        return self.admin

    # ---------- pages ----------
    def home(self, p):
        c = card(p)
        self.info = label(c, "...", color=MUTED)
        self.info.pack(fill="x", padx=20, pady=(18, 4))
        label(c, "جاهز للعب؟", 22, bold=True).pack(fill="x", padx=20)

        def launch():
            if not E.launch_pubg_direct():
                raise RuntimeError("لم يتم العثور على المحاكي")
        button(c, "تشغيل ببجي", lambda: self.run("جاري التشغيل...", launch), width=220).pack(anchor="e", padx=20, pady=18)
        button(card(p), "تنظيف الرامات", lambda: self.run("جاري التنظيف...", E.boost_ram), LINE).pack(anchor="e", padx=20, pady=16)

    def fixes(self, p):
        for title, hint, func in [
            ("إصلاح 98% والشاشة السوداء", "يمسح الكاش والسجلات فقط", E.fix_98_and_clean),
            ("كارت الشاشة والطاقة", "أعلى أداء", E.optimize_gpu_and_power),
            ("تحسين البينج (DNS)", "لا يغيّر الـ IP الثابت", E.optimize_dns_ping),
            ("استرجاع DNS القديم", "يرجّع إعدادات الشبكة السابقة", E.restore_dns),
            ("إصلاح الصوت والمايك", "إعادة تشغيل خدمات الصوت", E.restart_audio_services)]:
            c = card(p)
            button(c, "تنفيذ", lambda f=func: self.guard() and self.run("جاري التنفيذ...", f), width=110).pack(side="left", padx=18, pady=16)
            label(c, title, 15, bold=True).pack(fill="x", padx=18, pady=(10, 0))
            label(c, hint, 12, MUTED).pack(fill="x", padx=18, pady=(0, 8))

    def transfer(self, p):
        top = card(p)
        self.dest = tk.StringVar(value=self.cfg.get("transfer_dest", ""))
        self.mode = tk.StringVar(value="من الجهاز للفلاشة")
        ctk.CTkSegmentedButton(top, values=["من الجهاز للفلاشة", "من الفلاشة للجهاز"], variable=self.mode,
                               selected_color=ACCENT, font=font(13, True)).pack(fill="x", padx=18, pady=(16, 8))
        row = ctk.CTkFrame(top, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 14))
        button(row, "مكان الفلاشة", self.browse, LINE, 120).pack(side="left")
        ctk.CTkEntry(row, textvariable=self.dest, height=38).pack(side="right", fill="x", expand=True, padx=(10, 0))
        button(p, "بحث تلقائي عن اللعبة", lambda: self.run("جاري البحث...", self.detect), GOOD, 220).pack(anchor="e", pady=4)
        self.rows = {}
        for key, title, _ in ITEMS:
            c = card(p)
            button(c, "نقل", lambda k=key: self.start([k]), width=100).pack(side="left", padx=(18, 6), pady=18)
            if key != "keymaps":
                button(c, "تحديد يدوي", lambda k=key: self.pick(k), LINE, 100).pack(side="left")
            label(c, title, 15, bold=True).pack(fill="x", padx=18, pady=(10, 0))
            self.rows[key] = label(c, "اضغط بحث تلقائي" if key != "keymaps" else "حفظ واستعادة الأزرار", 11, MUTED)
            self.rows[key].pack(fill="x", padx=18, pady=(0, 8))
        button(p, "نقل الكل", lambda: self.start([k for k, _, _ in ITEMS]), width=220).pack(pady=(10, 4))
        button(p, "إلغاء النقل", self.cancel.set, BAD, 220).pack(pady=4)

    def settings(self, p):
        c = card(p)
        self.upd = tk.BooleanVar(value=self.cfg.get("updates_allowed", False))
        ctk.CTkSwitch(c, text="السماح بتحديثات اللعبة والمحاكي", variable=self.upd, command=self.set_updates,
                      progress_color=GOOD, font=font(14, True)).pack(anchor="e", padx=20, pady=20)
        button(card(p), "تغيير رمز الأدمن", lambda: self.guard() and self.new_pin(), LINE).pack(anchor="e", padx=20, pady=16)

    def set_updates(self):
        allow = self.upd.get()
        if self.busy or not self.guard():
            return self.upd.set(not allow)
        self.cfg["updates_allowed"] = allow
        self.save()
        self.run("جاري التطبيق...", lambda: E.set_updates_state(allow))

    # ---------- transfer ----------
    def browse(self):
        folder = filedialog.askdirectory()
        if folder:
            self.dest.set(folder)
            self.cfg["transfer_dest"] = folder
            self.save()

    def set_path(self, key, path):
        self.paths[key] = path
        text = f"{format_size(get_dir_size(path))}  •  {path}" if path else "غير موجود - حدده يدوياً"
        self.after(0, lambda: self.rows[key].configure(text=text))

    def pick(self, key):
        folder = filedialog.askdirectory()
        if folder:
            self.set_path(key, os.path.normpath(folder))

    def detect(self):
        found = E.detect_all_paths()
        for key, _, _ in ITEMS[:3]:
            self.set_path(key, found[key])
        return "انتهى البحث"

    def start(self, keys):
        if not self.guard():
            return
        root = self.dest.get().strip()
        if not os.path.isdir(root):
            return messagebox.showwarning("النقل", "حدد مكان الفلاشة أولاً")
        export = self.mode.get() == "من الجهاز للفلاشة"
        if not export and not messagebox.askyesno("تأكيد", "سيتم استبدال الملفات الموجودة على الجهاز. متأكد؟"):
            return
        self.cancel.clear()
        self.run("جاري تجهيز الملفات...", lambda: self.copy(keys, os.path.join(root, "CafeGuard_Backup"), export))

    def copy(self, keys, root, export):
        E.kill_emulator_processes()
        pairs, skipped = [], []
        for key, title, folder in ITEMS:
            if key not in keys:
                continue
            backup = os.path.join(root, folder)
            if key == "keymaps":
                roots, files = E.keymap_files()
                if export:
                    found = [(s, os.path.join(backup, rel)) for s, rel in files]
                else:
                    found = []
                    for s, rel in E.file_list(backup):
                        tag, _, rest = rel.partition(os.sep)
                        if roots.get(tag):
                            found.append((s, os.path.join(roots[tag], rest)))
            else:
                pc = self.paths.get(key)
                src, dst = (pc, backup) if export else (backup, pc)
                found = [(s, os.path.join(dst, rel)) for s, rel in E.file_list(src)] if src and dst else []
            if not found:
                skipped.append(title)
            pairs += found
        pairs = list({s: (s, d) for s, d in pairs}.values())
        if not pairs:
            raise RuntimeError("لا توجد ملفات. اعمل بحث تلقائي أو حدد المكان يدوياً")
        need = sum(os.path.getsize(s) for s, d in pairs if not os.path.exists(d))
        drive = root if export else os.path.splitdrive(pairs[0][1])[0] + os.sep
        while not os.path.exists(drive):
            drive = os.path.dirname(drive)
        if need > shutil.disk_usage(drive).free:
            raise RuntimeError(f"المساحة غير كافية، المطلوب {format_size(need)}")

        def progress(pct, speed, left):
            self.after(0, lambda: self.bar.set(pct))
            self.say(f"{pct:.0%}  •  {format_size(speed)}/s  •  متبقي {int(left // 60)}:{int(left % 60):02d}")
        failed = E.copy_files(pairs, progress, self.cancel)
        if self.cancel.is_set():
            return "تم إلغاء النقل"
        self.after(0, lambda: self.bar.set(1))
        if failed:
            with open(os.path.join(APP_DIR, "failed_files.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(failed))
            return f"انتهى مع فشل {len(failed)} ملف (التفاصيل في failed_files.txt)"
        return "تم النقل بنجاح" + (f" (تم تخطي: {'، '.join(skipped)})" if skipped else "")

    # ---------- tray ----------
    def to_tray(self):
        self.withdraw()
        if not self.tray:
            menu = pystray.Menu(
                pystray.MenuItem("Open", lambda: self.after(0, self.deiconify), default=True),
                pystray.MenuItem("Exit (Admin)", lambda: self.after(0, self.quit_app)))
            self.tray = pystray.Icon("CafeGuard", Image.new("RGB", (64, 64), ACCENT), "CafeGuard", menu)
            self.tray.run_detached()

    def quit_app(self):
        self.deiconify()
        if self.guard():
            self.tray.stop()
            self.destroy()


if __name__ == "__main__":
    if not ctypes.windll.shell32.IsUserAnAdmin():
        args = sys.argv[1:] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])] + sys.argv[1:]
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(f'"{a}"' for a in args), None, 1)
        sys.exit()
    if updater.update_and_restart():
        sys.exit()
    App().mainloop()
