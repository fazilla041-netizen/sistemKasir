import os
import sys
import sqlite3
import hashlib
import textwrap
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime, date, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "kasirku_umkm.db"
STORE_NAME = "KASIRKU"
STORE_ADDRESS = "Jl. Anjangsana"
CURRENCY = "Rp"

BG = "#F3F6FB"
WHITE = "#FFFFFF"
NAVY = "#172554"
BLUE = "#2563EB"
BLUE_DARK = "#1D4ED8"
TEXT = "#172033"
MUTED = "#64748B"
GREEN = "#059669"
RED = "#DC2626"
BORDER = "#E2E8F0"


def money(value):
    return f"Rp {int(value or 0):,}".replace(",", ".")


def password_hash(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.setup()

    def setup(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Kasir',
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE,
            name TEXT NOT NULL,
            category TEXT DEFAULT 'Umum',
            price INTEGER NOT NULL DEFAULT 0,
            stock INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sales(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice TEXT UNIQUE NOT NULL,
            sale_date TEXT NOT NULL,
            cashier TEXT NOT NULL,
            subtotal INTEGER NOT NULL,
            discount INTEGER NOT NULL,
            total INTEGER NOT NULL,
            paid INTEGER NOT NULL,
            change_amount INTEGER NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'Tunai'
        );
        CREATE TABLE IF NOT EXISTS sale_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            qty INTEGER NOT NULL,
            price INTEGER NOT NULL,
            discount INTEGER NOT NULL DEFAULT 0,
            line_total INTEGER NOT NULL,
            FOREIGN KEY(sale_id) REFERENCES sales(id) ON DELETE CASCADE
        );
        """)
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            cur.execute("INSERT INTO users(username,password,full_name,role) VALUES(?,?,?,?)",
                        ("zilla", password_hash("zilla123"), "Administrator", "Admin"))
        cur.execute("SELECT COUNT(*) FROM products")
        if cur.fetchone()[0] == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            samples = [
                ("BRG001", "Air Mineral 600ml", "Minuman", 4000, 40, now),
                ("BRG002", "Mi Instan", "Makanan", 3500, 50, now),
                ("BRG003", "Roti Cokelat", "Makanan", 6000, 25, now),
                ("BRG004", "Kopi Sachet", "Minuman", 2500, 60, now),
                ("BRG005", "Sabun Mandi", "Kebutuhan", 5000, 20, now),
            ]
            cur.executemany("INSERT INTO products(sku,name,category,price,stock,updated_at) VALUES(?,?,?,?,?,?)", samples)
        self.conn.commit()

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def execute(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def close(self):
        self.conn.close()


class KasirApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("KASIRKU | Sistem Kasir")
        self.geometry("1280x790")
        self.minsize(1080, 680)
        self.configure(bg=BG)
        self.db = Database()
        self.user = None
        self.cart = {}
        self.current_page = None
        self.style_setup()
        self.show_login()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def style_setup(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", background=WHITE, foreground=TEXT, rowheight=34,
                     fieldbackground=WHITE, bordercolor=BORDER, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background="#EAF0FA", foreground=NAVY,
                     font=("Segoe UI", 10, "bold"), relief="flat", padding=9)
        st.map("Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", NAVY)])
        st.configure("TCombobox", padding=7, font=("Segoe UI", 10))
        st.configure("TEntry", padding=8, font=("Segoe UI", 10))

    def clear(self):
        for child in self.winfo_children():
            child.destroy()

    def label(self, parent, text, size=10, color=TEXT, bold=False, **kwargs):
        return tk.Label(parent, text=text, bg=kwargs.pop("bg", WHITE), fg=color,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs)

    def button(self, parent, text, command, color=BLUE, width=None):
        return tk.Button(parent, text=text, command=command, bg=color, fg="white",
                         activebackground=BLUE_DARK, activeforeground="white",
                         relief="flat", bd=0, cursor="hand2", padx=16, pady=10,
                         font=("Segoe UI", 10, "bold"), width=width)

    def entry(self, parent, show=None):
        return tk.Entry(parent, font=("Segoe UI", 11), bg="#F8FAFC", fg=TEXT,
                        relief="flat", highlightthickness=1, highlightbackground=BORDER,
                        highlightcolor=BLUE, insertbackground=TEXT, show=show)

    # ---------------- LOGIN ----------------
    def show_login(self):
        self.clear()
        self.configure(bg="#EAF0FA")
        shell = tk.Frame(self, bg="#EAF0FA")
        shell.pack(fill="both", expand=True)
        left = tk.Frame(shell, bg=NAVY, width=470)
        left.pack(side="left", fill="both")
        left.pack_propagate(False)
        tk.Label(left, text="KASIRKU", bg=NAVY, fg="white",
                 font=("Segoe UI", 31, "bold")).pack(anchor="w", padx=54, pady=(125, 8))
        tk.Label(left, text="UMKM", bg=NAVY, fg="#93C5FD",
                 font=("Segoe UI", 31, "bold")).pack(anchor="w", padx=54)
        tk.Label(left, text="Kelola toko lebih mudah.\nTransaksi cepat, stok terpantau,\nlaporan penjualan lebih rapi.",
                 bg=NAVY, fg="#CBD5E1", justify="left",
                 font=("Segoe UI", 14), pady=4).pack(anchor="w", padx=56, pady=28)
        tk.Label(left, text="SISTEM KASIR & MANAJEMEN UMKM", bg=NAVY, fg="#94A3B8",
                 font=("Segoe UI", 9, "bold")).pack(side="bottom", anchor="w", padx=56, pady=35)

        right = tk.Frame(shell, bg="#EAF0FA")
        right.pack(side="left", fill="both", expand=True)
        card = tk.Frame(right, bg=WHITE, padx=48, pady=42,
                        highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=.5, rely=.5, anchor="center", width=440)
        self.label(card, "Selamat datang kembali", 22, NAVY, True).pack(anchor="w")
        self.label(card, "Masuk untuk melanjutkan ke sistem kasir.", 10, MUTED).pack(anchor="w", pady=(8, 30))
        self.label(card, "Username", 10, TEXT, True).pack(anchor="w", pady=(0, 7))
        self.login_user = self.entry(card)
        self.login_user.pack(fill="x", ipady=9)
        self.login_user.insert(0, "zilla")
        self.label(card, "Password", 10, TEXT, True).pack(anchor="w", pady=(18, 7))
        self.login_pass = self.entry(card, show="•")
        self.login_pass.pack(fill="x", ipady=9)
        self.login_pass.bind("<Return>", lambda e: self.login())
        self.button(card, "MASUK KE DASHBOARD", self.login, BLUE).pack(fill="x", pady=(26, 12))
        self.label(card, "Login awal: zilla |  Password: zilla123", 9, MUTED).pack(anchor="center")
        self.login_user.focus_set()

    def login(self):
        username = self.login_user.get().strip()
        password = self.login_pass.get()
        row = self.db.one("SELECT * FROM users WHERE username=? AND password=? AND active=1",
                          (username, password_hash(password)))
        if not row:
            messagebox.showerror("Login gagal", "Username atau password tidak sesuai.")
            return
        self.user = dict(row)
        self.show_main()

    # ---------------- APP SHELL ----------------
    def show_main(self):
        self.clear()
        self.configure(bg=BG)
        self.shell = tk.Frame(self, bg=BG)
        self.shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(self.shell, bg=NAVY, width=225)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text="KASIRKU", bg=NAVY, fg="white",
                 font=("Segoe UI", 21, "bold")).pack(anchor="w", padx=24, pady=(27, 0))
        tk.Label(self.sidebar, text="UMKM MANAGEMENT", bg=NAVY, fg="#93C5FD",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=26, pady=(2, 32))
        self.nav_buttons = {}
        for title, icon in [("Dashboard", "▦"), ("Mesin Kasir", "▣"), ("Produk & Stok", "□"),
                            ("Laporan", "▤")]:
            b = tk.Button(self.sidebar, text=f"  {icon}   {title}", anchor="w",
                          command=lambda t=title: self.show_page(t), bg=NAVY, fg="#CBD5E1",
                          activebackground="#263B70", activeforeground="white", relief="flat",
                          bd=0, padx=20, pady=14, font=("Segoe UI", 10, "bold"), cursor="hand2")
            b.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[title] = b
        tk.Frame(self.sidebar, bg="#33446F", height=1).pack(fill="x", padx=20, pady=22)
        tk.Label(self.sidebar, text=f"{self.user['full_name']}\n{self.user['role']}",
                 bg=NAVY, fg="white", justify="left",
                 font=("Segoe UI", 10, "bold")).pack(side="bottom", anchor="w", padx=24, pady=(0, 8))
        tk.Button(self.sidebar, text="↪  Keluar", command=self.logout, anchor="w",
                  bg=NAVY, fg="#FCA5A5", activebackground="#263B70", relief="flat",
                  padx=22, pady=12, font=("Segoe UI", 10, "bold")).pack(side="bottom", fill="x", padx=12, pady=(0, 20))

        self.main = tk.Frame(self.shell, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)
        self.topbar = tk.Frame(self.main, bg=WHITE, height=72)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)
        self.page_title = tk.Label(self.topbar, text="", bg=WHITE, fg=NAVY,
                                   font=("Segoe UI", 17, "bold"))
        self.page_title.pack(side="left", padx=28)
        tk.Label(self.topbar, text=datetime.now().strftime("%A, %d %B %Y"),
                 bg=WHITE, fg=MUTED, font=("Segoe UI", 10)).pack(side="right", padx=28)
        self.content = tk.Frame(self.main, bg=BG)
        self.content.pack(fill="both", expand=True, padx=25, pady=22)
        self.show_page("Dashboard")

    def logout(self):
        if messagebox.askyesno("Keluar", "Yakin ingin keluar dari akun?"):
            self.user = None
            self.cart = {}
            self.show_login()

    def show_page(self, page):
        self.current_page = page
        for name, b in self.nav_buttons.items():
            b.configure(bg="#263B70" if name == page else NAVY,
                        fg="white" if name == page else "#CBD5E1")
        self.page_title.configure(text=page)
        for w in self.content.winfo_children():
            w.destroy()
        if page == "Dashboard":
            self.page_dashboard()
        elif page == "Mesin Kasir":
            self.page_pos()
        elif page == "Produk & Stok":
            self.page_products()
        elif page == "Laporan":
            self.page_reports()

    def panel(self, parent, padx=18, pady=16):
        return tk.Frame(parent, bg=WHITE, padx=padx, pady=pady,
                        highlightbackground=BORDER, highlightthickness=1)

    def stat_card(self, parent, title, value, note, accent=BLUE):
        box = tk.Frame(parent, bg=WHITE, padx=18, pady=17,
                       highlightbackground=BORDER, highlightthickness=1)
        self.label(box, title, 10, MUTED, True).pack(anchor="w")
        tk.Label(box, text=value, bg=WHITE, fg=NAVY,
                 font=("Segoe UI", 21, "bold")).pack(anchor="w", pady=(9, 4))
        self.label(box, note, 9, accent).pack(anchor="w")
        return box

    # ---------------- DASHBOARD ----------------
    def page_dashboard(self):
        today = date.today().isoformat()
        month = date.today().strftime("%Y-%m")
        sales_today = self.db.one("SELECT COUNT(*) n, COALESCE(SUM(total),0) total FROM sales WHERE date(sale_date)=?", (today,))
        sales_month = self.db.one("SELECT COUNT(*) n, COALESCE(SUM(total),0) total FROM sales WHERE substr(sale_date,1,7)=?", (month,))
        products = self.db.one("SELECT COUNT(*) n, COALESCE(SUM(stock),0) stock FROM products")
        low = self.db.one("SELECT COUNT(*) n FROM products WHERE stock<=5")
        cards = tk.Frame(self.content, bg=BG)
        cards.pack(fill="x")
        items = [
            ("Penjualan Hari Ini", money(sales_today["total"]), f"{sales_today['n']} transaksi"),
            ("Penjualan Bulan Ini", money(sales_month["total"]), f"{sales_month['n']} transaksi"),
            ("Produk Terdaftar", str(products["n"]), f"Total stok {products['stock']} unit"),
            ("Stok Menipis", str(low["n"]), "Produk dengan stok ≤ 5"),
        ]
        for i, (t, v, n) in enumerate(items):
            c = self.stat_card(cards, t, v, n, RED if i == 3 and low["n"] else GREEN if i == 1 else BLUE)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            cards.grid_columnconfigure(i, weight=1)
        lower = tk.Frame(self.content, bg=BG)
        lower.pack(fill="both", expand=True, pady=20)
        recent = self.panel(lower)
        recent.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.label(recent, "Transaksi Terbaru", 13, NAVY, True).pack(anchor="w", pady=(0, 13))
        cols = ("invoice", "date", "cashier", "total")
        tree = ttk.Treeview(recent, columns=cols, show="headings", height=10)
        for c, title, width in [("invoice", "No. Struk", 150), ("date", "Tanggal", 150),
                                ("cashier", "Kasir", 130), ("total", "Total", 140)]:
            tree.heading(c, text=title); tree.column(c, width=width, anchor="w")
        tree.pack(fill="both", expand=True)
        for r in self.db.query("SELECT * FROM sales ORDER BY id DESC LIMIT 12"):
            tree.insert("", "end", values=(r["invoice"], r["sale_date"], r["cashier"], money(r["total"])))
        side = self.panel(lower, padx=20)
        side.configure(width=260)
        side.pack(side="right", fill="y")
        self.label(side, "Aksi Cepat", 13, NAVY, True).pack(anchor="w", pady=(0, 15))
        self.button(side, "＋  Transaksi Baru", lambda: self.show_page("Mesin Kasir")).pack(fill="x", pady=5)
        self.button(side, "＋  Tambah Produk", self.product_form).pack(fill="x", pady=5)
        self.button(side, "▤  Lihat Laporan", lambda: self.show_page("Laporan"), color="#475569").pack(fill="x", pady=5)
        tk.Label(side, text="Tips: perbarui stok secara berkala agar jumlah persediaan tetap akurat.",
                 bg=WHITE, fg=MUTED, wraplength=215, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(25, 0))

    # ---------------- POS ----------------
    def page_pos(self):
        self.cart = {}
        layout = tk.Frame(self.content, bg=BG)
        layout.pack(fill="both", expand=True)
        left = self.panel(layout, 18, 16)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        # Panel transaksi dibuat dapat di-scroll agar semua kontrol tetap terlihat
        # pada laptop dengan resolusi atau tinggi layar yang lebih kecil.
        right_outer = self.panel(layout, 8, 8)
        right_outer.pack(side="right", fill="y")
        right_outer.configure(width=370)
        right_outer.pack_propagate(False)

        right_canvas = tk.Canvas(right_outer, bg=WHITE, highlightthickness=0, width=335)
        right_scroll = ttk.Scrollbar(right_outer, orient="vertical", command=right_canvas.yview)
        right_canvas.configure(yscrollcommand=right_scroll.set)
        right_scroll.pack(side="right", fill="y")
        right_canvas.pack(side="left", fill="both", expand=True)

        right = tk.Frame(right_canvas, bg=WHITE, padx=12, pady=10)
        right_window = right_canvas.create_window((0, 0), window=right, anchor="nw")

        def update_right_scrollregion(event=None):
            right_canvas.configure(scrollregion=right_canvas.bbox("all"))

        def fit_right_width(event):
            right_canvas.itemconfigure(right_window, width=event.width)

        right.bind("<Configure>", update_right_scrollregion)
        right_canvas.bind("<Configure>", fit_right_width)

        def right_mousewheel(event):
            right_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        right_canvas.bind_all("<MouseWheel>", right_mousewheel)
        self.label(left, "Pilih Produk", 14, NAVY, True).pack(anchor="w")
        searchrow = tk.Frame(left, bg=WHITE)
        searchrow.pack(fill="x", pady=12)
        self.pos_search = self.entry(searchrow)
        self.pos_search.pack(side="left", fill="x", expand=True, ipady=8)
        self.pos_search.insert(0, "")
        self.button(searchrow, "Cari", self.refresh_product_choices).pack(side="left", padx=(8, 0))
        self.product_tree = ttk.Treeview(left, columns=("sku", "name", "price", "stock"),
                                         show="headings", height=13)
        for c, t, w in [("sku", "Kode", 95), ("name", "Nama Produk", 250),
                        ("price", "Harga", 120), ("stock", "Stok", 70)]:
            self.product_tree.heading(c, text=t); self.product_tree.column(c, width=w, anchor="w")
        self.product_tree.pack(fill="both", expand=True)
        self.product_tree.bind("<Double-1>", lambda e: self.add_selected_product())
        self.button(left, "＋ Tambahkan Produk Terpilih", self.add_selected_product).pack(anchor="e", pady=(12, 0))
        self.refresh_product_choices()

        self.label(right, "Keranjang Belanja", 14, NAVY, True).pack(anchor="w")
        self.cart_tree = ttk.Treeview(right, columns=("name", "qty", "total"), show="headings", height=8)
        for c, t, w in [("name", "Produk", 145), ("qty", "Qty", 45), ("total", "Jumlah", 115)]:
            self.cart_tree.heading(c, text=t); self.cart_tree.column(c, width=w, anchor="w")
        self.cart_tree.pack(fill="x", pady=(8, 5))
        cart_actions = tk.Frame(right, bg=WHITE)
        cart_actions.pack(fill="x")
        self.button(cart_actions, "− Kurangi", self.remove_cart_item, color="#64748B").pack(side="left")
        self.button(cart_actions, "Kosongkan", self.clear_cart, color=RED).pack(side="right")
        tk.Frame(right, bg=BORDER, height=1).pack(fill="x", pady=9)
        self.label(right, "Diskon Transaksi (Rp)", 9, MUTED, True).pack(anchor="w")
        self.discount_entry = self.entry(right)
        self.discount_entry.pack(fill="x", ipady=7, pady=(5, 10))
        self.discount_entry.insert(0, "0")
        self.discount_entry.bind("<KeyRelease>", lambda e: self.update_totals())
        self.subtotal_var = tk.StringVar(value="Rp 0")
        self.discount_var = tk.StringVar(value="Rp 0")
        self.total_var = tk.StringVar(value="Rp 0")
        self.paid_var = tk.StringVar(value="")
        self.change_var = tk.StringVar(value="Rp 0")
        self.total_line(right, "Subtotal", self.subtotal_var)
        self.total_line(right, "Diskon", self.discount_var, RED)
        self.total_line(right, "TOTAL", self.total_var, BLUE, True)
        tk.Frame(right, bg=BORDER, height=1).pack(fill="x", pady=10)
        self.label(right, "Uang Diterima (Rp)", 9, MUTED, True).pack(anchor="w")
        paid = self.entry(right)
        paid.pack(fill="x", ipady=7, pady=(5, 8))
        self.paid_var = paid
        paid.bind("<KeyRelease>", lambda e: self.update_totals())
        self.total_line(right, "Kembalian", self.change_var, GREEN, True)
        self.label(right, "Metode Pembayaran", 9, MUTED, True).pack(anchor="w", pady=(12, 4))
        self.payment_method = ttk.Combobox(right, values=["Tunai", "Transfer", "QRIS", "Debit"], state="readonly")
        self.payment_method.set("Tunai")
        self.payment_method.pack(fill="x", ipady=4)
        self.button(right, "SIMPAN TRANSAKSI & CETAK STRUK", self.checkout, GREEN).pack(fill="x", pady=(12, 8))

    def total_line(self, parent, title, var, color=TEXT, bold=False):
        row = tk.Frame(parent, bg=WHITE)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=title, bg=WHITE, fg=color,
                 font=("Segoe UI", 10, "bold" if bold else "normal")).pack(side="left")
        tk.Label(row, textvariable=var, bg=WHITE, fg=color,
                 font=("Segoe UI", 10, "bold" if bold else "normal")).pack(side="right")

    def refresh_product_choices(self):
        if not hasattr(self, "product_tree") or not self.product_tree.winfo_exists():
            return
        for x in self.product_tree.get_children():
            self.product_tree.delete(x)
        term = self.pos_search.get().strip() if hasattr(self, "pos_search") else ""
        rows = self.db.query("SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY name",
                             (f"%{term}%", f"%{term}%"))
        for r in rows:
            self.product_tree.insert("", "end", iid=str(r["id"]),
                                     values=(r["sku"] or "-", r["name"], money(r["price"]), r["stock"]))

    def add_selected_product(self):
        selected = self.product_tree.selection()
        if not selected:
            messagebox.showinfo("Pilih produk", "Pilih produk terlebih dahulu.")
            return
        pid = int(selected[0])
        p = self.db.one("SELECT * FROM products WHERE id=?", (pid,))
        if not p or p["stock"] <= self.cart.get(pid, {}).get("qty", 0):
            messagebox.showwarning("Stok tidak cukup", "Stok produk tidak mencukupi.")
            return
        if pid not in self.cart:
            self.cart[pid] = {"name": p["name"], "price": p["price"], "qty": 0, "stock": p["stock"]}
        self.cart[pid]["qty"] += 1
        self.refresh_cart()

    def refresh_cart(self):
        for x in self.cart_tree.get_children():
            self.cart_tree.delete(x)
        for pid, item in self.cart.items():
            self.cart_tree.insert("", "end", iid=str(pid),
                                  values=(item["name"], item["qty"], money(item["qty"] * item["price"])))
        self.update_totals()

    def remove_cart_item(self):
        sel = self.cart_tree.selection()
        if not sel:
            return
        pid = int(sel[0])
        self.cart[pid]["qty"] -= 1
        if self.cart[pid]["qty"] <= 0:
            del self.cart[pid]
        self.refresh_cart()

    def clear_cart(self):
        self.cart.clear()
        self.refresh_cart()

    def get_discount(self):
        try:
            return max(0, int(self.discount_entry.get() or 0))
        except ValueError:
            return 0

    def calc_values(self):
        subtotal = sum(x["qty"] * x["price"] for x in self.cart.values())
        discount = min(subtotal, self.get_discount())
        total = subtotal - discount
        try:
            paid = max(0, int(self.paid_var.get() or 0))
        except ValueError:
            paid = 0
        return subtotal, discount, total, paid, max(0, paid - total)

    def update_totals(self):
        if not hasattr(self, "subtotal_var"):
            return
        subtotal, discount, total, paid, change = self.calc_values()
        self.subtotal_var.set(money(subtotal))
        self.discount_var.set(money(discount))
        self.total_var.set(money(total))
        self.change_var.set(money(change))

    def checkout(self):
        if not self.cart:
            messagebox.showwarning("Keranjang kosong", "Tambahkan produk sebelum menyimpan transaksi.")
            return
        subtotal, discount, total, paid, change = self.calc_values()
        if paid < total:
            messagebox.showwarning("Pembayaran kurang", "Uang diterima belum mencukupi total transaksi.")
            return
        if total <= 0:
            messagebox.showwarning("Total tidak valid", "Total transaksi harus lebih dari nol.")
            return
        invoice = "TRX" + datetime.now().strftime("%Y%m%d%H%M%S")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            cur = self.db.conn.cursor()
            cur.execute("BEGIN")
            cur.execute("""INSERT INTO sales(invoice,sale_date,cashier,subtotal,discount,total,paid,change_amount,payment_method)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (invoice, now, self.user["full_name"], subtotal, discount, total, paid, change,
                         self.payment_method.get()))
            sale_id = cur.lastrowid
            receipt_items = []
            for pid, item in self.cart.items():
                p = cur.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()
                if not p or p["stock"] < item["qty"]:
                    raise ValueError(f"Stok {item['name']} tidak mencukupi.")
                line_total = item["qty"] * item["price"]
                cur.execute("""INSERT INTO sale_items(sale_id,product_id,product_name,qty,price,line_total)
                               VALUES(?,?,?,?,?,?)""",
                            (sale_id, pid, item["name"], item["qty"], item["price"], line_total))
                cur.execute("UPDATE products SET stock=stock-?, updated_at=? WHERE id=?",
                            (item["qty"], now, pid))
                receipt_items.append(dict(item, line_total=line_total))
            self.db.conn.commit()
        except Exception as e:
            self.db.conn.rollback()
            messagebox.showerror("Transaksi gagal", str(e))
            return
        self.write_receipt(invoice, now, receipt_items, subtotal, discount, total, paid, change)
        self.cart.clear()
        messagebox.showinfo("Transaksi berhasil", f"Transaksi {invoice} berhasil disimpan.\nStruk sudah dibuat.")
        self.show_page("Mesin Kasir")
        self.ask_print(invoice)

    def receipt_text(self, invoice, now, items, subtotal, discount, total, paid, change):
        lines = [STORE_NAME.center(42), STORE_ADDRESS.center(42), "=" * 42,
                 f"No   : {invoice}", f"Tgl  : {now}", f"Kasir: {self.user['full_name']}", "-" * 42]
        for it in items:
            lines.append(it["name"][:40])
            lines.append(f"  {it['qty']} x {money(it['price'])}".ljust(22) + money(it["line_total"]).rjust(20))
        lines += ["-" * 42,
                  "Subtotal".ljust(22) + money(subtotal).rjust(20),
                  "Diskon".ljust(22) + money(discount).rjust(20),
                  "TOTAL".ljust(22) + money(total).rjust(20),
                  "Bayar".ljust(22) + money(paid).rjust(20),
                  "Kembalian".ljust(22) + money(change).rjust(20),
                  "=" * 42, "Terima kasih telah berbelanja!".center(42), "Barang yang sudah dibeli tidak dapat dikembalikan.".center(42)]
        return "\n".join(lines)

    def write_receipt(self, invoice, now, items, subtotal, discount, total, paid, change):
        path = APP_DIR / f"struk_{invoice}.txt"
        path.write_text(self.receipt_text(invoice, now, items, subtotal, discount, total, paid, change), encoding="utf-8")
        self.last_receipt = path

    def ask_print(self, invoice):
        if messagebox.askyesno("Cetak struk", "Apakah struk ingin dibuka untuk dicetak sekarang?"):
            path = APP_DIR / f"struk_{invoice}.txt"
            try:
                if sys.platform.startswith("win"):
                    os.startfile(str(path))
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(path)])
                else:
                    subprocess.Popen(["xdg-open", str(path)])
            except Exception as e:
                messagebox.showerror("Tidak dapat membuka struk", str(e))

    # ---------------- PRODUCTS ----------------
    def page_products(self):
        head = tk.Frame(self.content, bg=BG)
        head.pack(fill="x", pady=(0, 14))
        self.label(head, "Kelola daftar produk dan persediaan toko.", 10, MUTED, bg=BG).pack(side="left")
        self.button(head, "＋ Tambah Produk", self.product_form).pack(side="right")
        panel = self.panel(self.content)
        panel.pack(fill="both", expand=True)
        searchrow = tk.Frame(panel, bg=WHITE)
        searchrow.pack(fill="x", pady=(0, 12))
        self.product_search = self.entry(searchrow)
        self.product_search.pack(side="left", fill="x", expand=True, ipady=8)
        self.product_search.bind("<KeyRelease>", lambda e: self.load_products())
        self.button(searchrow, "Edit", self.edit_product, color="#475569").pack(side="left", padx=5)
        self.button(searchrow, "Hapus", self.delete_product, color=RED).pack(side="left")
        self.button(searchrow, "Tambah Stok", self.restock_product, color=GREEN).pack(side="left", padx=5)
        self.products_tree = ttk.Treeview(panel, columns=("sku", "name", "category", "price", "stock", "updated"),
                                          show="headings")
        for c, t, w in [("sku", "Kode Produk", 120), ("name", "Nama Produk", 260),
                        ("category", "Kategori", 150), ("price", "Harga Jual", 140),
                        ("stock", "Stok", 80), ("updated", "Terakhir Diperbarui", 180)]:
            self.products_tree.heading(c, text=t); self.products_tree.column(c, width=w, anchor="w")
        self.products_tree.pack(fill="both", expand=True)
        self.load_products()

    def load_products(self):
        if not hasattr(self, "products_tree") or not self.products_tree.winfo_exists():
            return
        for x in self.products_tree.get_children():
            self.products_tree.delete(x)
        term = self.product_search.get().strip()
        for r in self.db.query("SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY name",
                               (f"%{term}%", f"%{term}%")):
            self.products_tree.insert("", "end", iid=str(r["id"]),
                values=(r["sku"] or "-", r["name"], r["category"], money(r["price"]), r["stock"], r["updated_at"]))

    def product_form(self, product=None):
        win = tk.Toplevel(self)
        win.title("Tambah Produk" if product is None else "Edit Produk")
        win.configure(bg=WHITE)
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        box = tk.Frame(win, bg=WHITE, padx=25, pady=22)
        box.pack(fill="both", expand=True)
        self.label(box, "Form Produk", 17, NAVY, True).pack(anchor="w", pady=(0, 15))
        fields = {}
        defaults = {"sku": "", "name": "", "category": "Umum", "price": "0", "stock": "0"}
        if product:
            defaults = {k: str(product[k] if product[k] is not None else "") for k in defaults}
        for key, caption in [("sku", "Kode Produk / SKU"), ("name", "Nama Produk"),
                             ("category", "Kategori"), ("price", "Harga Jual (angka)"),
                             ("stock", "Stok Awal")]:
            self.label(box, caption, 9, MUTED, True).pack(anchor="w", pady=(7, 4))
            e = self.entry(box)
            e.pack(fill="x", ipady=6)
            e.insert(0, defaults[key])
            fields[key] = e
        def save():
            try:
                name = fields["name"].get().strip()
                sku = fields["sku"].get().strip() or None
                category = fields["category"].get().strip() or "Umum"
                price = int(fields["price"].get())
                stock = int(fields["stock"].get())
                if not name or price < 0 or stock < 0:
                    raise ValueError()
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                if product:
                    self.db.execute("UPDATE products SET sku=?,name=?,category=?,price=?,stock=?,updated_at=? WHERE id=?",
                                    (sku, name, category, price, stock, now, product["id"]))
                else:
                    self.db.execute("INSERT INTO products(sku,name,category,price,stock,updated_at) VALUES(?,?,?,?,?,?)",
                                    (sku, name, category, price, stock, now))
                win.destroy()
                if self.current_page == "Produk & Stok":
                    self.load_products()
                messagebox.showinfo("Berhasil", "Data produk berhasil disimpan.")
            except sqlite3.IntegrityError:
                messagebox.showerror("Kode duplikat", "Kode produk sudah digunakan.")
            except ValueError:
                messagebox.showerror("Data tidak valid", "Isi nama, harga, dan stok dengan benar. Harga/stok harus angka positif.")
        self.button(box, "SIMPAN PRODUK", save, GREEN).pack(fill="x", pady=(18, 0))
        win.update_idletasks()
        win.geometry(f"390x{win.winfo_reqheight()}")

    def selected_product(self):
        sel = self.products_tree.selection()
        if not sel:
            messagebox.showinfo("Pilih produk", "Pilih salah satu produk terlebih dahulu.")
            return None
        return self.db.one("SELECT * FROM products WHERE id=?", (int(sel[0]),))

    def edit_product(self):
        p = self.selected_product()
        if p:
            self.product_form(p)

    def delete_product(self):
        p = self.selected_product()
        if p and messagebox.askyesno("Hapus produk", f"Hapus produk {p['name']}?"):
            self.db.execute("DELETE FROM products WHERE id=?", (p["id"],))
            self.load_products()

    def restock_product(self):
        p = self.selected_product()
        if not p:
            return
        qty = simpledialog.askinteger("Tambah stok", f"Jumlah stok tambahan untuk {p['name']}:",
                                         parent=self, minvalue=1)
        if qty:
            self.db.execute("UPDATE products SET stock=stock+?, updated_at=? WHERE id=?",
                            (qty, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), p["id"]))
            self.load_products()
            messagebox.showinfo("Berhasil", "Stok berhasil diperbarui.")

    # ---------------- REPORTS ----------------
    def page_reports(self):
        filterbox = self.panel(self.content, 16, 14)
        filterbox.pack(fill="x", pady=(0, 14))
        self.label(filterbox, "Filter Laporan Penjualan", 13, NAVY, True).pack(anchor="w", pady=(0, 10))
        row = tk.Frame(filterbox, bg=WHITE)
        row.pack(fill="x")
        self.label(row, "Dari tanggal", 9, MUTED, True).pack(side="left")
        self.date_from = self.entry(row); self.date_from.pack(side="left", padx=(8, 15), ipady=6)
        self.date_from.insert(0, date.today().replace(day=1).isoformat())
        self.label(row, "Sampai tanggal", 9, MUTED, True).pack(side="left")
        self.date_to = self.entry(row); self.date_to.pack(side="left", padx=(8, 15), ipady=6)
        self.date_to.insert(0, date.today().isoformat())
        self.label(row, "Metode", 9, MUTED, True).pack(side="left")
        self.report_method = ttk.Combobox(row, values=["Semua", "Tunai", "Transfer", "QRIS", "Debit"],
                                          state="readonly", width=12)
        self.report_method.set("Semua"); self.report_method.pack(side="left", padx=8)
        self.button(row, "Terapkan Filter", self.load_reports).pack(side="left", padx=5)
        self.button(row, "Bulan Ini", self.filter_this_month, color="#475569").pack(side="left")
        summary = tk.Frame(self.content, bg=BG)
        summary.pack(fill="x", pady=(0, 14))
        self.report_count = tk.StringVar(value="0 transaksi")
        self.report_total = tk.StringVar(value="Rp 0")
        self.report_discount = tk.StringVar(value="Rp 0")
        for i, (title, var) in enumerate([("Jumlah Transaksi", self.report_count),
                                          ("Total Penjualan", self.report_total),
                                          ("Total Diskon", self.report_discount)]):
            c = self.panel(summary, 15, 12)
            c.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 10, 0))
            summary.grid_columnconfigure(i, weight=1)
            self.label(c, title, 9, MUTED, True).pack(anchor="w")
            tk.Label(c, textvariable=var, bg=WHITE, fg=NAVY,
                     font=("Segoe UI", 17, "bold")).pack(anchor="w", pady=(6, 0))
        panel = self.panel(self.content)
        panel.pack(fill="both", expand=True)
        actions = tk.Frame(panel, bg=WHITE)
        actions.pack(fill="x", pady=(0, 10))
        self.label(actions, "Riwayat Transaksi", 13, NAVY, True).pack(side="left")
        self.button(actions, "Ekspor Excel", self.export_excel, color=GREEN).pack(side="right", padx=(7, 0))
        self.button(actions, "Ekspor PDF", self.export_pdf, color=BLUE).pack(side="right")
        self.report_tree = ttk.Treeview(panel, columns=("invoice", "date", "cashier", "method", "subtotal", "discount", "total"),
                                        show="headings")
        for c, t, w in [("invoice", "No. Struk", 155), ("date", "Tanggal", 155),
                        ("cashier", "Kasir", 120), ("method", "Metode", 90),
                        ("subtotal", "Subtotal", 120), ("discount", "Diskon", 100), ("total", "Total", 130)]:
            self.report_tree.heading(c, text=t); self.report_tree.column(c, width=w, anchor="w")
        self.report_tree.pack(fill="both", expand=True)
        self.report_tree.bind("<Double-1>", self.view_receipt)
        self.load_reports()

    def filter_this_month(self):
        self.date_from.delete(0, "end")
        self.date_from.insert(0, date.today().replace(day=1).isoformat())
        self.date_to.delete(0, "end")
        self.date_to.insert(0, date.today().isoformat())
        self.report_method.set("Semua")
        self.load_reports()

    def report_data(self):
        start = self.date_from.get().strip()
        end = self.date_to.get().strip()
        try:
            datetime.strptime(start, "%Y-%m-%d")
            datetime.strptime(end, "%Y-%m-%d")
            if start > end:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Tanggal tidak valid", "Gunakan format YYYY-MM-DD dan pastikan tanggal awal tidak melewati tanggal akhir.")
            return None
        method = self.report_method.get()
        sql = "SELECT * FROM sales WHERE date(sale_date) BETWEEN ? AND ?"
        params = [start, end]
        if method != "Semua":
            sql += " AND payment_method=?"
            params.append(method)
        sql += " ORDER BY sale_date DESC"
        return self.db.query(sql, tuple(params))

    def load_reports(self):
        rows = self.report_data()
        if rows is None:
            return
        for x in self.report_tree.get_children():
            self.report_tree.delete(x)
        for r in rows:
            self.report_tree.insert("", "end", iid=str(r["id"]),
                values=(r["invoice"], r["sale_date"], r["cashier"], r["payment_method"],
                        money(r["subtotal"]), money(r["discount"]), money(r["total"])))
        self.report_count.set(f"{len(rows)} transaksi")
        self.report_total.set(money(sum(r["total"] for r in rows)))
        self.report_discount.set(money(sum(r["discount"] for r in rows)))

    def view_receipt(self, event=None):
        sel = self.report_tree.selection()
        if not sel:
            return
        sale = self.db.one("SELECT * FROM sales WHERE id=?", (int(sel[0]),))
        items = self.db.query("SELECT * FROM sale_items WHERE sale_id=?", (sale["id"],))
        text = self.receipt_text(sale["invoice"], sale["sale_date"],
             [dict(name=x["product_name"], qty=x["qty"], price=x["price"], line_total=x["line_total"]) for x in items],
             sale["subtotal"], sale["discount"], sale["total"], sale["paid"], sale["change_amount"])
        win = tk.Toplevel(self); win.title("Detail Struk"); win.geometry("480x650")
        preview = tk.Text(win, font=("Consolas", 10), padx=18, pady=18, wrap="none")
        preview.pack(fill="both", expand=True)
        preview.insert("1.0", text); preview.configure(state="disabled")
        def save_print():
            path = APP_DIR / f"struk_{sale['invoice']}.txt"
            path.write_text(text, encoding="utf-8")
            try:
                if sys.platform.startswith("win"): os.startfile(str(path))
                elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
                else: subprocess.Popen(["xdg-open", str(path)])
            except Exception as e:
                messagebox.showerror("Gagal", str(e))
        self.button(win, "BUKA STRUK UNTUK CETAK", save_print).pack(fill="x", padx=12, pady=10)

    def export_excel(self):
        rows = self.report_data()
        if rows is None:
            return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Modul belum tersedia", "Pasang modul Excel dengan perintah:\npython -m pip install openpyxl")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                 filetypes=[("Excel Workbook", "*.xlsx")], initialfile="laporan_penjualan.xlsx")
        if not path:
            return
        wb = Workbook(); ws = wb.active; ws.title = "Penjualan"
        ws.append([STORE_NAME]); ws.append(["LAPORAN PENJUALAN"])
        ws.append(["Periode", self.date_from.get(), "s.d.", self.date_to.get()])
        ws.append(["No. Struk", "Tanggal", "Kasir", "Metode", "Subtotal", "Diskon", "Total", "Dibayar", "Kembalian"])
        for r in rows:
            ws.append([r["invoice"], r["sale_date"], r["cashier"], r["payment_method"],
                       r["subtotal"], r["discount"], r["total"], r["paid"], r["change_amount"]])
        for cell in ws[4]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1D4ED8")
            cell.alignment = Alignment(horizontal="center")
        for col in range(1, 10):
            ws.column_dimensions[get_column_letter(col)].width = [22, 22, 18, 14, 16, 14, 16, 16, 16][col-1]
        ws.freeze_panes = "A5"
        wb.save(path)
        messagebox.showinfo("Ekspor berhasil", f"Laporan Excel berhasil disimpan:\n{path}")

    def export_pdf(self):
        rows = self.report_data()
        if rows is None:
            return
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet
        except ImportError:
            messagebox.showerror("Modul belum tersedia", "Pasang modul PDF dengan perintah:\npython -m pip install reportlab")
            return
        path = filedialog.asksaveasfilename(defaultextension=".pdf",
                 filetypes=[("PDF", "*.pdf")], initialfile="laporan_penjualan.pdf")
        if not path:
            return
        doc = SimpleDocTemplate(path, pagesize=landscape(A4), rightMargin=28, leftMargin=28, topMargin=28, bottomMargin=28)
        styles = getSampleStyleSheet()
        data = [["No. Struk", "Tanggal", "Kasir", "Metode", "Subtotal", "Diskon", "Total"]]
        for r in rows:
            data.append([r["invoice"], r["sale_date"], r["cashier"], r["payment_method"],
                         money(r["subtotal"]), money(r["discount"]), money(r["total"])])
        table = Table(data, repeatRows=1, colWidths=[105, 115, 85, 65, 100, 90, 100])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1D4ED8")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE", (0,0), (-1,-1), 8),
            ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
            ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7)
        ]))
        story = [Paragraph(STORE_NAME, styles["Title"]),
                 Paragraph("Laporan Penjualan", styles["Heading2"]),
                 Paragraph(f"Periode: {self.date_from.get()} s.d. {self.date_to.get()}", styles["Normal"]),
                 Spacer(1, 14), table,
                 Spacer(1, 12),
                 Paragraph(f"Jumlah transaksi: {len(rows)} | Total penjualan: {money(sum(r['total'] for r in rows))}",
                           styles["Normal"])]
        doc.build(story)
        messagebox.showinfo("Ekspor berhasil", f"Laporan PDF berhasil disimpan:\n{path}")

    def on_close(self):
        try:
            self.db.close()
        finally:
            self.destroy()


if __name__ == "__main__":
    app = KasirApp()
    app.mainloop()
