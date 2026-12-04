"""
Главная страница — список заказов.
"""
import os
import customtkinter as ctk
from tkinter import ttk
import tkinter as tk
from datetime import datetime
from db.database import get_session
from db.models import Order
from binding_types import binding_code_to_label


class OrdersPage(ctk.CTkFrame):
    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.app = app
        self._sort_col = "created"
        self._sort_asc = False
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._reload())
        self._syncing_tree_scroll = False
        self._pitstop_icons = self._create_pitstop_icons()
        self._build()
        self._reload()

    def _create_pitstop_icons(self):
        from PIL import Image, ImageDraw, ImageTk

        width, height = 80, 20
        x_offset = (width - height) // 2
        images = {}

        red = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(red).ellipse(
            (x_offset + 2, 2, x_offset + 18, 18), fill="#e53935"
        )
        images["🔴"] = ImageTk.PhotoImage(red, master=self)

        warning = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(warning)
        draw.polygon(
            (
                (x_offset + 10, 1),
                (x_offset + 19, 18),
                (x_offset + 1, 18),
            ),
            fill="#ffc107",
            outline="#b7791f",
        )
        draw.line((x_offset + 10, 6, x_offset + 10, 12), fill="#4a3900", width=2)
        draw.ellipse((x_offset + 9, 14, x_offset + 11, 16), fill="#4a3900")
        images["⚠️"] = ImageTk.PhotoImage(warning, master=self)

        green = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(green)
        draw.ellipse((x_offset + 2, 2, x_offset + 18, 18), fill="#43a047")
        draw.line((x_offset + 6, 10, x_offset + 9, 13), fill="white", width=2)
        draw.line((x_offset + 9, 13, x_offset + 15, 7), fill="white", width=2)
        images["✅"] = ImageTk.PhotoImage(green, master=self)
        return images

    def _build(self):
        # Верхняя панель
        top = ctk.CTkFrame(self, corner_radius=0, height=52)
        top.pack(fill="x", side="top")
        top.pack_propagate(False)

        ctk.CTkLabel(
            top, text="ЗАКАЗЫ",
            font=("JetBrains Mono", 10),
        ).pack(side="left", padx=(20, 16), pady=14)

        ctk.CTkEntry(
            top, textvariable=self._search_var,
            placeholder_text="Поиск по номеру или названию...",
            font=("JetBrains Mono", 12),
            width=300, height=32,
        ).pack(side="left", pady=10)

        self._count_lbl = ctk.CTkLabel(
            top, text="",
            font=("JetBrains Mono", 11),
        )
        self._count_lbl.pack(side="right", padx=20)

        ctk.CTkButton(
            top, text="↺", width=32, height=32,
            font=("Arial", 16),
            command=self._reload,
        ).pack(side="right", padx=(0, 8), pady=10)

        # Таблица — адаптируем цвета под текущую тему
        table_frame = ctk.CTkFrame(self, corner_radius=0)
        table_frame.pack(fill="both", expand=True)

        is_dark = ctk.get_appearance_mode().lower() == "dark"
        bg      = "#1a1a1a" if is_dark else "#f0f0f0"
        fg      = "#e8e8e8" if is_dark else "#1a1a1a"
        sel_bg  = "#3a3a3a" if is_dark else "#c8e6c9"
        hdr_bg  = "#242424" if is_dark else "#e0e0e0"

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Orders.Treeview",
            background=bg, foreground=fg,
            rowheight=40, fieldbackground=bg,
            font=("JetBrains Mono", 12),
            borderwidth=0,
        )
        style.layout("Orders.Treeview", [
            ("Treeview.padding", {
                "sticky": "nswe",
                "children": [("Treeview.treearea", {"sticky": "nswe"})],
            })
        ])
        style.configure(
            "Orders.Treeview.Heading",
            background=hdr_bg, foreground=fg,
            relief="flat", font=("JetBrains Mono", 10),
        )
        style.map(
            "Orders.Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", "#c8f135" if is_dark else "#1b5e20")],
        )
        style.map("Orders.Treeview.Heading",
                  background=[("active", sel_bg)])

        self.vsb = ttk.Scrollbar(table_frame, orient="vertical")
        self.vsb.pack(side="right", fill="y")

        left_cols = (
            "number", "name", "folder", "description",
            "format", "binding", "status",
        )
        self.tree = ttk.Treeview(
            table_frame, columns=left_cols, show="headings",
            style="Orders.Treeview",
            selectmode="browse",
        )

        headers = {
            "number":      ("№",              70,  "center"),
            "name":        ("Название",       130, "w"),
            "folder":      ("P:\\",            180, "w"),
            "description": ("Описание заказа",150, "w"),
            "format":      ("Формат",         100, "center"),
            "binding":     ("Скрепление",     130, "center"),
            "status":      ("Мониторинг",     130, "center"),
        }
        for col, (label, width, anchor) in headers.items():
            self.tree.heading(col, text=label,
                              command=lambda c=col: self._sort_by(c))
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=(col in ("name", "folder")))           ##stretch=(col == "name")) ширина колонки "Название" и "P:\" будет растягиваться при изменении размера окна

        danger = "#ff5555" if is_dark else "#c62828"
        even   = "#1e1e1e" if is_dark else "#fafafa"
        odd    = "#1a1a1a" if is_dark else "#f0f0f0"
        self.tree.tag_configure("monitoring", foreground=danger)
        self.tree.tag_configure("even", background=even)
        self.tree.tag_configure("odd",  background=odd)

        self.pitstop_tree = ttk.Treeview(
            table_frame, columns=("created",), show="tree headings",
            style="Orders.Treeview", selectmode="browse",
        )
        self.pitstop_tree.heading(
            "#0", text="PitStop", command=lambda: self._sort_by("pitstop")
        )
        self.pitstop_tree.column(
            "#0", width=80, minwidth=80, stretch=False, anchor="center"
        )
        self.pitstop_tree.heading(
            "created", text="Создан", command=lambda: self._sort_by("created")
        )
        self.pitstop_tree.column(
            "created", width=150, minwidth=150, stretch=False, anchor="center"
        )
        self.pitstop_tree.tag_configure("monitoring", foreground=danger)
        self.pitstop_tree.tag_configure("even", background=even)
        self.pitstop_tree.tag_configure("odd",  background=odd)

        self.pitstop_tree.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.configure(
            yscrollcommand=lambda first, last: self._sync_tree_scroll(
                self.tree, first, last
            )
        )
        self.pitstop_tree.configure(
            yscrollcommand=lambda first, last: self._sync_tree_scroll(
                self.pitstop_tree, first, last
            )
        )
        self.vsb.configure(command=self._scroll_trees)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Return>",   self._on_double_click)
        self.pitstop_tree.bind("<Double-1>", self._on_double_click)
        self.pitstop_tree.bind("<Return>", self._on_double_click)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sync_selection(self.tree), add="+")
        self.pitstop_tree.bind(
            "<<TreeviewSelect>>",
            lambda e: self._sync_selection(self.pitstop_tree),
            add="+",
        )
        # Отдельная обработка клика по колонке "Мониторинг" — работает
        # как кнопка-переключатель, не открывая сам заказ.
        self.tree.bind("<Button-1>", self._on_click, add="+")

        # Статус-бар
        self._status_bar = ctk.CTkLabel(
            self, text="", font=("JetBrains Mono", 10),
            anchor="w", corner_radius=0, height=22,
        )
        self._status_bar.pack(fill="x", side="bottom")

    def _reload(self, *_):
        query = self._search_var.get().strip().lower()
        session = get_session()
        try:
            orders = session.query(Order).all()
        finally:
            session.close()

        if query:
            orders = [o for o in orders
                      if query in str(o.number)
                      or query in (o.name or "").lower()]

        pitstop_statuses = {o.id: self._pitstop_status(o) for o in orders}
        rev = not self._sort_asc
        if self._sort_col == "number":
            orders.sort(key=lambda o: o.number, reverse=rev)
        elif self._sort_col == "name":
            orders.sort(key=lambda o: (o.name or "").lower(), reverse=rev)
        elif self._sort_col == "folder":
            orders.sort(key=lambda o: self._folder_display(o).lower(), reverse=rev)
        elif self._sort_col == "description":
            orders.sort(key=lambda o: (o.description or "").lower(), reverse=rev)
        elif self._sort_col == "format":
            orders.sort(key=lambda o: (o.width or 0, o.height or 0), reverse=rev)
        elif self._sort_col == "binding":
            orders.sort(key=lambda o: binding_code_to_label(o.binding).lower(), reverse=rev)
        elif self._sort_col == "created":
            orders.sort(key=lambda o: o.created or datetime.min, reverse=rev)
        elif self._sort_col == "status":
            orders.sort(key=lambda o: o.monitoring, reverse=rev)
        elif self._sort_col == "pitstop":
            orders.sort(key=lambda o: pitstop_statuses[o.id], reverse=rev)

        self.tree.delete(*self.tree.get_children())
        self.pitstop_tree.delete(*self.pitstop_tree.get_children())
        for i, o in enumerate(orders):
            if o.monitoring:
                tag = ("monitoring",)
            else:
                tag = ("even",) if i % 2 == 0 else ("odd",)

            fmt = f"{o.width}×{o.height}" if o.width and o.height else "—"
            created = o.created.strftime("%d.%m.%Y %H:%M") if o.created else "—"
            folder = self._folder_display(o)
            self.tree.insert(
                "", "end", iid=str(o.id),
                values=(
                    f"{o.number:04d}",
                    o.name or "",
                    folder,
                    o.description or "—",
                    fmt,
                    binding_code_to_label(o.binding) or "—",
                    "⬤  ВКЛ" if o.monitoring else "○  ВЫКЛ",
                ),
                tags=tag,
            )
            self.pitstop_tree.insert(
                "", "end", iid=str(o.id),
                text="",
                image=self._pitstop_icons.get(pitstop_statuses[o.id]) or "",
                values=(created,),
                tags=tag,
            )

        n = len(orders)
        self._count_lbl.configure(text=f"{n} заказов")
        self._status_bar.configure(text=f"  Загружено: {n}")

    def _sync_tree_scroll(self, source, first, last):
        self.vsb.set(first, last)
        if self._syncing_tree_scroll:
            return
        self._syncing_tree_scroll = True
        target = self.pitstop_tree if source is self.tree else self.tree
        target.yview_moveto(first)
        self._syncing_tree_scroll = False

    def _scroll_trees(self, *args):
        self.tree.yview(*args)
        self.pitstop_tree.yview(*args)

    def _sync_selection(self, source):
        target = self.pitstop_tree if source is self.tree else self.tree
        selection = source.selection()
        if target.selection() != selection:
            if selection:
                target.selection_set(selection)
            else:
                target.selection_remove(target.selection())
            if selection:
                target.focus(selection[0])

    @staticmethod
    def _folder_display(order: Order) -> str:
        """Возвращает имя папки заказа в формате для колонки P:\\."""
        folder_path = (order.folder_path or "").rstrip("\\/")
        if not folder_path:
            return "—"
        folder_name = os.path.basename(folder_path)
        return f"{folder_name}\\" if folder_name else "—"

    @staticmethod
    def _pitstop_status(order: Order) -> str:
        """Returns the indicator for the newest PitStop preflight report."""
        folder_path = (order.folder_path or "").rstrip("\\/")
        if not folder_path:
            return ""

        from services.pitstop_parser import list_pitstop_reports_for_order

        reports = list_pitstop_reports_for_order(os.path.basename(folder_path))
        if not reports:
            return ""

        latest = reports[0]
        if latest["errors"]:
            return "🔴"
        if latest["warnings"]:
            return "⚠️"
        return "✅"

    def _on_click(self, event):
        """
        Клик по колонке "Мониторинг" работает как кнопка-переключатель
        (Treeview не поддерживает встроенные виджеты в ячейках — стиль
        кнопки имитируется цветом/значком, но переключение по клику
        работает по-настоящему).
        """
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        row = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)
        if not row:
            return
        try:
            col_index = int(col.replace("#", "")) - 1
            col_name = self.tree["columns"][col_index]
        except (ValueError, IndexError):
            return
        if col_name != "status":
            return
        self._toggle_monitoring(int(row))
        return "break"  # не даём клику дальше выделять/открывать заказ

    def _toggle_monitoring(self, order_id: int):
        session = get_session()
        try:
            o = session.get(Order, order_id)
            if not o:
                return
            o.monitoring = not o.monitoring
            new_state = o.monitoring
            folder_path = o.folder_path
            session.commit()
        finally:
            session.close()

        from services.monitor_manager import MonitorManager
        import os as _os
        if new_state:
            if folder_path and _os.path.isdir(_os.path.join(folder_path, "in")):
                MonitorManager().start_order(order_id, folder_path, callback=None)
            else:
                # Папки нет — включать мониторинг бессмысленно, откатываем
                session2 = get_session()
                try:
                    o2 = session2.get(Order, order_id)
                    o2.monitoring = False
                    session2.commit()
                finally:
                    session2.close()
        else:
            MonitorManager().stop_order(order_id)

        self._reload()

    def _sort_by(self, col: str):
        if self._sort_col == col:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_col = col
            self._sort_asc = True
        self._reload()

    def _on_double_click(self, event=None):
        source = event.widget if event and event.widget in (
            self.tree, self.pitstop_tree
        ) else self.tree
        sel = source.selection()
        if not sel:
            return
        row_id = int(sel[0])
        # iid = order.id, но нам нужен number из значений строки
        values = self.tree.item(sel[0], "values")
        try:
            order_number = int(values[0])  # первая колонка = номер
        except (IndexError, ValueError):
            order_number = None
        self.app.show_order(order_id=row_id, order_number=order_number)