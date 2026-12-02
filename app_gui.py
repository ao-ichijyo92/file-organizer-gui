"""ファイル自動仕分け・リネームツール（GUI）。起動: python app_gui.py"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import organizer as org


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ファイル自動仕分け・リネームツール")
        self.geometry("900x600")
        self.minsize(760, 480)
        self.folder: Path | None = None
        self.plan: list[org.Move] = []

        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Button(top, text="① フォルダを選ぶ", command=self.choose_folder).grid(row=0, column=0, padx=(0, 8))
        self.folder_var = tk.StringVar(value="（未選択）")
        ttk.Label(top, textvariable=self.folder_var).grid(row=0, column=1, sticky="w")
        top.columnconfigure(1, weight=1)

        opt = ttk.LabelFrame(self, text="オプション", padding=10)
        opt.pack(fill="x", padx=10)
        self.rename_var = tk.BooleanVar(value=True)
        self.dup_var = tk.BooleanVar(value=True)
        self.pattern_var = tk.StringVar(value=org.DEFAULT_PATTERN)
        ttk.Checkbutton(opt, text="リネームする", variable=self.rename_var).grid(row=0, column=0, sticky="w")
        ttk.Label(opt, text="パターン:").grid(row=0, column=1, padx=(16, 4))
        ttk.Entry(opt, textvariable=self.pattern_var, width=30).grid(row=0, column=2)
        ttk.Label(opt, text="{date} {category} {name} {seq} {ext} が使えます", foreground="#666").grid(row=0, column=3, padx=8)
        ttk.Checkbutton(opt, text="同一内容の重複ファイルを「重複」フォルダへ", variable=self.dup_var).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        btns = ttk.Frame(self, padding=(10, 8))
        btns.pack(fill="x")
        ttk.Button(btns, text="② プレビュー（まだ移動しません）", command=self.preview).pack(side="left")
        self.run_btn = ttk.Button(btns, text="③ 実行（移動する）", command=self.run, state="disabled")
        self.run_btn.pack(side="left", padx=8)
        ttk.Button(btns, text="元に戻す（ログを選択）", command=self.undo).pack(side="right")

        cols = ("category", "src", "dst", "reason")
        self.tree = ttk.Treeview(self, columns=cols, show="headings")
        for c, t, w in zip(cols, ("分類", "元のファイル", "移動先", "理由"), (90, 260, 330, 190)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        self.status = tk.StringVar(value="フォルダを選んで「プレビュー」を押してください。ファイルは実行するまで動きません。")
        ttk.Label(self, textvariable=self.status, padding=(10, 4)).pack(fill="x")

    def choose_folder(self) -> None:
        d = filedialog.askdirectory(title="整理するフォルダを選択")
        if d:
            self.folder = Path(d)
            self.folder_var.set(d)
            self.plan = []
            self.run_btn.config(state="disabled")
            self.tree.delete(*self.tree.get_children())
            self.status.set("「プレビュー」を押してください。")

    def preview(self) -> None:
        if not self.folder:
            messagebox.showinfo("確認", "先にフォルダを選んでください。")
            return
        try:
            self.plan = org.build_plan(self.folder, rename=self.rename_var.get(), pattern=self.pattern_var.get(),
                                       detect_duplicates=self.dup_var.get())
        except ValueError as e:
            messagebox.showerror("エラー", str(e))
            return
        self.tree.delete(*self.tree.get_children())
        for m in self.plan:
            self.tree.insert("", "end", values=(m.category, m.src.name, str(m.dst.relative_to(self.folder)), m.reason))
        self.run_btn.config(state="normal" if self.plan else "disabled")
        self.status.set(f"プレビュー: {len(self.plan)}件が移動対象です。（まだ移動していません）")

    def run(self) -> None:
        if not self.plan or not self.folder:
            return
        if not messagebox.askyesno("実行の確認", f"{len(self.plan)}件のファイルを移動します。\n（ログを残すので、あとで元に戻せます）\n\nよろしいですか？"):
            return
        log, n, errors = org.execute(self.plan, self.folder)
        self.plan = []
        self.run_btn.config(state="disabled")
        self.tree.delete(*self.tree.get_children())
        msg = f"{n}件を移動しました。\nログ: {log}"
        if errors:
            msg += "\n\n移動できなかったファイル:\n" + "\n".join(errors[:10])
        messagebox.showinfo("完了", msg)
        self.status.set(f"{n}件を移動しました。")

    def undo(self) -> None:
        initial = self.folder / org.LOG_DIR_NAME if self.folder else None
        f = filedialog.askopenfilename(title="移動ログ(CSV)を選択", filetypes=[("CSV", "*.csv")],
                                       initialdir=str(initial) if initial and initial.exists() else None)
        if not f:
            return
        if not messagebox.askyesno("確認", "このログの内容を元の場所へ戻します。よろしいですか？"):
            return
        n, problems = org.undo(Path(f))
        msg = f"{n}件を元に戻しました。"
        if problems:
            msg += "\n\nスキップ:\n" + "\n".join(problems[:10])
        messagebox.showinfo("完了", msg)
        self.status.set(msg.splitlines()[0])


if __name__ == "__main__":
    App().mainloop()
