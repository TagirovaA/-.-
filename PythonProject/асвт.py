"""
Проект: Логический редактор схем (PyQt6 UI)
Рефакторинг: замена Tkinter UI на PyQt6 с сохранением логики.

Ограничения:
- Один файл .py.
- Без смайликов.
- Код документирован (docstring).

Управление:
- ЛКМ: поставить элемент (если выбран инструмент) или перемещать элемент.
- ПКМ: протяжка соединения от узла (кроме "Приёмник"), отпускание на цели создаёт связь.
- Двойной ЛКМ: удалить элемент.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QPointF, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPen,
    QPainterPath,
    QPolygonF,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


THEME: Dict[str, str] = {
    "bg_dark": "#0b0f0c",
    "bg_panel": "#0f1612",
    "bg_card": "#0f1f17",
    "grid": "#10261c",
    "text": "#cfe8d6",
    "muted": "#7aa88a",
    "accent": "#00ff9d",
    "accent_dim": "#00cc7d",
    "danger": "#ff2a6d",
    "wire_off": "#1f3a2b",
    "wire_on": "#00ff9d",
    "input": "#00ff9d",
    "output": "#00b8ff",
    "and": "#00ff9d",
    "nand": "#00ff9d",
    "or": "#00ff9d",
    "nor": "#00ff9d",
    "xor": "#00ff9d",
    "xnor": "#00ff9d",
    "not": "#00ff9d",
}


@dataclass
class ElementModel:
    """
    Модель логического элемента (узла) для вычислений.
    """
    id: int
    type: str
    name: str
    inputs: List[Optional["ElementModel"]]
    outputs: List["ElementModel"]
    value: bool = False


@dataclass
class ConnectionModel:
    """
    Модель соединения (провода).
    """
    id: int
    from_element: ElementModel
    to_element: ElementModel
    active: bool = False


class PortItem(QGraphicsEllipseItem):
    """
    Графический порт (точка подключения).
    """
    def __init__(self, x: float, y: float, r: float, color: QColor, parent: Optional[QGraphicsItem] = None):
        super().__init__(x - r, y - r, 2 * r, 2 * r, parent)
        self.setPen(QPen(color, 1.5))
        self.setBrush(QBrush(color))


class NodeItem(QGraphicsItem):
    """
    Графический узел схемы, связанный с ElementModel.
    """
    def __init__(self, model: ElementModel):
        super().__init__()
        self.model = model

        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )

        self._w = 110
        self._h = 60
        self._port_r = 6.0

        self._body: QGraphicsItem
        self._label: QGraphicsSimpleTextItem

        self.input_ports: List[PortItem] = []
        self.output_port: Optional[PortItem] = None

        self._build_graphics()

    def _build_graphics(self) -> None:
        """
        Создаёт тело, подпись и порты.
        """
        stroke = QColor(THEME.get(self.model.type, THEME["accent"]))
        fill = QColor(THEME["bg_card"])
        text_c = QColor(THEME["text"])

        pen = QPen(stroke, 2.0)
        pen.setCosmetic(True)

        if self.model.type in ("input", "output"):
            self._body = QGraphicsRectItem(-self._w / 2, -self._h / 2, self._w, self._h, self)
            self._body.setPen(pen)
            self._body.setBrush(QBrush(fill))
        else:
            # Важно для PyQt6: setPolygon ожидает QPolygonF, а не list
            points = QPolygonF(
                [
                    QPointF(-40, -30),
                    QPointF(40, -30),
                    QPointF(55, 0),
                    QPointF(40, 30),
                    QPointF(-40, 30),
                    QPointF(-55, 0),
                ]
            )
            poly_item = QGraphicsPolygonItem(self)
            poly_item.setPolygon(points)
            poly_item.setPen(pen)
            poly_item.setBrush(QBrush(fill))
            self._body = poly_item

        self._label = QGraphicsSimpleTextItem(self.model.name, self)
        self._label.setBrush(QBrush(text_c))
        font = QFont("Consolas", 10)
        font.setBold(True)
        self._label.setFont(font)

        br = self._label.boundingRect()
        self._label.setPos(-br.width() / 2, -br.height() / 2)

        # Выходной порт (кроме output)
        if self.model.type != "output":
            self.output_port = PortItem(self._w / 2 - 10, 0, self._port_r, stroke, self)

        # Входные порты
        if self.model.type == "input":
            self.input_ports = []
        elif self.model.type == "not":
            self.input_ports = [PortItem(-self._w / 2 + 10, 0, self._port_r, stroke, self)]
        else:
            self.input_ports = [
                PortItem(-self._w / 2 + 10, -14, self._port_r, stroke, self),
                PortItem(-self._w / 2 + 10, 14, self._port_r, stroke, self),
            ]

    def boundingRect(self):
        """
        Габариты узла.
        """
        return self.childrenBoundingRect().adjusted(-6, -6, 6, 6)

    def paint(self, painter, option, widget=None):
        """
        Сам NodeItem не рисует — рисуют дочерние элементы.
        """
        return

    def port_scene_pos_out(self) -> Optional[QPointF]:
        """
        Возвращает позицию выходного порта в координатах сцены.
        """
        if not self.output_port:
            return None
        return self.output_port.mapToScene(self.output_port.boundingRect().center())

    def port_scene_pos_in(self) -> Optional[QPointF]:
        """
        Возвращает позицию первого входного порта (для простого подключения).
        """
        if not self.input_ports:
            return None
        return self.input_ports[0].mapToScene(self.input_ports[0].boundingRect().center())


class WireItem(QGraphicsPathItem):
    """
    Графический провод между двумя узлами.
    """
    def __init__(self, color_off: QColor, color_on: QColor):
        super().__init__()
        self._color_off = color_off
        self._color_on = color_on
        self.setZValue(-10)

        pen = QPen(self._color_off, 2.0)
        pen.setCosmetic(True)
        self.setPen(pen)

    def set_active(self, active: bool) -> None:
        """
        Переключает подсветку.
        """
        pen = self.pen()
        pen.setColor(self._color_on if active else self._color_off)
        self.setPen(pen)

    def update_path(self, p1: QPointF, p2: QPointF) -> None:
        """
        Обновляет кривую провода.
        """
        dx = max(80.0, abs(p2.x() - p1.x()) * 0.5)
        c1 = QPointF(p1.x() + dx, p1.y())
        c2 = QPointF(p2.x() - dx, p2.y())

        path = QPainterPath(p1)
        path.cubicTo(c1, c2, p2)
        self.setPath(path)


class TruthTableDialog(QDialog):
    """
    Диалог таблицы истинности.
    """
    def __init__(self, parent: QWidget, title: str, table_text: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(860, 600)

        root = QVBoxLayout(self)

        lbl = QLabel(title)
        lbl.setObjectName("TitleLabel")
        root.addWidget(lbl)

        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlainText(table_text)
        self.text.setObjectName("TruthText")
        root.addWidget(self.text, 1)

        btn = QPushButton("Закрыть")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self.accept)
        root.addWidget(btn)


class LogicEditorQt(QMainWindow):
    """
    Главное окно: UI + логика редактора.
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("НЕЙРО-СХЕМА")
        self.resize(1600, 900)

        self.elements: List[ElementModel] = []
        self.inputs: List[ElementModel] = []
        self.outputs: List[ElementModel] = []
        self.connections: List[ConnectionModel] = []

        self._node_items: Dict[int, NodeItem] = {}
        self._wire_items: Dict[int, WireItem] = {}

        self.selected_tool: Optional[str] = None
        self.element_counter: int = 0
        self.wire_id_counter: int = 0

        self._connecting_from: Optional[ElementModel] = None
        self._temp_wire: Optional[WireItem] = None

        self._build_ui()
        self._apply_styles()

        self._glow_timer = QTimer(self)
        self._glow_timer.timeout.connect(self._tick_status_glow)
        self._glow_phase = 0
        self._glow_timer.start(600)

        self._set_status("Система готова. Выберите элемент и кликните на поле.", ok=True)

    def _build_ui(self) -> None:
        """
        Создаёт основной UI.
        """
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        top = QFrame()
        top.setObjectName("TopBar")
        top_l = QHBoxLayout(top)
        top_l.setContentsMargins(14, 12, 14, 12)

        self.title_label = QLabel("НЕЙРО-ИНТЕРФЕЙС")
        self.title_label.setObjectName("HeaderLabel")
        top_l.addWidget(self.title_label)

        self.sub_label = QLabel("Цифровая лаборатория v3.14")
        self.sub_label.setObjectName("SubHeaderLabel")
        top_l.addWidget(self.sub_label)
        top_l.addStretch(1)

        self.status_indicator = QLabel("ОНЛАЙН")
        self.status_indicator.setObjectName("StatusIndicator")
        top_l.addWidget(self.status_indicator)

        root.addWidget(top)

        main = QFrame()
        main.setObjectName("MainArea")
        main_l = QHBoxLayout(main)
        main_l.setContentsMargins(0, 0, 0, 0)
        main_l.setSpacing(10)

        self.palette = self._build_palette()
        main_l.addWidget(self.palette)

        center = QFrame()
        center.setObjectName("CenterFrame")
        center_l = QVBoxLayout(center)
        center_l.setContentsMargins(0, 0, 0, 0)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(-2400, -1800, 4800, 3600)

        self.view = QGraphicsView(self.scene)
        self.view.setObjectName("SchemeView")
        self.view.setRenderHint(self.view.renderHints().Antialiasing, True)
        self.view.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.view.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.view.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.view.viewport().installEventFilter(self)

        center_l.addWidget(self.view, 1)
        main_l.addWidget(center, 1)

        self.tools = self._build_tools()
        main_l.addWidget(self.tools)

        root.addWidget(main, 1)

        bottom = QFrame()
        bottom.setObjectName("BottomBar")
        bottom_l = QHBoxLayout(bottom)
        bottom_l.setContentsMargins(14, 10, 14, 10)

        self.stats_label = QLabel("Узлов: 0 | Связей: 0 | Входов: 0 | Выходов: 0")
        self.stats_label.setObjectName("StatsLabel")
        bottom_l.addWidget(self.stats_label)

        bottom_l.addStretch(1)

        self.status_text = QLabel("...")
        self.status_text.setObjectName("StatusText")
        self.status_text.setWordWrap(True)
        bottom_l.addWidget(self.status_text)

        root.addWidget(bottom)

        self._draw_grid()

    def _build_palette(self) -> QFrame:
        """
        Левая панель выбора инструментов (элементов).
        """
        frame = QFrame()
        frame.setObjectName("SidePanel")
        frame.setFixedWidth(300)

        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        title = QLabel("Палитра")
        title.setObjectName("PanelTitle")
        lay.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("ScrollArea")
        lay.addWidget(scroll, 1)

        host = QWidget()
        host_l = QVBoxLayout(host)
        host_l.setContentsMargins(0, 0, 0, 0)
        host_l.setSpacing(8)
        scroll.setWidget(host)

        buttons = [
            ("Источник", "input"),
            ("Приёмник", "output"),
            ("Конъюнктор", "and"),
            ("Инверсный конъюнктор", "nand"),
            ("Дизъюнктор", "or"),
            ("Инверсный дизъюнктор", "nor"),
            ("Исключающий", "xor"),
            ("Инверсный исключающий", "xnor"),
            ("Инвертор", "not"),
        ]

        for caption, tool in buttons:
            b = QPushButton(caption)
            b.setObjectName("ToolButton")
            b.clicked.connect(lambda _=False, t=tool: self.select_tool(t))
            host_l.addWidget(b)

        host_l.addStretch(1)
        return frame

    def _build_tools(self) -> QFrame:
        """
        Правая панель действий.
        """
        frame = QFrame()
        frame.setObjectName("SidePanel")
        frame.setFixedWidth(320)

        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        title = QLabel("Инструменты")
        title.setObjectName("PanelTitle")
        lay.addWidget(title)

        actions = [
            ("Обновить", self.refresh_scheme),
            ("Очистить", self.clear_canvas),
            ("Анализ", self.analyze_circuit),
            ("Тест", self.test_circuit),
            ("Таблица", self.generate_truth_table),
            ("Экспорт", self.export_scheme),
        ]
        for caption, handler in actions:
            b = QPushButton(caption)
            b.setObjectName("PrimaryButton")
            b.clicked.connect(handler)
            lay.addWidget(b)

        lay.addStretch(1)

        hint = QLabel(
            "Управление:\n"
            "ЛКМ: поставить/переместить\n"
            "ПКМ: соединить\n"
            "Двойной ЛКМ: удалить"
        )
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        return frame

    def _apply_styles(self) -> None:
        """
        Минималистичная чёрно-зелёная тема.
        """
        self.setStyleSheet(
            f"""
            QWidget {{
                background: {THEME['bg_dark']};
                color: {THEME['text']};
                font-family: Consolas, "Courier New", monospace;
                font-size: 11pt;
            }}

            #TopBar, #BottomBar {{
                background: {THEME['bg_panel']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
            }}

            #CenterFrame {{
                background: {THEME['bg_dark']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
            }}

            #SidePanel {{
                background: {THEME['bg_panel']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
            }}

            #HeaderLabel {{
                font-size: 18pt;
                font-weight: 700;
                color: {THEME['text']};
            }}

            #SubHeaderLabel {{
                color: {THEME['muted']};
                margin-left: 10px;
            }}

            #StatusIndicator {{
                color: {THEME['accent']};
                font-weight: 700;
            }}

            #PanelTitle {{
                font-size: 12pt;
                font-weight: 700;
                color: {THEME['text']};
            }}

            #StatsLabel {{
                color: {THEME['muted']};
            }}

            #StatusText {{
                color: {THEME['text']};
            }}

            #HintLabel {{
                color: {THEME['muted']};
                background: {THEME['bg_card']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
                padding: 10px;
            }}

            QPushButton#ToolButton {{
                background: {THEME['bg_card']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
                padding: 10px 12px;
                text-align: left;
            }}
            QPushButton#ToolButton:hover {{
                border: 1px solid {THEME['accent_dim']};
                background: #10251a;
            }}

            QPushButton#PrimaryButton {{
                background: {THEME['bg_card']};
                border: 1px solid {THEME['accent_dim']};
                border-radius: 10px;
                padding: 10px 12px;
            }}
            QPushButton#PrimaryButton:hover {{
                border: 1px solid {THEME['accent']};
                background: #0f2a1d;
            }}
            QPushButton#PrimaryButton:pressed {{
                background: #0b1f15;
            }}

            QScrollArea#ScrollArea {{
                border: 0px;
                background: transparent;
            }}

            QTextEdit#TruthText {{
                background: {THEME['bg_card']};
                border: 1px solid {THEME['grid']};
                border-radius: 10px;
                padding: 10px;
                color: {THEME['text']};
                font-size: 10pt;
            }}

            QLabel#TitleLabel {{
                font-size: 13pt;
                font-weight: 700;
                color: {THEME['text']};
            }}

            QGraphicsView#SchemeView {{
                border: 0px;
                background: {THEME['bg_dark']};
            }}
            """
        )

    def _draw_grid(self) -> None:
        """
        Сетка на сцене.
        """
        grid_pen = QPen(QColor(THEME["grid"]), 1.0)
        grid_pen.setCosmetic(True)

        step = 80
        rect = self.scene.sceneRect()

        x = int(rect.left())
        while x < rect.right():
            self.scene.addLine(x, rect.top(), x, rect.bottom(), grid_pen)
            x += step

        y = int(rect.top())
        while y < rect.bottom():
            self.scene.addLine(rect.left(), y, rect.right(), y, grid_pen)
            y += step

    def _tick_status_glow(self) -> None:
        """
        Пульсация индикатора статуса.
        """
        self._glow_phase = (self._glow_phase + 1) % 3
        if self._glow_phase == 0:
            self.status_indicator.setStyleSheet(f"color: {THEME['accent']}; font-weight: 700;")
        elif self._glow_phase == 1:
            self.status_indicator.setStyleSheet(f"color: {THEME['accent_dim']}; font-weight: 700;")
        else:
            self.status_indicator.setStyleSheet(f"color: {THEME['text']}; font-weight: 700;")

    def _set_status(self, text: str, ok: bool = True) -> None:
        """
        Строка состояния.
        """
        self.status_text.setText(text)
        self.status_text.setStyleSheet(f"color: {THEME['text'] if ok else THEME['danger']};")

    def _update_stats(self) -> None:
        """
        Статистика.
        """
        self.stats_label.setText(
            f"Узлов: {len(self.elements)} | Связей: {len(self.connections)} | "
            f"Входов: {len(self.inputs)} | Выходов: {len(self.outputs)}"
        )

    def eventFilter(self, obj, event) -> bool:
        """
        Перехват событий мыши над сценой.
        """
        if obj is self.view.viewport():
            if event.type() == event.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    return self._on_left_press(event)
                if event.button() == Qt.MouseButton.RightButton:
                    return self._on_right_press(event)

            if event.type() == event.Type.MouseMove:
                return self._on_mouse_move(event)

            if event.type() == event.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.RightButton:
                    return self._on_right_release(event)

            if event.type() == event.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.LeftButton:
                    return self._on_double_left(event)

        return super().eventFilter(obj, event)

    def _scene_pos(self, event) -> QPointF:
        """
        Позиция мыши в координатах сцены.
        """
        return self.view.mapToScene(event.position().toPoint())

    def _node_at_scene_pos(self, pos: QPointF) -> Optional[ElementModel]:
        """
        Возвращает модель узла под курсором.
        """
        items = self.scene.items(pos)
        for it in items:
            node = it
            while node is not None and not isinstance(node, NodeItem):
                node = node.parentItem()
            if isinstance(node, NodeItem):
                return node.model
        return None

    def _on_left_press(self, event) -> bool:
        """
        ЛКМ: создать элемент если выбран инструмент.
        """
        pos = self._scene_pos(event)
        if self.selected_tool:
            self.create_element(pos.x(), pos.y())
            return True
        return False

    def _on_double_left(self, event) -> bool:
        """
        Двойной ЛКМ: удалить элемент.
        """
        pos = self._scene_pos(event)
        model = self._node_at_scene_pos(pos)
        if model:
            self.delete_element(model)
            return True
        return False

    def _on_right_press(self, event) -> bool:
        """
        ПКМ: начать соединение.
        """
        pos = self._scene_pos(event)
        model = self._node_at_scene_pos(pos)
        if not model:
            return False
        if model.type == "output":
            self._set_status("Соединение нельзя начинать от приёмника.", ok=False)
            return True

        self._connecting_from = model

        wire = WireItem(QColor(THEME["wire_off"]), QColor(THEME["wire_on"]))
        wire.set_active(True)
        self.scene.addItem(wire)
        self._temp_wire = wire

        from_item = self._node_items.get(model.id)
        p1 = from_item.port_scene_pos_out() if from_item else None
        if p1 is None:
            p1 = pos

        wire.update_path(p1, pos)
        self._set_status("Режим соединения: протяните к целевому узлу.", ok=True)
        return True

    def _on_mouse_move(self, event) -> bool:
        """
        Движение: обновлять временный провод.
        """
        if not self._connecting_from or not self._temp_wire:
            return False
        pos = self._scene_pos(event)
        from_item = self._node_items.get(self._connecting_from.id)
        p1 = from_item.port_scene_pos_out() if from_item else None
        if p1 is None:
            p1 = pos
        self._temp_wire.update_path(p1, pos)
        return True

    def _on_right_release(self, event) -> bool:
        """
        Отпускание ПКМ: завершить соединение.
        """
        if not self._connecting_from:
            return False

        pos = self._scene_pos(event)
        end_model = self._node_at_scene_pos(pos)

        if self._temp_wire:
            self.scene.removeItem(self._temp_wire)
            self._temp_wire = None

        if end_model and end_model != self._connecting_from:
            self.create_connection(self._connecting_from, end_model)
            self._set_status("Соединение установлено.", ok=True)
        else:
            self._set_status("Соединение прервано.", ok=False)

        self._connecting_from = None
        return True

    def select_tool(self, tool_type: str) -> None:
        """
        Выбор инструмента.
        """
        self.selected_tool = tool_type
        names = {
            "input": "Источник",
            "output": "Приёмник",
            "and": "Конъюнктор",
            "nand": "Инверсный конъюнктор",
            "or": "Дизъюнктор",
            "nor": "Инверсный дизъюнктор",
            "xor": "Исключающий",
            "xnor": "Инверсный исключающий",
            "not": "Инвертор",
        }
        self._set_status(f"Выбрано: {names.get(tool_type, tool_type)}. Кликните на поле для размещения.", ok=True)

    def refresh_scheme(self) -> None:
        """
        Обновить: пересчитать геометрию проводов и обновить статистику.
        """
        self.update_all_wires()
        self._update_stats()
        self._set_status("Схема обновлена.", ok=True)

    def clear_canvas(self) -> None:
        """
        Очистить схему.
        """
        ans = QMessageBox.question(self, "Очистка", "Сбросить всю схему?")
        if ans != QMessageBox.StandardButton.Yes:
            return

        self.scene.clear()
        self._draw_grid()

        self.elements = []
        self.inputs = []
        self.outputs = []
        self.connections = []
        self._node_items = {}
        self._wire_items = {}

        self.element_counter = 0
        self.wire_id_counter = 0
        self.selected_tool = None

        self._update_stats()
        self._set_status("Схема очищена.", ok=True)

    def analyze_circuit(self) -> None:
        """
        Анализ схемы.
        """
        if len(self.elements) == 0:
            QMessageBox.information(self, "Анализ", "Схема пуста")
            return

        connected = "Схема связана" if len(self.connections) > 0 else "Схема не связана"
        text = (
            "Анализ схемы\n\n"
            f"Всего элементов: {len(self.elements)}\n"
            f"Логических связей: {len(self.connections)}\n"
            f"Источников данных: {len(self.inputs)}\n"
            f"Выходных портов: {len(self.outputs)}\n\n"
            f"{connected}\n"
        )
        QMessageBox.information(self, "Результаты анализа", text)

    def test_circuit(self) -> None:
        """
        Тест: всем входам 1, вычислить выходы.
        """
        if len(self.inputs) == 0 or len(self.outputs) == 0:
            QMessageBox.information(self, "Тест", "Добавьте входы и выходы")
            return

        for inp in self.inputs:
            inp.value = True

        results = self.calculate_circuit()

        lines = ["Результаты теста", ""]
        for i, inp in enumerate(self.inputs):
            lines.append(f"Вход {i + 1}: {'1' if inp.value else '0'}")
        lines.append("")
        for i, _out in enumerate(self.outputs):
            lines.append(f"Выход {i + 1}: {'1' if results[i] else '0'}")

        QMessageBox.information(self, "Тестирование", "\n".join(lines))
        self.update_wire_activity()

    def export_scheme(self) -> None:
        """
        Экспорт (заглушка).
        """
        QMessageBox.information(self, "Экспорт", "Функция экспорта в разработке")

    def create_element(self, x: float, y: float) -> None:
        """
        Создать узел на сцене.
        """
        t = self.selected_tool
        if not t:
            return

        element_id = self.element_counter
        self.element_counter += 1

        if t == "input":
            name = f"ВХ{len(self.inputs) + 1}"
            model = ElementModel(id=element_id, type="input", name=name, inputs=[], outputs=[], value=False)
            self.inputs.append(model)
        elif t == "output":
            name = f"ВЫХ{len(self.outputs) + 1}"
            model = ElementModel(id=element_id, type="output", name=name, inputs=[None], outputs=[], value=False)
            self.outputs.append(model)
        else:
            symbol = {
                "and": "И",
                "nand": "И-НЕ",
                "or": "ИЛИ",
                "nor": "ИЛИ-НЕ",
                "xor": "XOR",
                "xnor": "XNOR",
                "not": "НЕ",
            }.get(t, t.upper())
            inputs_count = 1 if t == "not" else 2
            model = ElementModel(id=element_id, type=t, name=symbol, inputs=[None] * inputs_count, outputs=[], value=False)
            self.elements.append(model)

        self.selected_tool = None

        item = NodeItem(model)
        item.setPos(QPointF(x, y))
        self.scene.addItem(item)
        self._node_items[model.id] = item

        self._update_stats()
        self._set_status(f"Узел создан: {model.name}", ok=True)

    def delete_element(self, model: ElementModel) -> None:
        """
        Удалить узел и связанные провода.
        """
        to_remove = [c for c in self.connections if c.from_element == model or c.to_element == model]
        for c in to_remove:
            self._remove_connection(c)

        if model in self.elements:
            self.elements.remove(model)
        if model in self.inputs:
            self.inputs.remove(model)
        if model in self.outputs:
            self.outputs.remove(model)

        item = self._node_items.pop(model.id, None)
        if item:
            self.scene.removeItem(item)

        self._update_stats()
        self._set_status(f"Узел удалён: {model.name}", ok=True)

    def create_connection(self, from_element: ElementModel, to_element: ElementModel) -> None:
        """
        Создать соединение.
        """
        wire_id = self.wire_id_counter
        self.wire_id_counter += 1

        conn = ConnectionModel(id=wire_id, from_element=from_element, to_element=to_element, active=False)
        self.connections.append(conn)

        from_element.outputs.append(to_element)

        for i in range(len(to_element.inputs)):
            if to_element.inputs[i] is None:
                to_element.inputs[i] = from_element
                break
        else:
            to_element.inputs.append(from_element)

        wire_item = WireItem(QColor(THEME["wire_off"]), QColor(THEME["wire_on"]))
        self.scene.addItem(wire_item)
        self._wire_items[wire_id] = wire_item

        self.update_wire_geometry(conn)
        self._update_stats()

    def _remove_connection(self, conn: ConnectionModel) -> None:
        """
        Удалить соединение (модель + графика).
        """
        if conn in self.connections:
            self.connections.remove(conn)

        w = self._wire_items.pop(conn.id, None)
        if w:
            self.scene.removeItem(w)

        conn.to_element.inputs = [x if x != conn.from_element else None for x in conn.to_element.inputs]
        conn.from_element.outputs = [x for x in conn.from_element.outputs if x != conn.to_element]

    def update_wire_geometry(self, conn: ConnectionModel) -> None:
        """
        Обновить геометрию одного провода.
        """
        wire = self._wire_items.get(conn.id)
        if not wire:
            return

        a = self._node_items.get(conn.from_element.id)
        b = self._node_items.get(conn.to_element.id)
        if not a or not b:
            return

        p1 = a.port_scene_pos_out() or a.scenePos()
        p2 = b.port_scene_pos_in() or b.scenePos()
        wire.update_path(p1, p2)

    def update_all_wires(self) -> None:
        """
        Обновить геометрию всех проводов.
        """
        for conn in self.connections:
            self.update_wire_geometry(conn)

    def notify_node_moved(self) -> None:
        """
        Вызывается при перемещении узла.
        """
        self.update_all_wires()

    def calculate_circuit(self) -> List[bool]:
        """
        Вычисляет значения выходов схемы.
        """
        for element in self.elements:
            element.value = False

        results: List[bool] = []
        for out in self.outputs:
            if out.inputs and out.inputs[0]:
                v = self.calculate_element(out.inputs[0])
                out.value = v
                results.append(v)
            else:
                results.append(False)
        return results

    def calculate_element(self, element: ElementModel) -> bool:
        """
        Рекурсивно вычисляет значение узла.
        """
        if element.type == "input":
            return bool(element.value)

        input_values: List[bool] = []
        for inp in element.inputs or []:
            if inp is None:
                input_values.append(False)
            else:
                input_values.append(self.calculate_element(inp))

        if element.type == "and":
            return all(input_values)
        if element.type == "nand":
            return not all(input_values)
        if element.type == "or":
            return any(input_values)
        if element.type == "nor":
            return not any(input_values)
        if element.type == "xor":
            return (sum(input_values) % 2) == 1
        if element.type == "xnor":
            return (sum(input_values) % 2) == 0
        if element.type == "not":
            return (not input_values[0]) if input_values else True
        return False

    def update_wire_activity(self) -> None:
        """
        Подсветка проводов в зависимости от вычисленного значения источника.
        """
        for conn in self.connections:
            conn.active = bool(self.calculate_element(conn.from_element))
            wire = self._wire_items.get(conn.id)
            if wire:
                wire.set_active(conn.active)

    def generate_truth_table(self) -> None:
        """
        Таблица истинности.
        """
        if len(self.inputs) == 0 or len(self.outputs) == 0:
            QMessageBox.warning(self, "Ошибка", "Добавьте входы и выходы")
            return

        num_inputs = len(self.inputs)
        header = " | ".join([f"ВХ{i+1}" for i in range(num_inputs)] + [f"ВЫХ{i+1}" for i in range(len(self.outputs))])
        sep = "―" * len(header)

        lines = [header, sep]

        for i in range(2 ** num_inputs):
            bits: List[str] = []
            for j in range(num_inputs):
                bit = (i >> (num_inputs - 1 - j)) & 1
                self.inputs[j].value = bool(bit)
                bits.append(str(bit))

            outs = self.calculate_circuit()
            row = " | ".join(bits + [str(int(v)) for v in outs])
            lines.append(row)

        dlg = TruthTableDialog(self, "Таблица истинности", "\n".join(lines))
        dlg.exec()
        self.update_wire_activity()

    def resizeEvent(self, event) -> None:
        """
        Событие изменения размера.
        """
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:
        """
        Корректное закрытие.
        """
        event.accept()


def _patch_item_change_for_wires(editor: LogicEditorQt) -> None:
    """
    Патч NodeItem.itemChange: при перемещении пересчитывать провода.
    """
    orig_item_change = NodeItem.itemChange

    def itemChange(self: NodeItem, change: QGraphicsItem.GraphicsItemChange, value):
        res = orig_item_change(self, change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            editor.notify_node_moved()
        return res

    NodeItem.itemChange = itemChange  # type: ignore


def main() -> int:
    """
    Точка входа.
    """
    app = QApplication(sys.argv)
    w = LogicEditorQt()
    _patch_item_change_for_wires(w)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
