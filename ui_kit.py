# ui_kit.py — Lop vo giao dien cho Camera AI v5.
#
# CustomTkinter (MIT, ~2 MB) cho nut bo tron, switch, segmented, scroll,
# sang/toi co san. Neu chua cai CustomTkinter thi tu dong ve lai giao
# dien ttk cu — app van chay day du tinh nang, chi kem dep hon.
# app.py KHONG import customtkinter truc tiep, chi qua module nay.
#
# Quy tac: moi ham o day tra ve widget chay duoc o ca 2 che do, va
# code goi chi dung cac phuong thuc chung cua Tk (pack/grid/config/
# configure/get/insert/delete) hoac helper cua module nay.
try:
    import customtkinter as ctk
    HAS_CTK = True
except Exception:
    ctk = None
    HAS_CTK = False

import tkinter as tk
from tkinter import scrolledtext, ttk

# Palette v5 (ke thua v4, them amber + indigo). Mau dung cho ca 2 che do.
GREEN = "#16A34A"
GREEN_DARK = "#15803D"
RED = "#DC2626"
RED_DARK = "#B91C1C"
BLUE = "#2563EB"
BLUE_DARK = "#1D4ED8"
AMBER = "#D97706"
AMBER_BG = "#FEF3C7"
AMBER_TEXT = "#92400E"
INDIGO = "#4F46E5"
CARD_LIGHT = "#FFFFFF"
CARD_DARK = "#1F2937"
TEXT_LIGHT = "#111827"
TEXT_DARK = "#F9FAFB"
BORDER_LIGHT = "#D1D5DB"
BORDER_DARK = "#374151"

# Font he thong Windows; Segoe UI co du dau tieng Viet.
FONT_FAMILY = "Segoe UI"


def _ctk_font(size, bold=False):
    return ctk.CTkFont(family=FONT_FAMILY, size=size,
                       weight="bold" if bold else "normal")


def apply_theme(name):
    """Dat che do sang/toi cho CustomTkinter (neu co)."""
    if HAS_CTK:
        try:
            ctk.set_appearance_mode("Dark" if name == "dark" else "Light")
        except Exception:
            pass


def make_root():
    """Cua so chinh: CTk neu co, tk.Tk neu khong."""
    if HAS_CTK:
        try:
            ctk.set_widget_scaling(1.0)
            ctk.set_window_scaling(1.0)
        except Exception:
            pass
        return ctk.CTk()
    return tk.Tk()


def make_card(parent):
    """The (card) bo tron 12 px. Che do ttk: ttk.Frame style Card.TFrame."""
    if HAS_CTK:
        return ctk.CTkFrame(parent, corner_radius=12,
                            fg_color=(CARD_LIGHT, CARD_DARK),
                            border_width=1,
                            border_color=(BORDER_LIGHT, BORDER_DARK))
    return ttk.Frame(parent, style="Card.TFrame", padding=12)


def make_label(parent, text=None, kind="body", textvariable=None, width=None):
    """Nhan: kind = title | section | body | muted | sub.
    Chu noi dung toi thieu 11 pt (WCAG AA, nguoi lon tuoi doc duoc).
    width (neu co) tinh theo ky tu: ttk dung so ky tu, CTk doi sang px."""
    if HAS_CTK:
        sizes = {"title": 18, "section": 12, "body": 11,
                 "muted": 10, "sub": 10}
        colors = {"muted": ("#6B7280", "#9CA3AF"),
                  "sub": ("#6B7280", "#9CA3AF")}
        return ctk.CTkLabel(
            parent, text=text, textvariable=textvariable,
            width=(width * 9 if width else 0),
            font=_ctk_font(sizes.get(kind, 11), bold=kind in ("title", "section")),
            text_color=colors.get(kind, (TEXT_LIGHT, TEXT_DARK)))
    styles = {"title": "Title.TLabel", "section": "Section.TLabel",
              "body": "Card.TLabel", "muted": "Muted.TLabel",
              "sub": "Sub.TLabel"}
    return ttk.Label(parent, text=text, textvariable=textvariable,
                     style=styles.get(kind, "Card.TLabel"),
                     width=width) if width else ttk.Label(
        parent, text=text, textvariable=textvariable,
        style=styles.get(kind, "Card.TLabel"))


def make_button(parent, text, kind="secondary", command=None, height=None):
    """Nut bam. kind:
    - primary: xanh, cao 56 px, chu 13 bold (chi dung cho Bat dau)
    - danger: do, cao 56 px, chu 13 bold (chi dung cho Dung)
    - confirm: xanh duong, cao 44 px (Luu / Kich hoat)
    - secondary: vien xam, cao 44 px (Test, Mo thu muc...)
    - destructive: chu do, vien do nhat, cao 40 px (Xoa / Dat lai)
    Moi man hinh chi toi da 2 nut mau day (primary/danger hoac confirm).
    height (neu co) ghi de chieu cao mac dinh cua kind (vi du nut
    chuyen theme dang pill cao 36 px)."""
    if HAS_CTK:
        if kind == "primary":
            return ctk.CTkButton(parent, text=text, command=command,
                                 height=height or 56, corner_radius=12,
                                 fg_color=GREEN, hover_color=GREEN_DARK,
                                 text_color="white",
                                 font=_ctk_font(13, bold=True))
        if kind == "danger":
            return ctk.CTkButton(parent, text=text, command=command,
                                 height=height or 56, corner_radius=12,
                                 fg_color=RED, hover_color=RED_DARK,
                                 text_color="white",
                                 font=_ctk_font(13, bold=True))
        if kind == "confirm":
            return ctk.CTkButton(parent, text=text, command=command,
                                 height=height or 44, corner_radius=10,
                                 fg_color=BLUE, hover_color=BLUE_DARK,
                                 text_color="white",
                                 font=_ctk_font(12, bold=True))
        if kind == "destructive":
            return ctk.CTkButton(parent, text=text, command=command,
                                 height=height or 40, corner_radius=10,
                                 fg_color="transparent", border_width=1,
                                 border_color="#FCA5A5",
                                 text_color=(RED, "#F87171"),
                                 font=_ctk_font(11))
        # secondary
        return ctk.CTkButton(parent, text=text, command=command,
                             height=height or 44, corner_radius=10,
                             fg_color="transparent", border_width=1,
                             border_color=(BORDER_LIGHT, BORDER_DARK),
                             text_color=(TEXT_LIGHT, TEXT_DARK),
                             font=_ctk_font(12))
    # --- Fallback ttk/tk: giao dien cu, tinh nang khong doi ---
    if kind in ("primary", "danger"):
        bg = GREEN if kind == "primary" else RED
        active = GREEN_DARK if kind == "primary" else RED_DARK
        return tk.Button(parent, text=text, command=command, bg=bg,
                         fg="white", activebackground=active,
                         font=(FONT_FAMILY, 13, "bold"), relief="flat",
                         padx=10, pady=12)
    if kind == "confirm":
        return tk.Button(parent, text=text, command=command, bg=BLUE,
                         fg="white", font=(FONT_FAMILY, 12, "bold"),
                         relief="flat", padx=10, pady=8)
    if kind == "destructive":
        return tk.Button(parent, text=text, command=command, fg=RED,
                         font=(FONT_FAMILY, 11), relief="flat",
                         padx=10, pady=6)
    return ttk.Button(parent, text=text, command=command)


def make_entry(parent, show=None, width=200):
    """O nhap cao 36 px, chu 11 pt. Token van show='*'."""
    if HAS_CTK:
        return ctk.CTkEntry(parent, show=show, width=width, height=36,
                            font=_ctk_font(11))
    return ttk.Entry(parent, width=24, show=show)


def make_switch(parent, text, variable):
    """Cong tac bat/tat to, de bam hon checkbox 13 px."""
    if HAS_CTK:
        return ctk.CTkSwitch(parent, text=text, variable=variable,
                             font=_ctk_font(11),
                             switch_width=48, switch_height=24)
    return ttk.Checkbutton(parent, text=text, variable=variable)


class _CTkSegmented:
    """Goi CTkSegmentedButton: command nhan gia tri (value), khong
    phai nhan hien thi (label). .set(value) chon theo gia tri."""

    def __init__(self, parent, options, command, height=40):
        self._label_to_value = {label: value for label, value in options}
        self._value_to_label = {value: label for label, value in options}
        self.widget = ctk.CTkSegmentedButton(
            parent, values=[label for label, _ in options],
            command=self._on_select, height=height, corner_radius=10,
            font=_ctk_font(11),
            selected_color=BLUE, selected_hover_color=BLUE_DARK)
        self._command = command

    def _on_select(self, label):
        self._command(self._label_to_value[label])

    def set(self, value):
        try:
            self.widget.set(self._value_to_label[value])
        except Exception:
            pass

    def pack(self, **kw):
        self.widget.pack(**kw)

    def grid(self, **kw):
        self.widget.grid(**kw)


class _FallbackSegmented:
    """Fallback ttk: 3 nut thuong, nut dang chon noi bat hon."""

    def __init__(self, parent, options, command, height=40):
        self.frame = ttk.Frame(parent)
        self._command = command
        self._buttons = {}
        for label, value in options:
            b = ttk.Button(self.frame, text=label,
                           command=lambda v=value: self._select(v))
            b.pack(side="left", fill="x", expand=True, padx=2)
            self._buttons[value] = b
        self._current = None

    def _select(self, value):
        self.set(value)
        self._command(value)

    def set(self, value):
        self._current = value
        for v, b in self._buttons.items():
            try:
                b.configure(style="Selected.TButton" if v == value
                            else "TButton")
            except Exception:
                pass

    def pack(self, **kw):
        self.frame.pack(**kw)

    def grid(self, **kw):
        self.frame.grid(**kw)


def make_segmented(parent, options, command, height=40):
    """Chon 1 trong n che do. options: [(nhan hien thi, gia tri)].
    command(value) duoc goi khi doi che do. Tra ve doi tuong co
    .pack() / .set(gia tri). height: chieu cao nut (mac dinh 40;
    v13: chip loc Lich su dung 28 de tiet kiem cho doc)."""
    if HAS_CTK:
        return _CTkSegmented(parent, options, command, height=height)
    return _FallbackSegmented(parent, options, command, height=height)


def make_scroll(parent, width=360):
    """Khung cuon doc cho cot phai. Fallback: Frame thuong (nhu cu)."""
    if HAS_CTK:
        return ctk.CTkScrollableFrame(parent, width=width,
                                      fg_color="transparent",
                                      corner_radius=0)
    return ttk.Frame(parent, width=width)


def make_progress(parent):
    """Thanh tien do mong, cao 4 px (chip dem nguoc)."""
    if HAS_CTK:
        bar = ctk.CTkProgressBar(parent, height=4,
                                 fg_color=("#E5E7EB", "#374151"),
                                 progress_color=GREEN)
        bar.set(0.0)
        return bar
    bar = ttk.Progressbar(parent, mode="determinate", maximum=100)
    bar["value"] = 0
    return bar


def set_progress(bar, frac, color=None):
    """Dat tien do 0.0-1.0; color chi co tac dung khi co CustomTkinter."""
    frac = max(0.0, min(1.0, float(frac)))
    if HAS_CTK:
        try:
            bar.set(frac)
            if color:
                bar.configure(progress_color=color)
        except Exception:
            pass
    else:
        try:
            bar["value"] = frac * 100
        except Exception:
            pass


def make_toplevel(parent):
    """Cua so phu (nhu Nhat ky): CTkToplevel neu co, Toplevel neu khong."""
    if HAS_CTK:
        return ctk.CTkToplevel(parent)
    return tk.Toplevel(parent)


def make_textbox(parent):
    """Hop nhat ky chi doc (chi dung trong cua so Nhat ky rieng)."""
    if HAS_CTK:
        box = ctk.CTkTextbox(parent, font=_ctk_font(10))
        box.configure(state="disabled")
        return box
    return scrolledtext.ScrolledText(parent, font=(FONT_FAMILY, 10),
                                     relief="flat", borderwidth=1)


def append_text(box, text):
    """Them 1 dong vao textbox nhat ky (xu ly state cua CTkTextbox)."""
    try:
        if HAS_CTK:
            box.configure(state="normal")
            box.insert("end", text)
            box.see("end")
            box.configure(state="disabled")
        else:
            box.insert("end", text)
            box.see("end")
    except Exception:
        pass


def style_textbox(box, bg, fg):
    """Doi mau textbox theo theme (goi tu _apply_theme)."""
    try:
        if HAS_CTK:
            box.configure(fg_color=bg, text_color=fg)
        else:
            box.configure(bg=bg, fg=fg, insertbackground=fg)
    except Exception:
        pass
