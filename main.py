import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import math

# Импортируем наши собственные модули с алгоритмами отсечения
from midpoint import midpoint_clip
from cyrus_beck import cyrus_beck_clip

# ==========================================
# ЦВЕТОВАЯ ПАЛИТРА ПРИЛОЖЕНИЯ
# ==========================================
COLOR_BG = "#FAFAFA"  # Светло-серый фон холста (не бьет по глазам)
COLOR_GRID = "#D0D0D0"  # Цвет координатной сетки
COLOR_AXIS = "#888888"  # Цвет осей X и Y
COLOR_WINDOW = "#27AE60"  # Зеленый цвет отсекающего окна/многоугольника
COLOR_ORIGINAL = "#E74C3C"  # Красный цвет исходных (неотсеченных) отрезков
COLOR_CLIPPED = "#0055FF"  # Ярко-синий цвет видимых частей отрезков


def read_input(filename):
    """
    Читает входной файл и парсит данные.
    Формат файла:
    1-я строка: n (количество отрезков)
    n строк: X1 Y1 X2 Y2 (координаты отрезков)
    строка: Xmin Ymin Xmax Ymax (координаты отсекающего окна)
    [НОВОЕ] Если в файле есть данные дальше, они читаются как выпуклый многоугольник:
    строка: m (количество вершин многоугольника)
    m строк: X Y (координаты вершин)
    """
    # Открываем файл. utf-8-sig нужен, чтобы корректно прочитать файл,
    # если он сохранен в Блокноте с BOM-маркером (невидимый символ в начале файла).
    with open(filename, "r", encoding="utf-8-sig") as f:
        # Читаем все непустые строки, убирая пробелы по краям
        lines = [ln.strip() for ln in f if ln.strip()]

    # Первая строка - количество отрезков
    n = int(lines[0])
    if len(lines) < n + 2:
        raise ValueError("Недостаточно строк во входном файле")

    segments = []
    # Читаем ровно n строк с координатами отрезков
    for i in range(1, n + 1):
        parts = list(map(float, lines[i].split()))
        if len(parts) != 4:
            raise ValueError(f"Строка {i + 1}: ожидалось 4 числа")
        # Сохраняем как кортеж (x1, y1, x2, y2)
        segments.append(tuple(parts))

    # Читаем координаты отсекающего окна
    wx = list(map(float, lines[n + 1].split()))
    if len(wx) != 4:
        raise ValueError("Строка окна: ожидалось 4 числа")
    xmin, ymin, xmax, ymax = wx

    # Проверка на корректность окна (минимумы должны быть меньше максимумов)
    if xmin >= xmax or ymin >= ymax:
        raise ValueError("Неверное окно: min должен быть < max")

    # Читаем многоугольник для Части 2 (если он есть в файле)
    polygon = []
    if len(lines) > n + 2:
        m = int(lines[n + 2])
        if len(lines) < n + 3 + m:
            raise ValueError("Недостаточно строк для вершин многоугольника")

        for j in range(m):
            parts = list(map(float, lines[n + 3 + j].split()))
            if len(parts) != 2:
                raise ValueError(f"Строка вершины {j + 1}: ожидалось 2 числа")
            polygon.append((parts[0], parts[1]))

        # Проверка обхода (чтобы был против часовой стрелки CCW)
        # Для алгоритма Сайруса-Бека критически важно, чтобы вершины шли по часовой
        # или против часовой, иначе он отсечет неправильную часть.
        # Вычисляем площадь
        area = 0.0
        for k in range(m):
            x1_p, y1_p = polygon[k]
            x2_p, y2_p = polygon[(k + 1) % m]
            area += (x1_p * y2_p - x2_p * y1_p)

        # Если площадь отрицательная, значит обход по часовой стрелке.
        # Разворачиваем список, чтобы алгоритм работал корректно.
        if area < 0:
            polygon.reverse()

    # Возвращаем теперь еще и polygon
    return segments, (xmin, ymin, xmax, ymax), polygon


def nice_step(span):
    """
    Вычисляет 'красивый' шаг для сетки (1, 2, 5, 10, 20, 50 и т.д.),
    чтобы подписи осей не были похожи на 13.7248, а были круглыми числами.
    """
    raw_step = span / 10.0  # Хотим примерно 10 делений на экран
    # Находим порядок числа (например, для 13.7 это будет 10)
    mag = 10 ** math.floor(math.log10(raw_step))
    # Нормируем шаг относительно порядка (13.7 / 10 = 1.37)
    norm_step = raw_step / mag

    # Округляем до ближайшего "красивого" значения
    if norm_step <= 1.5:
        return 1 * mag
    elif norm_step <= 3:
        return 2 * mag
    elif norm_step <= 7:
        return 5 * mag
    else:
        return 10 * mag


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("ЛР5 — Отсечение отрезков (Вариант 12)")
        self.root.geometry("1300x750")
        self.root.configure(bg="#F0F0F0")

        # Переменные для хранения загруженных данных
        self.segments = []
        self.window = None
        self.polygon = []  # [НОВОЕ] Теперь тут хранится многоугольник
        self._resize_job = None  # Для оптимизации перерисовки при ресайзе

        # Настройка современных стилей для виджетов ttk
        style = ttk.Style()
        style.theme_use('clam')  # Тема clam выглядит лучше стандартной
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("TLabel", font=("Segoe UI", 10), background="#F0F0F0")
        style.configure("TLabelframe", background="#F0F0F0")
        style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))

        self._build_ui()

    def _build_ui(self):
        """Создает графический интерфейс (кнопки, панели, холсты)."""
        # --- Верхняя панель (Toolbar) ---
        top_bar = tk.Frame(self.root, bg="#FFFFFF", height=50)
        top_bar.pack(side=tk.TOP, fill=tk.X, pady=(0, 5))
        top_bar.pack_propagate(False)  # Запрещаем панели сжиматься под размер кнопок

        # Кнопка загрузки файла
        btn_load = ttk.Button(top_bar, text="📁 Загрузить файл", command=self.on_load)
        btn_load.pack(side=tk.LEFT, padx=15, pady=10)

        # Текст статуса (что загружено)
        self.status = ttk.Label(top_bar, text="Файл не загружен", font=("Segoe UI", 10, "italic"))
        self.status.pack(side=tk.LEFT, padx=10)

        # Легенда (справа)
        legend_frame = tk.Frame(top_bar, bg="#FFFFFF")
        legend_frame.pack(side=tk.RIGHT, padx=15)
        # [НОВОЕ] Изменили текст легенды, так как теперь это может быть не только окно, но и многоугольник
        self._add_legend_item(legend_frame, COLOR_WINDOW, "Фигура (Окно/Многоуг.)")
        self._add_legend_item(legend_frame, COLOR_ORIGINAL, "Исходные")
        self._add_legend_item(legend_frame, COLOR_CLIPPED, "Видимые")

        # --- Основная область (два холста рядом) ---
        # PanedWindow позволяет пользователю перетаскивать границу между холстами
        panes = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        panes.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        # Левая часть (Алгоритм средней точки)
        left_frame = ttk.Labelframe(panes, text="Часть 1: Алгоритм средней точки")
        panes.add(left_frame, weight=1)  # weight=1 значит, что при растяжении окна он будет расти
        self.canvas1 = tk.Canvas(left_frame, bg=COLOR_BG, highlightthickness=0)
        self.canvas1.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Правая часть (Алгоритм Сайруса-Бека)
        right_frame = ttk.Labelframe(panes, text="Часть 2: Алгоритм Сайруса-Бека")
        panes.add(right_frame, weight=1)
        self.canvas2 = tk.Canvas(right_frame, bg=COLOR_BG, highlightthickness=0)
        self.canvas2.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Привязываем событие изменения размера холста к перерисовке
        self.canvas1.bind("<Configure>", self._on_resize)
        self.canvas2.bind("<Configure>", self._on_resize)

    def _add_legend_item(self, parent, color, text):
        """Вспомогательный метод для создания цветного квадратика с подписью."""
        frame = tk.Frame(parent, bg="#FFFFFF")
        frame.pack(side=tk.LEFT, padx=8)
        tk.Canvas(frame, width=20, height=12, bg=color, highlightthickness=0).pack(side=tk.LEFT, padx=(0, 5))
        tk.Label(frame, text=text, bg="#FFFFFF", font=("Segoe UI", 9)).pack(side=tk.LEFT)

    def _on_resize(self, _event):
        """
        Дебаунсер (Anti-flood). Если пользователь тянет за край окна,
        событие <Configure> срабатывает десятки раз в секунду.
        Мы откладываем перерисовку на 80 мс, чтобы не повесить процессор.
        """
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(80, self._do_resize)

    def _do_resize(self):
        """Вызывается после того, как пользователь закончил менять размер окна."""
        self._resize_job = None
        self.redraw()

    def on_load(self):
        """Обработчик нажатия кнопки 'Загрузить файл'."""
        path = filedialog.askopenfilename(
            title="Выберите файл",
            filetypes=[("Text", "*.txt"), ("All", "*.*")],
        )
        if not path:
            return  # Пользователь нажал "Отмена"

        try:
            # [НОВОЕ] Читаем данные из файла (теперь возвращает 3 значения)
            self.segments, self.window, self.polygon = read_input(path)
            xmin, ymin, xmax, ymax = self.window

            # [НОВОЕ] Если в файле не было многоугольника (старый формат),
            # то для Сайруса-Бека используем само окно.
            if not self.polygon:
                self.polygon = [
                    (xmin, ymin), (xmax, ymin),
                    (xmax, ymax), (xmin, ymax),
                ]

            self.status.config(text=f"✅ Загружено отрезков: {len(self.segments)}", font=("Segoe UI", 10, "normal"))
            self.redraw()
        except Exception as e:
            # Если файл битый или не того формата - показываем окошко с ошибкой
            messagebox.showerror("Ошибка", str(e))

    def redraw(self):
        """Вызывает перерисовку для обоих холстов."""
        if not self.segments or not self.window:
            return
        self._draw(self.canvas1, part=1)
        self._draw(self.canvas2, part=2)

    def _draw(self, canvas, part):
        """
        Самая главная функция отрисовки.
        part=1 для левого холста (Midpoint), part=2 для правого (Cyrus-Beck).
        """
        canvas.delete("all")  # Очищаем холст перед новой отрисовкой
        canvas.update_idletasks()

        # Получаем текущие размеры холста в пикселях
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 50 or h < 50:
            return  # Защита от отрисовки, если окно еще не развернулось

        xmin, ymin, xmax, ymax = self.window

        # --- 1. РАСЧЕТ МАСШТАБА (Перевод мировых координат в экранные) ---
        # Находим минимальные и максимальные координаты среди всех точек,
        # чтобы влезть в экран.
        xs = [xmin, xmax] + [val for s in self.segments for val in (s[0], s[2])]
        ys = [ymin, ymax] + [val for s in self.segments for val in (s[1], s[3])]

        # Обязательно добавляем координаты многоугольника в расчет масштаба,
        # чтобы он не уехал за пределы экрана, если он больше окна.
        for px, py in self.polygon:
            xs.append(px)
            ys.append(py)

        mnx, mxx = min(xs), max(xs)
        mny, mxy = min(ys), max(ys)

        # Добавляем отступ (margin) 15% от размера, чтобы объекты не прилипали к краям
        margin = max(mxx - mnx, mxy - mny) * 0.15 + 10
        mnx -= margin
        mxx += margin
        mny -= margin
        mxy += margin

        span_x = max(mxx - mnx, 1e-9)  # 1e-9 защищает от деления на ноль
        span_y = max(mxy - mny, 1e-9)

        # Вычисляем коэффициент масштабирования (сколько пикселей в 1 мировой единице)
        scale = min(w / span_x, h / span_y) * 0.9
        # Находим центр координат
        cx, cy = (mnx + mxx) / 2, (mny + mxy) / 2

        # Функция-трансформер: превращает (x, y) из математики в (sx, sy) на экране
        def tx(x, y):
            # ВАЖНО: В Tkinter ось Y направлена ВНИЗ, а в математике ВВЕРХ.
            # Поэтому мы вычитаем (y - cy), чтобы перевернуть ось.
            return w / 2 + (x - cx) * scale, h / 2 - (y - cy) * scale

        # --- 2. ОТРИСОВКА СЕТКИ И ОСЕЙ ---
        step = nice_step(max(span_x, span_y))  # Вычисляем красивый шаг сетки

        # Рисуем вертикальные линии сетки (по X)
        gx = math.floor(mnx / step) * step
        while gx <= mxx:
            sx, _ = tx(gx, 0)
            if 0 < sx < w:  # Рисуем, только если линия влезает в экран
                canvas.create_line(sx, 0, sx, h, fill=COLOR_GRID, dash=(2, 4))
                # Подписи чисел внизу экрана (кроме нуля)
                if abs(gx) > 1e-6:
                    canvas.create_text(sx + 2, h - 10, text=f"{gx:g}", fill="#666", anchor="sw", font=("Segoe UI", 8))
            gx += step

        # Рисуем горизонтальные линии сетки (по Y)
        gy = math.floor(mny / step) * step
        while gy <= mxy:
            _, sy = tx(0, gy)
            if 0 < sy < h:
                canvas.create_line(0, sy, w, sy, fill=COLOR_GRID, dash=(2, 4))
                # Подписи чисел слева экрана
                if abs(gy) > 1e-6:
                    canvas.create_text(10, sy - 2, text=f"{gy:g}", fill="#666", anchor="w", font=("Segoe UI", 8))
            gy += step

        # Главные оси (X=0 и Y=0), если они попадают в поле зрения
        ox, oy = tx(0, 0)
        if 0 < oy < h:
            canvas.create_line(0, oy, w, oy, fill=COLOR_AXIS, width=1.5)
        if 0 < ox < w:
            canvas.create_line(ox, 0, ox, h, fill=COLOR_AXIS, width=1.5)

        # --- 3. ОТРИСОВКА ОТСЕКАЮЩЕЙ ФИГУРЫ (ЗЕЛЕНЫЙ) ---
        if part == 1:
            # [ЧАСТЬ 1] Рисуем прямоугольное ОКНО
            x1s, y1s = tx(xmin, ymax)
            x2s, y2s = tx(xmax, ymin)
            canvas.create_rectangle(x1s, y1s, x2s, y2s, outline=COLOR_WINDOW, width=2)
        else:
            #Рисуем МНОГОУГОЛЬНИК по точкам
            coords = []
            for vx, vy in self.polygon:
                sx, sy = tx(vx, vy)
                coords.extend([sx, sy])
            # create_polygon автоматически замыкает контур (соединяет последнюю точку с первой)
            canvas.create_polygon(coords, outline=COLOR_WINDOW, fill="", width=2)

        # --- 4. ОТРИСОВКА ИСХОДНЫХ ОТРЕЗКОВ (КРАСНЫЕ ПУНКТИРНЫЕ) ---
        for seg in self.segments:
            x1, y1, x2, y2 = seg
            # Проверка на вырожденный отрезок (точку).
            # Если начало и конец совпадают, Tkinter не сможет нарисовать линию,
            # поэтому рисуем маленький кружок.
            if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
                sx, sy = tx(x1, y1)
                canvas.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, outline=COLOR_ORIGINAL, fill=COLOR_ORIGINAL)
            else:
                sx1, sy1 = tx(x1, y1)
                sx2, sy2 = tx(x2, y2)
                canvas.create_line(sx1, sy1, sx2, sy2, fill=COLOR_ORIGINAL, width=2, dash=(6, 4))

        # --- 5. ОТСЕЧЕНИЕ И ОТРИСОВКА ВИДИМЫХ ЧАСТЕЙ (СИНИЕ) ---
        for seg in self.segments:
            x1, y1, x2, y2 = seg

            # Вызываем нужный алгоритм в зависимости от холста (part 1 или 2)
            if part == 1:
                pieces = midpoint_clip(x1, y1, x2, y2, xmin, ymin, xmax, ymax)
            else:
                # [НОВОЕ] Передаем многоугольник, загруженный из файла
                pieces = cyrus_beck_clip(x1, y1, x2, y2, self.polygon)

            # pieces - это список кортежей (px1, py1, px2, py2) - видимые куски
            for px1, py1, px2, py2 in pieces:
                # Если после отсечения осталась точка
                if abs(px1 - px2) < 1e-9 and abs(py1 - py2) < 1e-9:
                    sx, sy = tx(px1, py1)
                    canvas.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, outline=COLOR_CLIPPED, fill=COLOR_CLIPPED)
                else:
                    # Если остался отрезок
                    sx1, sy1 = tx(px1, py1)
                    sx2, sy2 = tx(px2, py2)
                    # capstyle=tk.ROUND делает концы линий закругленными (выглядит красивее)
                    canvas.create_line(sx1, sy1, sx2, sy2, fill=COLOR_CLIPPED, width=4, capstyle=tk.ROUND)


def main():
    """Точка входа в программу."""
    root = tk.Tk()  # Создаем главное окно Tkinter
    App(root)  # Инициализируем наше приложение
    root.mainloop()  # Запускаем бесконечный цикл отрисовки (ожидание событий)


if __name__ == "__main__":
    main()