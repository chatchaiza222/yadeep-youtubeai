"""Store Vibi credentials per OS user. Never write keys to projects or to the skill."""
import argparse, getpass, os, sys, warnings

SERVICE = "yadeep-youtubeai/vibi.pro"
ENV = "YADEEP_VIBI_API_KEY"

def windows(action, value=None):
    import ctypes as ct
    from ctypes import wintypes as wt
    class Credential(ct.Structure):
        _fields_ = [("Flags",wt.DWORD),("Type",wt.DWORD),("TargetName",wt.LPWSTR),
            ("Comment",wt.LPWSTR),("LastWritten",wt.FILETIME),("CredentialBlobSize",wt.DWORD),
            ("CredentialBlob",ct.c_void_p),("Persist",wt.DWORD),("AttributeCount",wt.DWORD),
            ("Attributes",ct.c_void_p),("TargetAlias",wt.LPWSTR),("UserName",wt.LPWSTR)]
    dll=ct.WinDLL("advapi32", use_last_error=True)
    ptr=ct.POINTER(Credential)
    dll.CredReadW.argtypes=[wt.LPCWSTR,wt.DWORD,wt.DWORD,ct.POINTER(ptr)]
    dll.CredWriteW.argtypes=[ptr,wt.DWORD]
    dll.CredDeleteW.argtypes=[wt.LPCWSTR,wt.DWORD,wt.DWORD]
    dll.CredFree.argtypes=[ct.c_void_p]
    dll.CredFree.restype=None
    if action=="store":
        blob=ct.create_string_buffer(value.encode("utf-16-le"))
        obj=Credential(Type=1,TargetName=SERVICE,UserName="vibi",Persist=2,
            CredentialBlobSize=ct.sizeof(blob)-1,CredentialBlob=ct.cast(blob,ct.c_void_p))
        try:
            if dll.CredWriteW(ct.byref(obj),0):return
        finally:
            ct.memset(blob,0,ct.sizeof(blob))
    elif action=="delete":
        if dll.CredDeleteW(SERVICE,1,0):return
    else:
        p=ptr()
        if dll.CredReadW(SERVICE,1,0,ct.byref(p)):
            try:
                return ct.string_at(p.contents.CredentialBlob,p.contents.CredentialBlobSize).decode("utf-16-le")
            finally:
                dll.CredFree(p)
    err=ct.get_last_error()
    if err==1168 and action!="store":return None
    raise ValueError("เปิด Windows Credential Manager ไม่สำเร็จ รหัส "+str(err))

def vault(action, value=None):
    if sys.platform=="win32":return windows(action,value)
    try:
        import keyring
        backend=keyring.get_keyring()
        if not type(backend).__module__.startswith(("keyring.backends.macOS","keyring.backends.SecretService","keyring.backends.kwallet")):
            raise RuntimeError
        if action=="store":return backend.set_password(SERVICE,"vibi",value)
        if action=="delete":return backend.delete_password(SERVICE,"vibi")
        return backend.get_password(SERVICE,"vibi")
    except Exception:
        if action=="read":return None
        raise ValueError("ต้องมี keyring และคลังรหัสผ่านระบบ หรือใช้ "+ENV+" จากตัวจัดการความลับ") from None

def get():
    return os.getenv(ENV,"").strip() or vault("read")

def status():
    if os.getenv(ENV,"").strip():return "พร้อมจากตัวแปร "+ENV
    return "พร้อมจากคลังรหัสผ่านในเครื่อง" if vault("read") else "ยังไม่ได้ตั้งคีย์ Vibi"

def prompt(gui):
    if gui:
        try:
            import tkinter as tk
            from tkinter import simpledialog
            root=tk.Tk()
            root.withdraw()
            root.attributes("-topmost",True)
            try:
                return simpledialog.askstring("ยาดีฟ · เสียงพรีเมียม",
                    "ใส่ Vibi API Key เพื่อพากย์เสียงพรีเมียม\nตรวจผ่าน api.vibi.pro และจำในคลังรหัสผ่านของบัญชีนี้",
                    parent=root,show="*") or ""
            finally:root.destroy()
        except Exception:raise ValueError("เปิดช่องรับคีย์ไม่ได้ ลองใช้ set ใน Terminal") from None
    if not sys.stdin.isatty():raise ValueError("ต้องเปิด Terminal หรือใช้ set --gui")
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        return getpass.getpass("Vibi API Key (hidden): ")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["set","status","forget","check","balance"])
    p.add_argument("--gui",action="store_true")
    args=p.parse_args()
    if args.command=="status":
        print(status())
    elif args.command=="balance":
        from vibi import balance
        key=get()
        if not key:print("ยังไม่มีคีย์ Vibi")
        else:print("Vibi มีเครดิตพร้อมใช้" if balance(key)>0 else "เครดิต Vibi หมดแล้ว")
    elif args.command=="forget":
        vault("delete")
        print("ลบคีย์ Vibi ในคลังของบัญชีนี้แล้ว")
        if os.getenv(ENV):print("ยังมีตัวแปร "+ENV+" ในสภาพแวดล้อม")
    else:
        from vibi import api
        key=prompt(args.gui).strip() if args.command=="set" else get()
        if not key:raise ValueError("ไม่มีคีย์ ไม่ได้เปลี่ยนการตั้งค่า")
        models=api("/models",key)
        if not models:raise ValueError("บริการไม่ส่งรายการโมเดล ยังไม่บันทึกคีย์")
        if args.command=="set":
            vault("store",key)
            if vault("read")!=key:raise ValueError("บันทึกไม่สำเร็จ")
            print("ตรวจและบันทึก Vibi API Key ในคลังรหัสผ่านแล้ว")
            if os.getenv(ENV):print("ตัวแปร "+ENV+" มีลำดับก่อนคีย์ที่บันทึก")
        else: print("เชื่อมต่อ Vibi ได้")
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyboardInterrupt,EOFError,getpass.GetPassWarning) as e:
        sys.exit(str(e) if isinstance(e,ValueError) else "ตั้งค่าคีย์ไม่สำเร็จหรือถูกยกเลิก")
