# -*- mode: python ; coding: utf-8 -*-
# CameraAI.spec — PyInstaller spec cho Camera AI v11.
#
# Build tren Windows (da cai requirements.txt + pyinstaller):
#   pyinstaller CameraAI.spec
# Ket qua: dist\CameraAI.exe (1 file duy nhat).
#
# KHONG dung lenh `pyinstaller app.py` truc tiep nua — spec nay
# da gom du collect-all / hidden-import / exclude can thiet:
#  - collect-all customtkinter: theme JSON + asset giao dien
#    (thieu thi .exe tu ve giao dien ttk cu).
#  - collect-all mediapipe + ultralytics: 2 thu vien nang, PyInstaller
#    tu dong khong gom du (thieu thi .exe loi luc mo camera).
#  - excludes: tensorflow / tensorflow-hub / tensorboard — YAMNet
#    (phat hien tieng khoc) chi la tuy chon, mac dinh TAT, khong
#    dong goi vao .exe (nang hang tram MB). User nao muon bat am
#    thanh thi cai them 2 dong nay roi chay app.py tu source
#    (xem requirements.txt + README).
#  - console=False: khong hien cua so den khi chay app.
#  - icon: assets/icon.ico (v13) — hien o taskbar / cua so /
#    shortcut sau khi cai dat. assets/icon.png cung duoc gom vao
#    datas de app hien icon nho o header (xem app.py _asset_path).
#
# File yolov8n.pt (~6 MB) KHONG gom vao .exe: de canh .exe luc
# cai dat (script installer/CameraAI.iss se copy no vao cung
# thu muc). Neu chay .exe ma thieu file .pt, YOLO se tu tai ve
# lan dau (can mang). File config.json / telegram_config.py
# cua may build KHONG BAO GIO duoc dua vao goi — 2 file nay
# da co trong .gitignore, kiem tra thu muc truoc khi build.
import os

from PyInstaller.utils.hooks import collect_all

block_cipher = None

_ctk_datas, _ctk_binaries, _ctk_hidden = collect_all("customtkinter")
_mp_datas, _mp_binaries, _mp_hidden = collect_all("mediapipe")
_ul_datas, _ul_binaries, _ul_hidden = collect_all("ultralytics")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=_ctk_binaries + _mp_binaries + _ul_binaries,
    # v13: gom icon app vao goi (app doc o runtime qua _asset_path).
    datas=_ctk_datas + _mp_datas + _ul_datas + [
        ("assets/icon.png", "assets"),
        ("assets/icon.ico", "assets"),
    ],
    hiddenimports=_ctk_hidden + _mp_hidden + _ul_hidden + [
        "cv2",
        "PIL",
        "numpy",
        "requests",
        # v18: icon khay he thong (pystray import dong trong tray.py
        # nen PyInstaller khong tu thay — gom vao day neu da cai
        # pystray luc build; thieu thi build van chay, .exe se dung
        # fallback Tkinter nhu khi chay tu source khong co pystray).
        "pystray",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # YAMNet tuy chon, khong dong goi (xem ghi chu o dau file).
        "tensorflow",
        "tensorflow_hub",
        "tensorboard",
        "keras",
        "tf_keras",
        # Giao dien khac (app chi dung CustomTkinter / ttk).
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        # Cong cu phat trien, khong can luc chay.
        "IPython",
        "jupyter",
        "notebook",
        "pytest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="CameraAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/icon.ico",  # v13: icon app (xem ghi chu tren)
)
