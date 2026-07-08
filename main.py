import os
import sys
import re
import json
import sqlite3
import logging
import traceback
import requests
from datetime import datetime
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QScrollArea, QSizePolicy, QLineEdit, QStackedWidget, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QRadioButton,
    QButtonGroup, QMessageBox, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, QThread, Signal, QSize, QEvent, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QIcon, QColor, QFont, QPainter, QLinearGradient, QBrush

# ---------- Markdown 支持（可选依赖） ----------
try:
    import markdown as _md
    _md_ext = ['fenced_code', 'codehilite', 'nl2br', 'sane_lists']

    def render_markdown(text):
        return _md.markdown(text, extensions=_md_ext)
except ImportError:
    def render_markdown(text):
        import html as _html
        return _html.escape(text).replace('\n', '<br>')


# ============================================================
#  路径 & 配置
# ============================================================
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
CONFIG_FILE = os.path.join(APP_DIR, 'config.json')
DB_FILE = os.path.join(APP_DIR, 'memory.db')
LOG_FILE = os.path.join(APP_DIR, 'app.log')

# 日志：写到文件，不再静默吞掉异常
logging.basicConfig(
    filename=LOG_FILE, level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    encoding='utf-8'
)
logger = logging.getLogger('AIChat')


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                providers = data.get('providers', [])
                default_id = data.get('default_provider')
                if not providers and data.get('api_key'):
                    providers = [{
                        'id': 'default',
                        'name': 'DeepSeek',
                        'api_key': data.get('api_key', ''),
                        'base_url': 'https://api.deepseek.com/v1',
                        'model': 'deepseek-chat'
                    }]
                    default_id = 'default'
                return providers, default_id
        except Exception:
            logger.exception('读取配置失败')
    return [], None


def save_config(providers, default_id):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                'providers': providers,
                'default_provider': default_id
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        logger.exception('保存配置失败')


# ============================================================
#  颜色主题常量
# ============================================================
C = {
    'bg':          '#111113',   # 最外层窗口背景
    'sidebar':     '#16161A',   # 侧边栏
    'surface':     '#1C1C22',   # 卡片 / 气泡（助手）
    'surface2':    '#232330',   # 次级卡片
    'input_bg':    '#1E1E28',   # 输入框底色
    'user_bubble': '#6366F1',   # 用户气泡主色
    'user_hover':  '#818CF8',
    'accent':      '#7C3AED',   # 强调紫
    'text':        '#EEEEF0',   # 主文字
    'text2':       '#A0A0B0',   # 次要文字
    'text3':       '#6B6B7B',   # 更淡
    'border':      '#2A2A35',   # 边框 / 分隔
    'hover':       '#2A2A35',
    'danger':      '#EF4444',
    'danger_bg':   '#2D1515',
    'success_bg':  '#152D1E',
    'success':     '#4ADE80',
}


# ============================================================
#  全局样式表
# ============================================================
GLOBAL_STYLE = f"""
/* === 基础 === */
QMainWindow {{ background-color: {C['bg']}; }}
QWidget {{ background-color: {C['bg']}; color: {C['text']}; font-family: "Microsoft YaHei UI", "Segoe UI", "Helvetica Neue", sans-serif; }}

/* === 滚动条（4 px 细条） === */
QScrollBar:vertical {{
    border: none; background: transparent; width: 5px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #3A3A48; min-height: 30px; border-radius: 2.5px;
}}
QScrollBar::handle:vertical:hover {{ background: #52526A; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::sub-page:vertical, QScrollBar::add-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ border: none; background: transparent; height: 0; }}

/* === QListWidget === */
QListWidget {{
    background-color: transparent; border: none; outline: 0;
}}
QListWidget::item {{
    padding: 10px 14px; margin: 2px 10px; border-radius: 10px;
    color: {C['text2']}; font-size: 13px;
}}
QListWidget::item:hover {{ background-color: {C['hover']}; color: {C['text']}; }}
QListWidget::item:selected {{
    background-color: #2E2E40; color: #FFFFFF;
    border-left: 3px solid {C['user_bubble']};
}}

/* === QLineEdit === */
QLineEdit {{
    background-color: {C['input_bg']}; color: {C['text']};
    border: 1px solid {C['border']}; border-radius: 10px;
    padding: 9px 14px; font-size: 13px;
}}
QLineEdit:focus {{ border: 1px solid {C['user_bubble']}; background-color: #22222E; }}

/* === QTextEdit === */
QTextEdit {{
    background-color: {C['input_bg']}; color: {C['text']};
    border: 1px solid {C['border']}; border-radius: 14px;
    padding: 10px 14px; font-size: 13px;
}}
QTextEdit:focus {{ border: 1px solid {C['user_bubble']}; background-color: #22222E; }}

/* === QPushButton === */
QPushButton {{
    background-color: {C['surface2']}; color: #FFFFFF;
    border: none; border-radius: 10px;
    padding: 9px 18px; font-size: 13px;
}}
QPushButton:hover {{ background-color: #33334A; }}
QPushButton:pressed {{ background-color: {C['surface2']}; }}
QPushButton:disabled {{ background-color: {C['input_bg']}; color: {C['text3']}; }}

/* === QComboBox === */
QComboBox {{
    background-color: {C['input_bg']}; color: {C['text']};
    border: 1px solid {C['border']}; border-radius: 10px;
    padding: 7px 14px; font-size: 13px;
}}
QComboBox:hover {{ border-color: {C['user_bubble']}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background-color: {C['surface']}; color: {C['text']};
    border: 1px solid {C['border']}; border-radius: 10px;
    selection-background-color: {C['surface2']}; padding: 4px;
}}

/* === QTableWidget === */
QTableWidget {{
    background-color: {C['surface']}; color: {C['text']};
    border: 1px solid {C['border']}; border-radius: 12px;
    font-size: 13px; gridline-color: {C['border']};
}}
QHeaderView::section {{
    background-color: {C['bg']}; color: {C['text3']};
    border: none; padding: 10px; font-weight: bold; font-size: 12px;
}}
QTableWidget::item {{ padding: 8px; }}
QTableWidget::item:selected {{ background-color: {C['surface2']}; color: #FFFFFF; }}

/* === QTabWidget === */
QTabWidget::pane {{ border: none; background: transparent; top: -1px; }}
QTabBar::tab {{
    background: {C['input_bg']}; color: {C['text2']};
    padding: 10px 24px; border-top-left-radius: 12px; border-top-right-radius: 12px;
    font-size: 13px; margin-right: 4px; border: 1px solid transparent;
}}
QTabBar::tab:selected {{
    background: {C['surface']}; color: #FFFFFF;
    border-color: {C['border']}; border-bottom-color: {C['surface']};
}}
QTabBar::tab:hover:!selected {{ background-color: {C['hover']}; color: {C['text']}; }}

/* === QRadioButton === */
QRadioButton {{ background-color: transparent; padding: 4px; }}
QRadioButton::indicator {{
    width: 16px; height: 16px; border-radius: 8px;
    border: 2px solid #444458; background-color: {C['bg']};
}}
QRadioButton::indicator:checked {{
    background-color: {C['user_bubble']}; border: 2px solid {C['user_bubble']};
}}

/* === QMessageBox === */
QMessageBox {{
    background-color: {C['surface']};
}}
QMessageBox QLabel {{
    color: {C['text']}; font-size: 13px; background: transparent;
}}
"""


# ============================================================
#  辅助函数
# ============================================================
def make_shadow(widget, color='#000000', blur=24, opacity=0.35, offset_y=4):
    """给控件添加柔和投影"""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setColor(QColor(color))
    effect.setOffset(0, offset_y)
    effect.setXOffset(0)
    c = QColor(color)
    c.setAlphaF(opacity)
    effect.setColor(c)
    widget.setGraphicsEffect(effect)


# ============================================================
#  ChatWorker — LLM 请求线程
# ============================================================
class ChatWorker(QThread):
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, messages, api_key, base_url, model, stream=False):
        super().__init__()
        self.messages = messages
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.stream = stream

    def run(self):
        try:
            if not self.api_key or not str(self.api_key).strip():
                self.error.emit('请先在设置中配置 API Key')
                return
            url = str(self.base_url).rstrip('/') + '/chat/completions'
            headers = {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + str(self.api_key)
            }
            data = {
                'model': str(self.model),
                'messages': self.messages
            }
            response = requests.post(url, headers=headers, json=data, timeout=120)
            try:
                result = response.json()
            except Exception:
                self.error.emit('响应解析失败：' + response.text[:200])
                return
            if not isinstance(result, dict):
                self.error.emit('响应格式异常：' + str(result)[:200])
                return
            choices = result.get('choices') or []
            if not isinstance(choices, list) or not choices:
                err = result.get('error') or result.get('message') or str(result)[:200]
                self.error.emit('接口未返回消息：' + str(err))
                return
            first = choices[0] if isinstance(choices[0], dict) else {}
            msg = first.get('message') or {}
            text = (msg.get('content') if isinstance(msg, dict) else '') or ''
            if not text:
                self.error.emit('未收到回复内容，响应：' + str(result)[:200])
                return
            self.finished.emit(text)
        except Exception as e:
            logger.exception('LLM 请求失败')
            self.error.emit('请求失败：' + str(e))


# ============================================================
#  主窗口
# ============================================================
class ChatWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_chat_id = None
        self.current_system_prompt = ''
        self.messages = []
        self.worker = None
        self._summary_workers = []
        self._auto_memory_enabled = True
        self._typing_widget = None
        self.providers, self.default_provider_id = load_config()
        self.init_db()
        self.init_ui()
        self.load_chats()
        # 启动时自动选中第一个会话（如果有）
        if self.chat_list.count() > 0:
            self.chat_list.setCurrentRow(0)
            self.on_chat_selected(self.chat_list.item(0))
        self.installEventFilter(self)

    # ---------- provider ----------
    def get_default_provider(self):
        if not self.providers:
            return None, None, None, None
        if self.default_provider_id:
            for p in self.providers:
                if p.get('id') == self.default_provider_id:
                    return p.get('name', ''), p.get('api_key', ''), p.get('base_url', ''), p.get('model', '')
        p = self.providers[0]
        return p.get('name', ''), p.get('api_key', ''), p.get('base_url', ''), p.get('model', '')

    # ---------- 数据库 ----------
    def init_db(self):
        self.conn = sqlite3.connect(DB_FILE)
        cursor = self.conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS chats
            (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT,
             system_prompt TEXT, summary TEXT, created_at TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS messages
            (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER,
             role TEXT, content TEXT, created_at TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS memories
            (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER,
             tag TEXT, content TEXT, created_at TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS persons
            (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER,
             name TEXT, description TEXT, created_at TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS relations
            (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER,
             person1 TEXT, person2 TEXT, relation_type TEXT, note TEXT, created_at TEXT)''')

        def _ensure_column(table, col, definition):
            cursor.execute(f"PRAGMA table_info({table})")
            cols = [r[1] for r in cursor.fetchall()]
            if col not in cols:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")

        _ensure_column('chats', 'system_prompt', 'TEXT')
        _ensure_column('chats', 'summary', 'TEXT')
        _ensure_column('memories', 'chat_id', 'INTEGER')
        _ensure_column('persons', 'chat_id', 'INTEGER')
        _ensure_column('relations', 'chat_id', 'INTEGER')
        self.conn.commit()

    # ============================================================
    #  UI 构建
    # ============================================================
    def init_ui(self):
        self.setWindowTitle('AI Chat')
        self.resize(1280, 820)
        self.setMinimumSize(900, 560)
        self.setStyleSheet(GLOBAL_STYLE)

        # 外层水平布局
        outer = QWidget()
        self.setCentralWidget(outer)
        outer_layout = QHBoxLayout(outer)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # -------- 侧边栏 --------
        self._build_sidebar(outer_layout)

        # -------- 主区域 --------
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet(f"background-color: {C['bg']};")
        outer_layout.addWidget(self.stacked_widget, 1)

        # Page 0: 聊天页
        self._build_chat_page()
        # Page 1: 设置页
        self._build_settings_page()

    # -------------------- 侧边栏 --------------------
    def _build_sidebar(self, parent_layout):
        sidebar = QFrame()
        sidebar.setFixedWidth(272)
        sidebar.setStyleSheet(f"""
            QFrame {{
                background-color: {C['sidebar']};
                border-right: 1px solid {C['border']};
            }}
        """)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(0)

        # ---- 品牌区 ----
        brand = QFrame()
        brand.setStyleSheet(f"background-color: transparent;")
        brand.setFixedHeight(72)
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(20, 16, 20, 8)
        brand_layout.setSpacing(2)
        title = QLabel('AI Chat')
        title.setStyleSheet(f"color: #FFFFFF; font-size: 20px; font-weight: bold; background: transparent;")
        brand_layout.addWidget(title)
        subtitle = QLabel('智能对话助手')
        subtitle.setStyleSheet(f"color: {C['text3']}; font-size: 11px; background: transparent;")
        brand_layout.addWidget(subtitle)
        sb.addWidget(brand)

        # ---- 新建会话 ----
        new_btn = QPushButton('＋  新建会话')
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['user_bubble']}; color: #FFFFFF; border: none;
                padding: 11px 16px; text-align: center; border-radius: 12px;
                margin: 4px 16px 8px 16px; font-size: 13px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {C['user_hover']}; }}
            QPushButton:pressed {{ background-color: #4F46E5; }}
        """)
        new_btn.clicked.connect(self.new_chat)
        sb.addWidget(new_btn)

        # ---- 会话列表标题 ----
        lbl = QLabel('  历史会话')
        lbl.setStyleSheet(f"color: {C['text3']}; font-size: 11px; font-weight: bold; "
                          f"letter-spacing: 1px; padding: 12px 20px 6px 20px; background: transparent;")
        sb.addWidget(lbl)

        # ---- 会话列表 ----
        self.chat_list = QListWidget()
        self.chat_list.setCursor(Qt.PointingHandCursor)
        self.chat_list.itemClicked.connect(self.on_chat_selected)
        self.chat_list.setStyleSheet(f"""
            QListWidget {{
                background: transparent; border: none; outline: 0;
            }}
            QListWidget::item {{
                padding: 11px 16px; margin: 2px 12px; border-radius: 10px;
                color: {C['text2']}; font-size: 13px;
            }}
            QListWidget::item:hover {{
                background-color: {C['hover']}; color: {C['text']};
            }}
            QListWidget::item:selected {{
                background-color: #282840; color: #FFFFFF;
            }}
        """)
        sb.addWidget(self.chat_list, 1)

        # ---- 底部按钮组 ----
        bottom = QFrame()
        bottom.setStyleSheet(f"background: transparent; border-top: 1px solid {C['border']};")
        bb = QVBoxLayout(bottom)
        bb.setContentsMargins(16, 10, 16, 14)
        bb.setSpacing(6)

        # 删除会话
        del_btn = QPushButton('  删除当前会话')
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent; color: {C['text3']}; border: none;
                padding: 8px 12px; text-align: left; border-radius: 8px; font-size: 12px;
            }}
            QPushButton:hover {{ background-color: {C['danger_bg']}; color: {C['danger']}; }}
        """)
        del_btn.clicked.connect(self.delete_current_chat)
        bb.addWidget(del_btn)

        # 设置
        set_btn = QPushButton('  设置')
        set_btn.setCursor(Qt.PointingHandCursor)
        set_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent; color: {C['text2']}; border: none;
                padding: 8px 12px; text-align: left; border-radius: 8px; font-size: 13px;
            }}
            QPushButton:hover {{ background-color: {C['hover']}; color: {C['text']}; }}
        """)
        set_btn.clicked.connect(self.go_to_settings)
        bb.addWidget(set_btn)

        sb.addWidget(bottom)
        parent_layout.addWidget(sidebar)

    # -------------------- 聊天页 --------------------
    def _build_chat_page(self):
        chat_page = QWidget()
        cp = QVBoxLayout(chat_page)
        cp.setContentsMargins(20, 16, 20, 16)
        cp.setSpacing(0)

        # 聊天卡片（圆角深色容器）
        self.chat_card = QFrame()
        self.chat_card.setStyleSheet(f"""
            QFrame {{
                background-color: {C['surface']};
                border-radius: 20px;
                border: 1px solid {C['border']};
            }}
        """)
        make_shadow(self.chat_card)
        card = QVBoxLayout(self.chat_card)
        card.setContentsMargins(0, 0, 0, 0)
        card.setSpacing(0)

        # 顶部信息栏
        header = QFrame()
        header.setFixedHeight(68)
        header.setStyleSheet(f"background: transparent; border-bottom: 1px solid {C['border']};")
        h_lay = QVBoxLayout(header)
        h_lay.setContentsMargins(36, 12, 36, 10)
        h_lay.setSpacing(2)

        self.provider_label = QLabel()
        self.provider_label.setStyleSheet(f"color: {C['text3']}; font-size: 11px; background: transparent;")
        self.update_provider_label()
        h_lay.addWidget(self.provider_label)

        self.chat_title = QLabel('选择或新建一个会话')
        self.chat_title.setStyleSheet(f"color: {C['text']}; font-size: 16px; font-weight: bold; background: transparent;")
        h_lay.addWidget(self.chat_title)

        card.addWidget(header)

        # 消息滚动区
        chat_scroll = QScrollArea()
        chat_scroll.setWidgetResizable(True)
        chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        chat_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        chat_scroll.setFrameShape(QFrame.NoFrame)
        chat_scroll.setStyleSheet(f"background-color: {C['surface']}; border: none;")

        self.chat_content = QWidget()
        self.chat_content.setStyleSheet(f"background-color: {C['surface']};")
        self.chat_content_layout = QVBoxLayout(self.chat_content)
        self.chat_content_layout.setContentsMargins(36, 12, 36, 12)
        self.chat_content_layout.setSpacing(6)
        self.chat_content_layout.addStretch(1)
        chat_scroll.setWidget(self.chat_content)
        card.addWidget(chat_scroll, 1)
        self.chat_scroll = chat_scroll

        # 输入区
        self._build_input_area(card)

        cp.addWidget(self.chat_card, 1)
        self.stacked_widget.addWidget(chat_page)

        # 显示空状态
        self._show_empty_state()

    def _build_input_area(self, parent_layout):
        container = QFrame()
        container.setStyleSheet(f"""
            QFrame {{
                background-color: {C['input_bg']};
                border-radius: 16px;
                margin: 8px 24px 16px 24px;
                border: 1px solid {C['border']};
            }}
        """)
        il = QVBoxLayout(container)
        il.setContentsMargins(16, 10, 10, 8)
        il.setSpacing(2)

        row = QHBoxLayout()
        row.setSpacing(10)

        self.input_box = QTextEdit()
        self.input_box.setFixedHeight(48)
        self.input_box.setPlaceholderText('输入消息…')
        self.input_box.setStyleSheet(f"""
            QTextEdit {{
                background-color: transparent; color: {C['text']};
                border: none; padding: 4px 6px; font-size: 14px;
            }}
            QScrollBar:vertical {{ width: 0px; }}
        """)
        self.input_box.installEventFilter(self)
        row.addWidget(self.input_box, 1)

        self.send_btn = QPushButton('↑')
        self.send_btn.setFixedSize(48, 48)
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.clicked.connect(self.send_message)
        self.send_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['user_bubble']}; color: #FFFFFF;
                border: none; border-radius: 14px;
                font-size: 20px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {C['user_hover']}; }}
            QPushButton:pressed {{ background-color: #4F46E5; }}
            QPushButton:disabled {{ background-color: {C['surface2']}; color: {C['text3']}; }}
        """)
        row.addWidget(self.send_btn)

        il.addLayout(row)

        # 快捷键提示（不会被截断）
        hint = QLabel('Enter 发送 · Shift+Enter 换行 · Esc 清空')
        hint.setStyleSheet(f"color: {C['text3']}; font-size: 11px; background: transparent; padding: 0 6px 2px 6px;")
        il.addWidget(hint)

        parent_layout.addWidget(container)

    def _show_empty_state(self):
        """没有消息时显示欢迎界面"""
        self._clear_chat_widgets()
        empty = QWidget()
        empty.setStyleSheet(f"background: transparent;")
        el = QVBoxLayout(empty)
        el.setAlignment(Qt.AlignCenter)
        el.setSpacing(12)

        icon_lbl = QLabel('💬')
        icon_lbl.setStyleSheet(f"font-size: 56px; background: transparent; color: {C['text3']};")
        icon_lbl.setAlignment(Qt.AlignCenter)
        el.addWidget(icon_lbl)

        title_lbl = QLabel('开始新的对话')
        title_lbl.setStyleSheet(f"color: {C['text']}; font-size: 20px; font-weight: bold; background: transparent;")
        title_lbl.setAlignment(Qt.AlignCenter)
        el.addWidget(title_lbl)

        hint_lbl = QLabel('在下方输入框中输入消息，按 Enter 发送')
        hint_lbl.setStyleSheet(f"color: {C['text3']}; font-size: 13px; background: transparent;")
        hint_lbl.setAlignment(Qt.AlignCenter)
        el.addWidget(hint_lbl)

        el.addSpacing(40)
        self.chat_content_layout.insertWidget(0, empty)
        self._empty_state_widget = empty

    def _clear_chat_widgets(self):
        for i in reversed(range(self.chat_content_layout.count())):
            item = self.chat_content_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

    # ============================================================
    #  消息气泡
    # ============================================================
    def add_message(self, role, content):
        # 移除空状态
        if hasattr(self, '_empty_state_widget') and self._empty_state_widget:
            self._empty_state_widget.deleteLater()
            self._empty_state_widget = None

        row = QWidget()
        row.setStyleSheet("background: transparent;")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 6, 0, 6)
        row_layout.setSpacing(12)

        is_user = (role == 'user')

        # 头像
        avatar = QLabel()
        avatar.setFixedSize(36, 36)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(f"""
            QLabel {{
                background-color: {'#4338CA' if is_user else '#3B3B50'};
                border-radius: 18px; color: #FFFFFF;
                font-size: 14px; font-weight: bold;
            }}
        """)
        avatar.setText('你' if is_user else 'AI')

        # 气泡
        bubble = QFrame()
        bubble.setAttribute(Qt.WA_StyledBackground, True)
        if is_user:
            bubble.setStyleSheet(f"""
                QFrame {{
                    background-color: {C['user_bubble']};
                    border-radius: 16px;
                    border-top-right-radius: 4px;
                }}
            """)
        else:
            bubble.setStyleSheet(f"""
                QFrame {{
                    background-color: {C['surface2']};
                    border-radius: 16px;
                    border-top-left-radius: 4px;
                    border: 1px solid {C['border']};
                }}
            """)

        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(16, 12, 16, 14)
        inner.setSpacing(0)

        # 内容
        text_label = QLabel()
        text_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        text_label.setOpenExternalLinks(True)

        if is_user:
            # 用户消息：纯文本，白色
            text_label.setWordWrap(True)
            text_label.setText(content)
            text_label.setStyleSheet(f"color: #FFFFFF; font-size: 13.5px; background: transparent;")
        else:
            # AI 消息：Markdown → HTML（内联样式，兼容 Qt 富文本）
            html = render_markdown(content)
            text_label.setTextFormat(Qt.RichText)
            styled_html = (
                f'<div style="color:{C["text"]}; font-size:13px; line-height:1.6; '
                f'font-family:Microsoft YaHei UI, Segoe UI, sans-serif;">'
                f'{html}</div>'
            )
            text_label.setText(styled_html)
            text_label.setStyleSheet("background: transparent;")

        inner.addWidget(text_label)

        # 布局：头像 + 气泡（用户靠右，助手靠左）
        if is_user:
            row_layout.addStretch(1)
            row_layout.addWidget(bubble)
            row_layout.addWidget(avatar)
        else:
            row_layout.addWidget(avatar)
            row_layout.addWidget(bubble)
            row_layout.addStretch(1)

        # 气泡最大宽度 78%
        chat_w = max(self.chat_content.width(), 600)
        bubble.setMaximumWidth(int(chat_w * 0.78))

        self.chat_content_layout.insertWidget(self.chat_content_layout.count() - 1, row)
        self.chat_scroll.verticalScrollBar().setValue(self.chat_scroll.verticalScrollBar().maximum())

    # ============================================================
    #  输入状态指示器（打字中...）
    # ============================================================
    def _show_typing(self):
        if self._typing_widget:
            return
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 6, 0, 6)
        rl.setSpacing(12)

        avatar = QLabel('AI')
        avatar.setFixedSize(36, 36)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(f"""
            QLabel {{
                background-color: #3B3B50; border-radius: 18px;
                color: #FFFFFF; font-size: 14px; font-weight: bold;
            }}
        """)
        rl.addWidget(avatar)

        bubble = QFrame()
        bubble.setStyleSheet(f"""
            QFrame {{
                background-color: {C['surface2']}; border-radius: 16px;
                border-top-left-radius: 4px; border: 1px solid {C['border']};
            }}
        """)
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(18, 14, 18, 14)
        typing_lbl = QLabel('正在思考…')
        typing_lbl.setStyleSheet(f"color: {C['text3']}; font-size: 13px; font-style: italic; background: transparent;")
        bl.addWidget(typing_lbl)
        rl.addWidget(bubble)
        rl.addStretch(1)

        self._typing_widget = row
        self._typing_lbl = typing_lbl
        self._typing_step = 0
        self._typing_timer = QTimer(self)
        self._typing_timer.timeout.connect(self._animate_typing)
        self._typing_timer.start(500)

        self.chat_content_layout.insertWidget(self.chat_content_layout.count() - 1, row)
        self.chat_scroll.verticalScrollBar().setValue(self.chat_scroll.verticalScrollBar().maximum())

    def _animate_typing(self):
        dots = ['', '·', '··', '···']
        self._typing_step = (self._typing_step + 1) % len(dots)
        if hasattr(self, '_typing_lbl') and self._typing_lbl:
            self._typing_lbl.setText('正在思考' + dots[self._typing_step])

    def _hide_typing(self):
        if self._typing_timer:
            self._typing_timer.stop()
            self._typing_timer = None
        if self._typing_widget:
            self._typing_widget.deleteLater()
            self._typing_widget = None
            self._typing_lbl = None

    # ============================================================
    #  设置页
    # ============================================================
    def _build_settings_page(self):
        settings_page = QWidget()
        sp = QVBoxLayout(settings_page)
        sp.setContentsMargins(20, 16, 20, 16)
        sp.setSpacing(12)

        # 顶部导航
        top = QHBoxLayout()
        back_btn = QPushButton('← 返回聊天')
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['surface2']}; color: {C['text']};
                border: 1px solid {C['border']}; border-radius: 10px;
                padding: 8px 18px; font-size: 13px;
            }}
            QPushButton:hover {{ background-color: {C['hover']}; }}
        """)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        top.addWidget(back_btn)
        top.addStretch(1)
        stitle = QLabel('设置')
        stitle.setAlignment(Qt.AlignCenter)
        stitle.setStyleSheet(f"color: {C['text']}; font-size: 20px; font-weight: bold; background: transparent; padding: 0 20px;")
        top.addWidget(stitle)
        top.addStretch(1)
        spacer = QLabel('')
        spacer.setFixedWidth(back_btn.sizeHint().width() + 20)
        top.addWidget(spacer)
        sp.addLayout(top)

        # 卡片容器
        tab_card = QFrame()
        tab_card.setStyleSheet(f"""
            QFrame {{
                background-color: {C['surface']}; border-radius: 20px;
                border: 1px solid {C['border']};
            }}
        """)
        make_shadow(tab_card)
        tc = QVBoxLayout(tab_card)
        tc.setContentsMargins(24, 20, 24, 20)
        tc.setSpacing(12)

        tabs = QTabWidget()

        # ============= Tab 0：当前对话设置 =============
        chat_tab = QWidget()
        cl = QVBoxLayout(chat_tab)
        cl.setContentsMargins(8, 8, 8, 8)
        cl.setSpacing(14)

        self.chat_setting_label = QLabel('对话：（未选择）')
        self.chat_setting_label.setStyleSheet(f"color: {C['text2']}; font-size: 12px; background: transparent; padding: 4px 8px;")
        cl.addWidget(self.chat_setting_label)

        # —— 系统提示词 ——
        sp_box = self._make_card('系统提示词（System Prompt）')
        spb = sp_box.layout()

        sp_hint = QLabel('这段文字会作为对话的第一条 system 消息，影响所有回复。每个对话独立保存。')
        sp_hint.setStyleSheet(f"color: {C['text3']}; font-size: 12px; background: transparent;")
        sp_hint.setWordWrap(True)
        spb.addWidget(sp_hint)

        self.system_prompt_input = QTextEdit()
        self.system_prompt_input.setPlaceholderText('例如：你是一名贴心的助理，请用温暖的语气回复用户…')
        self.system_prompt_input.setFixedHeight(110)
        self.system_prompt_input.setStyleSheet(f"""
            QTextEdit {{
                background-color: {C['input_bg']}; color: {C['text']};
                border: 1px solid {C['border']}; border-radius: 10px;
                padding: 8px 12px; font-size: 13px;
            }}
        """)
        spb.addWidget(self.system_prompt_input)

        sp_save_row = QHBoxLayout()
        sp_save_row.addStretch(1)
        sp_save_btn = QPushButton('保存系统提示词')
        sp_save_btn.setCursor(Qt.PointingHandCursor)
        sp_save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['user_bubble']}; color: #FFFFFF; border: none;
                border-radius: 8px; padding: 8px 18px; font-size: 12px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {C['user_hover']}; }}
        """)
        sp_save_btn.clicked.connect(self.save_system_prompt)
        sp_save_row.addWidget(sp_save_btn)
        spb.addLayout(sp_save_row)
        cl.addWidget(sp_box)

        # —— 对话设置 ——
        chat_opt_box = self._make_card('对话设置')
        cob = chat_opt_box.layout()

        # 标题编辑
        title_row = QHBoxLayout()
        title_lbl = QLabel('对话标题')
        title_lbl.setStyleSheet(f"color: {C['text2']}; font-size: 12px; background: transparent;")
        title_lbl.setFixedWidth(60)
        self.chat_title_input = QLineEdit()
        self.chat_title_input.setPlaceholderText('新对话')
        title_save = QPushButton('保存')
        title_save.setCursor(Qt.PointingHandCursor)
        title_save.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['surface2']}; color: {C['text']};
                border: 1px solid {C['border']}; border-radius: 8px;
                padding: 8px 14px; font-size: 12px;
            }}
            QPushButton:hover {{ background-color: {C['hover']}; }}
        """)
        title_save.clicked.connect(self.save_chat_title)
        title_row.addWidget(title_lbl)
        title_row.addWidget(self.chat_title_input, 1)
        title_row.addWidget(title_save)
        cob.addLayout(title_row)

        # 自动记忆提取开关
        self.auto_mem_switch = QPushButton('✓ 自动提取记忆：已开启')
        self.auto_mem_switch.setCursor(Qt.PointingHandCursor)
        self.auto_mem_switch.setCheckable(True)
        self.auto_mem_switch.setChecked(True)
        self.auto_mem_switch.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['success_bg']}; color: {C['success']};
                border: 1px solid #1F3D2A; border-radius: 8px;
                padding: 10px 14px; font-size: 13px; text-align: left;
            }}
            QPushButton:unchecked {{
                background-color: {C['input_bg']}; color: {C['text3']};
                border: 1px solid {C['border']};
            }}
            QPushButton:hover {{ background-color: {C['hover']}; }}
        """)
        self.auto_mem_switch.clicked.connect(self.toggle_auto_memory)
        cob.addWidget(self.auto_mem_switch)

        # 清空对话
        action_row = QHBoxLayout()
        action_row.addStretch(1)
        clear_btn = QPushButton('清空当前对话消息')
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['danger_bg']}; color: {C['danger']};
                border: 1px solid #3D1F1F; border-radius: 8px;
                padding: 8px 14px; font-size: 12px;
            }}
            QPushButton:hover {{ background-color: #3D1F1F; }}
        """)
        clear_btn.clicked.connect(self.clear_current_chat)
        action_row.addWidget(clear_btn)
        cob.addLayout(action_row)

        self.chat_stats_label = QLabel('')
        self.chat_stats_label.setStyleSheet(f"color: {C['text3']}; font-size: 12px; background: transparent; padding-top: 4px;")
        cob.addWidget(self.chat_stats_label)

        cl.addWidget(chat_opt_box)

        # —— 记忆管理 ——
        mem_box = self._make_card('对话记忆（仅当前对话生效）')
        mb = mem_box.layout()

        mem_tag_row = QHBoxLayout()
        mem_tag_label = QLabel('标签')
        mem_tag_label.setStyleSheet(f"color: {C['text2']}; font-size: 12px; background: transparent;")
        mem_tag_label.setFixedWidth(60)
        self.mem_tag_input = QLineEdit()
        self.mem_tag_input.setPlaceholderText('例如：喜好、习惯、工作…')
        mem_tag_row.addWidget(mem_tag_label)
        mem_tag_row.addWidget(self.mem_tag_input, 1)
        mb.addLayout(mem_tag_row)

        self.mem_content_input = QTextEdit()
        self.mem_content_input.setPlaceholderText('输入记忆内容…')
        self.mem_content_input.setFixedHeight(50)
        self.mem_content_input.setStyleSheet(f"""
            QTextEdit {{
                background-color: {C['input_bg']}; color: {C['text']};
                border: 1px solid {C['border']}; border-radius: 10px;
                padding: 8px 12px; font-size: 13px;
            }}
        """)
        mb.addWidget(self.mem_content_input)

        mem_add_row = QHBoxLayout()
        mem_add_row.addStretch(1)
        mem_add_btn = QPushButton('＋ 添加记忆')
        mem_add_btn.setCursor(Qt.PointingHandCursor)
        mem_add_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['accent']}; color: #FFFFFF; border: none;
                border-radius: 8px; padding: 8px 18px; font-size: 12px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #9333EA; }}
        """)
        mem_add_btn.clicked.connect(self.add_memory)
        mem_add_row.addWidget(mem_add_btn)
        mb.addLayout(mem_add_row)

        mem_filter_row = QHBoxLayout()
        mem_filter_label = QLabel('按标签筛选')
        mem_filter_label.setStyleSheet(f"color: {C['text2']}; font-size: 12px; background: transparent;")
        mem_filter_label.setFixedWidth(80)
        self.mem_filter = QComboBox()
        self.mem_filter.addItem('全部')
        self.mem_filter.currentIndexChanged.connect(lambda _: self.refresh_memory_list())
        mem_filter_row.addWidget(mem_filter_label)
        mem_filter_row.addWidget(self.mem_filter, 1)
        mb.addLayout(mem_filter_row)

        self.mem_list = QListWidget()
        self.mem_list.setMinimumHeight(150)
        self.mem_list.itemDoubleClicked.connect(self.delete_memory)
        mb.addWidget(self.mem_list, 1)

        cl.addWidget(mem_box, 1)

        tabs.addTab(chat_tab, '当前对话设置')

        # ============= Tab 1：API 配置 =============
        api_tab = QWidget()
        al = QVBoxLayout(api_tab)
        al.setContentsMargins(8, 8, 8, 8)
        al.setSpacing(12)

        api_hint = QLabel('添加多个 AI 服务提供商，通过单选按钮选择默认使用。（全局设置，对所有对话生效）')
        api_hint.setStyleSheet(f"color: {C['text3']}; font-size: 12px; background: transparent; padding: 4px 8px;")
        api_hint.setWordWrap(True)
        al.addWidget(api_hint)

        self.api_table = QTableWidget(0, 6)
        self.api_table.setHorizontalHeaderLabels(['默认', '名称', 'API Key', 'Base URL', '模型', '操作'])
        self.api_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.api_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.api_table.verticalHeader().setVisible(False)
        al.addWidget(self.api_table, 1)

        api_btn_row = QHBoxLayout()
        api_btn_row.addStretch(1)
        add_api_btn = QPushButton('＋ 添加 Provider')
        add_api_btn.setCursor(Qt.PointingHandCursor)
        add_api_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['accent']}; color: #FFFFFF; border: none;
                border-radius: 10px; padding: 9px 20px; font-size: 13px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #9333EA; }}
        """)
        add_api_btn.clicked.connect(self.add_new_provider_row)
        api_btn_row.addWidget(add_api_btn)

        save_api_btn = QPushButton('保存设置')
        save_api_btn.setCursor(Qt.PointingHandCursor)
        save_api_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['user_bubble']}; color: #FFFFFF; border: none;
                border-radius: 10px; padding: 9px 20px; font-size: 13px; font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {C['user_hover']}; }}
        """)
        save_api_btn.clicked.connect(self.save_api_settings)
        api_btn_row.addWidget(save_api_btn)
        al.addLayout(api_btn_row)

        tabs.addTab(api_tab, 'API 配置')

        tc.addWidget(tabs)

        # 整个 tab_card 也放进滚动区，窗口极小时整页可滚
        settings_scroll = QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        settings_scroll.setFrameShape(QFrame.NoFrame)
        settings_scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }}")
        tab_card.setParent(settings_scroll)
        settings_scroll.setWidget(tab_card)
        sp.addWidget(settings_scroll, 1)
        self.stacked_widget.addWidget(settings_page)

    def _make_card(self, title_text):
        """创建一个带标题的设置卡片"""
        box = QFrame()
        box.setStyleSheet(f"""
            QFrame {{
                background-color: {C['bg']};
                border: 1px solid {C['border']};
                border-radius: 14px;
            }}
        """)
        b = QVBoxLayout(box)
        b.setContentsMargins(18, 14, 18, 14)
        b.setSpacing(8)
        t = QLabel(title_text)
        t.setStyleSheet(f"color: {C['text']}; font-size: 13px; font-weight: bold; background: transparent;")
        b.addWidget(t)
        return box

    # ============================================================
    #  侧边栏 & 聊天逻辑
    # ============================================================
    def load_chats(self):
        self.chat_list.clear()
        cursor = self.conn.cursor()
        cursor.execute(
            'SELECT c.id, c.title, COUNT(m.id) '
            'FROM chats c LEFT JOIN messages m ON m.chat_id = c.id '
            'GROUP BY c.id, c.title, c.created_at ORDER BY c.created_at DESC'
        )
        rows = cursor.fetchall()
        for row in rows:
            cid, title, msg_n = row[0], row[1] or '新会话', row[2] or 0
            display = f'{title}  · {msg_n}'
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, cid)
            self.chat_list.addItem(item)

    def new_chat(self):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO chats (title, created_at) VALUES ('新会话', ?)",
                    (datetime.now().isoformat(),))
        self.conn.commit()
        chat_id = cursor.lastrowid
        self.select_chat(chat_id)
        self.load_chats()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.data(Qt.UserRole) == chat_id:
                self.chat_list.setCurrentRow(i)
                break

    def on_chat_selected(self, item):
        chat_id = item.data(Qt.UserRole)
        if chat_id is None:
            return
        self.select_chat(chat_id)

    def delete_current_chat(self):
        if not self.current_chat_id:
            return
        reply = QMessageBox.question(
            self, '删除会话',
            '确定删除当前会话及其所有消息、记忆？\n此操作不可恢复。',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        chat_id = self.current_chat_id
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM messages WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM memories WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM persons WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM relations WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM chats WHERE id = ?', (chat_id,))
        self.conn.commit()
        self.current_chat_id = None
        self.current_system_prompt = ''
        self.messages = []
        self._clear_chat_widgets()
        self.chat_content_layout.addStretch(1)
        self.chat_title.setText('')
        self._show_empty_state()
        self.load_chats()
        if self.chat_list.count() > 0:
            first_item = self.chat_list.item(0)
            self.chat_list.setCurrentRow(0)
            self.on_chat_selected(first_item)
        else:
            self.new_chat()

    def select_chat(self, chat_id):
        if chat_id is None:
            return
        self.current_chat_id = chat_id
        self.messages = []
        self._hide_typing()

        self._clear_chat_widgets()
        self.chat_content_layout.addStretch(1)

        cursor = self.conn.cursor()
        cursor.execute('SELECT title, system_prompt FROM chats WHERE id = ?', (chat_id,))
        row = cursor.fetchone()
        if row:
            self.chat_title.setText(row[0] or '')
            self.current_system_prompt = row[1] or ''

        cursor.execute('SELECT role, content FROM messages WHERE chat_id = ? ORDER BY created_at', (chat_id,))
        rows = cursor.fetchall()
        if not rows:
            self._show_empty_state()
        else:
            for role, content in rows:
                self.messages.append({'role': role, 'content': content})
                self.add_message(role, content)

    # ============================================================
    #  事件过滤 & 发送消息
    # ============================================================
    def eventFilter(self, obj, event):
        if obj == self.input_box and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Return and not (event.modifiers() & Qt.ShiftModifier):
                self.send_message()
                return True
            if event.key() == Qt.Key_Escape:
                self.input_box.clear()
                return True
            if event.key() == Qt.Key_N and (event.modifiers() & Qt.ControlModifier):
                self.new_chat()
                return True
            if event.key() == Qt.Key_Comma and (event.modifiers() & Qt.ControlModifier):
                self.go_to_settings()
                return True
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_N and (event.modifiers() & Qt.ControlModifier):
                self.new_chat()
                return True
            if event.key() == Qt.Key_Comma and (event.modifiers() & Qt.ControlModifier):
                self.go_to_settings()
                return True
        return super().eventFilter(obj, event)

    def send_message(self):
        content = self.input_box.toPlainText().strip()
        if not content or not self.current_chat_id:
            return
        if self.worker and self.worker.isRunning():
            return

        pname, api_key, base_url, model = self.get_default_provider()
        if not api_key:
            self.add_message('assistant', '⚠ 未配置 API Key。请点击左侧「设置」→「API 配置」添加一个提供商。')
            return

        self.input_box.clear()
        self.messages.append({'role': 'user', 'content': content})
        self.add_message('user', content)

        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
                      (self.current_chat_id, content, datetime.now().isoformat()))
        self.conn.commit()

        # 自动标题
        cursor.execute('SELECT title FROM chats WHERE id = ?', (self.current_chat_id,))
        row = cursor.fetchone()
        if row and row[0] == '新会话':
            new_title = content[:20] + '…' if len(content) > 20 else content
            cursor.execute('UPDATE chats SET title = ? WHERE id = ?', (new_title, self.current_chat_id))
            self.conn.commit()
            self.chat_title.setText(new_title)
            self.load_chats()
            for i in range(self.chat_list.count()):
                item = self.chat_list.item(i)
                if item.data(Qt.UserRole) == self.current_chat_id:
                    self.chat_list.setCurrentRow(i)
                    break

        # === 上下文组装 ===
        RECENT_ROUNDS = 15
        SUMMARY_THRESHOLD = 16

        cursor = self.conn.cursor()
        cursor.execute('SELECT system_prompt, summary FROM chats WHERE id = ?', (self.current_chat_id,))
        chat_row = cursor.fetchone()
        system_prompt = chat_row[0] or ''
        summary_text = chat_row[1] or ''

        cursor.execute('SELECT tag, content FROM memories WHERE chat_id = ? ORDER BY created_at', (self.current_chat_id,))
        memories = cursor.fetchall()

        system_parts = []
        if system_prompt:
            system_parts.append(system_prompt)
        if memories:
            mem_lines = ['【已知记忆】']
            for tag, mc in memories:
                t = tag if tag else '无'
                mem_lines.append('- [' + str(t) + '] ' + str(mc))
            system_parts.append('\n'.join(mem_lines))
        if summary_text:
            system_parts.append('【截至目前的对话摘要】\n' + summary_text)

        final_messages = []
        if system_parts:
            final_messages.append({'role': 'system', 'content': '\n\n'.join(system_parts)})

        total_msgs = len(self.messages)
        if total_msgs > 0:
            take = min(total_msgs, RECENT_ROUNDS * 2)
            recent = self.messages[-take:]
            if recent and recent[0]['role'] == 'assistant' and len(recent) > 1:
                recent = recent[1:]
            final_messages.extend(recent)

        self._need_summary = (total_msgs >= SUMMARY_THRESHOLD) and self.messages

        self.send_btn.setEnabled(False)
        self._show_typing()
        self.worker = ChatWorker(final_messages, api_key, base_url, model)
        self.worker.finished.connect(self.on_response)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_response(self, text):
        self._hide_typing()
        self.messages.append({'role': 'assistant', 'content': text})
        self.add_message('assistant', text)
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
                      (self.current_chat_id, text, datetime.now().isoformat()))
        self.conn.commit()
        self.send_btn.setEnabled(True)

        current_id = self.current_chat_id
        self.load_chats()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.data(Qt.UserRole) == current_id:
                self.chat_list.setCurrentRow(i)
                break

        if getattr(self, '_need_summary', False):
            self._need_summary = False
            self._async_generate_summary()

        self._async_extract_memory(text)

    def on_error(self, error_msg):
        self._hide_typing()
        self.messages.append({'role': 'assistant', 'content': error_msg})
        self.add_message('assistant', error_msg)
        self.send_btn.setEnabled(True)
        logger.error('LLM 错误: %s', error_msg)

    # ============================================================
    #  后台任务：摘要 & 记忆提取
    # ============================================================
    def _async_generate_summary(self):
        try:
            cursor = self.conn.cursor()
            cursor.execute('SELECT summary FROM chats WHERE id = ?', (self.current_chat_id,))
            old = cursor.fetchone()
            old_summary = old[0] if old and old[0] else ''

            cursor.execute('SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id', (self.current_chat_id,))
            rows = cursor.fetchall()
            if not rows:
                return

            prompt_parts = []
            if old_summary:
                prompt_parts.append('之前的对话摘要：' + old_summary)
            prompt_parts.append('请用 200 字以内中文，总结我们到目前为止聊了什么，保留关键事实和人物信息。只输出总结，不要解释。')

            summary_msgs = []
            if prompt_parts:
                summary_msgs.append({'role': 'system', 'content': '\n\n'.join(prompt_parts)})
            for role, content in rows[-60:]:
                summary_msgs.append({'role': role, 'content': content})

            _, api_key, base_url, model = self.get_default_provider()
            if not api_key:
                return

            worker = ChatWorker(summary_msgs, api_key, base_url, model)
            self._summary_workers.append(worker)
            cid = self.current_chat_id

            def _on_done(text, w=worker):
                try:
                    self._save_summary(cid, text)
                finally:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)

            def _on_err(_e, w=worker):
                logger.warning('摘要生成失败: %s', _e)
                try:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)
                except Exception:
                    pass

            worker.finished.connect(_on_done)
            worker.error.connect(_on_err)
            worker.start()
        except Exception:
            logger.exception('启动摘要任务失败')

    def _async_extract_memory(self, ai_reply):
        try:
            if not self.current_chat_id or not self._auto_memory_enabled:
                return
            _, api_key, base_url, model = self.get_default_provider()
            if not api_key:
                return

            last_user = ''
            for m in reversed(self.messages):
                if m.get('role') == 'user':
                    last_user = m.get('content', '') or ''
                    break
            if not last_user and not ai_reply:
                return

            short_ai = (ai_reply or '').strip()
            if len(short_ai) < 6 and len(last_user) < 10:
                return

            extract_prompt = (
                "你是一个'对话记录员'。下面是我们最近一次对话：\n\n"
                "用户说：" + str(last_user) + "\n"
                "你（AI）回答：" + str(ai_reply) + "\n\n"
                "请判断：这次对话中是否产生了值得长期记住的信息？\n"
                "值得记住的信息包括：\n"
                "- 用户的喜好/厌恶（如喜欢咖啡、不喝酒）\n"
                "- 用户的身份/居住地/年龄/联系方式等事实\n"
                "- 用户提到的重要日期（生日、纪念日、行程）\n"
                "- 用户明确表达的观点、立场、承诺\n"
                "- 其他人名/地名/组织名等实体\n"
                "- 明确的任务或待办事项\n\n"
                "输出规则（严格遵守）：\n"
                "1. 每条记忆一行，格式：【关键词】内容\n"
                "   例如：【喜好】用户喜欢喝拿铁\n"
                "         【居住地】用户住在上海\n"
                "2. 最多输出 3 条，只输出最关键的信息\n"
                "3. 如果这次对话没有值得长期记住的内容，只输出一个字：无\n"
                "4. 不要输出任何解释性文字，不要编号，不要空行"
            )

            extract_msgs = [{'role': 'user', 'content': extract_prompt}]
            worker = ChatWorker(extract_msgs, api_key, base_url, model)
            self._summary_workers.append(worker)
            cid = self.current_chat_id

            def _on_done(text, w=worker):
                try:
                    self._save_extracted_memories(cid, text)
                except Exception:
                    logger.exception('保存提取记忆失败')
                finally:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)

            def _on_err(_e, w=worker):
                logger.warning('记忆提取失败: %s', _e)
                try:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)
                except Exception:
                    pass

            worker.finished.connect(_on_done)
            worker.error.connect(_on_err)
            worker.start()
        except Exception:
            logger.exception('启动记忆提取失败')

    def _save_extracted_memories(self, chat_id, raw_text):
        try:
            if not raw_text:
                return
            raw_text = str(raw_text).strip()
            if not raw_text or raw_text == '无' or raw_text.lower() == 'none' or raw_text.lower() == 'n/a':
                return

            lines = []
            for line in raw_text.splitlines():
                line = line.strip()
                if not line or line == '无':
                    continue
                line = re.sub(r'^\s*[\-\*\d]+[\.\、\)\s]+', '', line).strip()
                if not line:
                    continue
                lines.append(line)

            if not lines:
                return

            parsed = []
            for line in lines[:3]:
                tag = ''
                content = line
                m_start = -1
                m_end = -1
                if '【' in line and '】' in line:
                    m_start = line.index('【')
                    m_end = line.index('】')
                elif '[' in line and ']' in line:
                    m_start = line.index('[')
                    m_end = line.index(']')
                if m_start >= 0 and m_end > m_start:
                    tag = line[m_start + 1:m_end].strip()
                    rest = line[m_end + 1:].strip()
                    rest = re.sub(r'^[\s\:\：\-\,，\.。]+', '', rest).strip()
                    if rest:
                        content = rest
                else:
                    content = line
                    tag = line[:6] if len(line) > 6 else line

                tag = tag.strip()[:30] or '对话'
                content = content.strip()[:500]
                if content and content != '无':
                    parsed.append((tag, content))

            if not parsed:
                return

            cursor = self.conn.cursor()
            cursor.execute('SELECT tag, content FROM memories WHERE chat_id = ?', (chat_id,))
            existing = cursor.fetchall()
            existing_set = set()
            for et, ec in existing:
                key = ((et or '').strip() + '|' + (ec or '').strip()).lower()
                existing_set.add(key)

            inserted = 0
            for tag, content in parsed:
                key = (tag + '|' + content).lower()
                if key in existing_set:
                    continue
                skip = False
                for _et, ec in existing:
                    if ec and len(ec) > 6 and content and content in ec:
                        skip = True
                        break
                if skip:
                    continue
                cursor.execute(
                    'INSERT INTO memories (chat_id, tag, content, created_at) VALUES (?, ?, ?, ?)',
                    (chat_id, tag, content, datetime.now().isoformat())
                )
                inserted += 1

            if inserted > 0:
                self.conn.commit()
                logger.info('新增 %d 条记忆 (chat_id=%d)', inserted, chat_id)
        except Exception:
            logger.exception('保存提取记忆失败')

    def _save_summary(self, chat_id, text):
        try:
            text = (text or '').strip()
            if not text:
                return
            cursor = self.conn.cursor()
            cursor.execute('UPDATE chats SET summary = ? WHERE id = ?', (text, chat_id))
            self.conn.commit()
            logger.info('对话摘要已更新 (chat_id=%d)', chat_id)
        except Exception:
            logger.exception('保存摘要失败')

    # ============================================================
    #  设置页逻辑
    # ============================================================
    def go_to_settings(self):
        if not self.current_chat_id:
            self.new_chat()
        cursor = self.conn.cursor()
        cursor.execute('SELECT title, system_prompt FROM chats WHERE id = ?', (self.current_chat_id,))
        row = cursor.fetchone()
        if row:
            title = row[0] or ''
            self.chat_setting_label.setText(f'对话：{title}')
            self.system_prompt_input.setPlainText(row[1] or '')
            self.chat_title_input.setText(title)
            if self._auto_memory_enabled:
                self.auto_mem_switch.setText('✓ 自动提取记忆：已开启')
                self.auto_mem_switch.setChecked(True)
            else:
                self.auto_mem_switch.setText('○ 自动提取记忆：已关闭')
                self.auto_mem_switch.setChecked(False)
        self._refresh_chat_stats()
        self.refresh_api_table()
        self.refresh_memory_list()
        self.stacked_widget.setCurrentIndex(1)

    # ---------- API 表格 ----------
    def refresh_api_table(self):
        self.api_table.blockSignals(True)
        self.api_table.setRowCount(0)
        for provider in self.providers:
            row = self.api_table.rowCount()
            self.api_table.insertRow(row)

            rb_widget = QWidget()
            rb_layout = QHBoxLayout(rb_widget)
            rb_layout.setContentsMargins(0, 0, 0, 0)
            rb = QRadioButton()
            rb.setChecked(provider.get('id') == self.default_provider_id)
            rb.setCursor(Qt.PointingHandCursor)
            rb_layout.addWidget(rb)
            rb_layout.setAlignment(Qt.AlignCenter)
            self.api_table.setCellWidget(row, 0, rb_widget)

            name_item = QTableWidgetItem(provider.get('name', ''))
            name_item.setData(Qt.UserRole, provider.get('id'))
            self.api_table.setItem(row, 1, name_item)
            self.api_table.setItem(row, 2, QTableWidgetItem(provider.get('api_key', '')))
            self.api_table.setItem(row, 3, QTableWidgetItem(provider.get('base_url', 'https://api.deepseek.com/v1')))
            self.api_table.setItem(row, 4, QTableWidgetItem(provider.get('model', 'deepseek-chat')))

            del_widget = QWidget()
            del_layout = QHBoxLayout(del_widget)
            del_layout.setContentsMargins(0, 0, 0, 0)
            del_btn = QPushButton('删除')
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {C['danger_bg']}; color: {C['danger']};
                    border: 1px solid #3D1F1F; border-radius: 8px;
                    padding: 6px 12px; font-size: 12px;
                }}
                QPushButton:hover {{ background-color: #3D1F1F; }}
            """)
            del_btn.clicked.connect(lambda _, r=row: self.delete_provider_row(r))
            del_layout.addWidget(del_btn)
            del_layout.setAlignment(Qt.AlignCenter)
            self.api_table.setCellWidget(row, 5, del_widget)

        self.api_table.blockSignals(False)
        self.api_table.setColumnWidth(0, 60)

    def add_new_provider_row(self):
        row = self.api_table.rowCount()
        self.api_table.insertRow(row)

        rb_widget = QWidget()
        rb_layout = QHBoxLayout(rb_widget)
        rb_layout.setContentsMargins(0, 0, 0, 0)
        rb = QRadioButton()
        if row == 0:
            rb.setChecked(True)
        rb.setCursor(Qt.PointingHandCursor)
        rb_layout.addWidget(rb)
        rb_layout.setAlignment(Qt.AlignCenter)
        self.api_table.setCellWidget(row, 0, rb_widget)

        self.api_table.setItem(row, 1, QTableWidgetItem('新 Provider'))
        self.api_table.setItem(row, 2, QTableWidgetItem(''))
        self.api_table.setItem(row, 3, QTableWidgetItem('https://api.deepseek.com/v1'))
        self.api_table.setItem(row, 4, QTableWidgetItem('deepseek-chat'))

        del_widget = QWidget()
        del_layout = QHBoxLayout(del_widget)
        del_layout.setContentsMargins(0, 0, 0, 0)
        del_btn = QPushButton('删除')
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['danger_bg']}; color: {C['danger']};
                border: 1px solid #3D1F1F; border-radius: 8px;
                padding: 6px 12px; font-size: 12px;
            }}
            QPushButton:hover {{ background-color: #3D1F1F; }}
        """)
        del_btn.clicked.connect(lambda _, r=row: self.delete_provider_row(r))
        del_layout.addWidget(del_btn)
        del_layout.setAlignment(Qt.AlignCenter)
        self.api_table.setCellWidget(row, 5, del_widget)

    def delete_provider_row(self, row):
        self.api_table.removeRow(row)

    def save_api_settings(self):
        new_providers = []
        default_id = None
        for row in range(self.api_table.rowCount()):
            rb_widget = self.api_table.cellWidget(row, 0)
            rb = None
            if rb_widget:
                for child in rb_widget.findChildren(QRadioButton):
                    rb = child
                    break
            name_item = self.api_table.item(row, 1)
            key_item = self.api_table.item(row, 2)
            url_item = self.api_table.item(row, 3)
            model_item = self.api_table.item(row, 4)

            name = name_item.text().strip() if name_item else ''
            api_key = key_item.text().strip() if key_item else ''
            base_url = url_item.text().strip() if url_item else ''
            model = model_item.text().strip() if model_item else ''

            if not name or not api_key:
                continue

            pid = None
            if name_item and name_item.data(Qt.UserRole):
                pid = name_item.data(Qt.UserRole)
            else:
                pid = f'p{datetime.now().strftime("%Y%m%d%H%M%S%f")}_{row}'

            provider = {
                'id': pid, 'name': name, 'api_key': api_key,
                'base_url': base_url or 'https://api.deepseek.com/v1',
                'model': model or 'deepseek-chat'
            }
            new_providers.append(provider)
            if rb and rb.isChecked():
                default_id = pid

        if not default_id and new_providers:
            default_id = new_providers[0]['id']

        self.providers = new_providers
        self.default_provider_id = default_id
        save_config(self.providers, self.default_provider_id)
        self.update_provider_label()

    def update_provider_label(self):
        pname, api_key, base_url, model = self.get_default_provider()
        if pname and api_key:
            mask = api_key[:4] + '…' + api_key[-4:] if len(api_key) > 8 else '***'
            self.provider_label.setText(f'当前：{pname} · {model} · Key: {mask}')
        else:
            self.provider_label.setText('⚠ 未配置 API Provider → 点击左下「设置」')

    # ---------- 系统提示词 ----------
    def save_system_prompt(self):
        if not self.current_chat_id:
            return
        prompt = self.system_prompt_input.toPlainText().strip()
        cursor = self.conn.cursor()
        cursor.execute('UPDATE chats SET system_prompt = ? WHERE id = ?', (prompt, self.current_chat_id))
        self.conn.commit()
        self.current_system_prompt = prompt

    # ---------- 记忆 ----------
    def add_memory(self):
        if not self.current_chat_id:
            return
        tag = self.mem_tag_input.text().strip()
        content = self.mem_content_input.toPlainText().strip()
        if not content:
            return
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO memories (chat_id, tag, content, created_at) VALUES (?, ?, ?, ?)',
                      (self.current_chat_id, tag, content, datetime.now().isoformat()))
        self.conn.commit()
        self.mem_tag_input.clear()
        self.mem_content_input.clear()
        self.refresh_memory_list()

    def refresh_memory_list(self):
        if not self.current_chat_id:
            self.mem_filter.blockSignals(True)
            self.mem_filter.clear()
            self.mem_filter.addItem('全部')
            self.mem_filter.blockSignals(False)
            self.mem_list.clear()
            return
        cursor = self.conn.cursor()
        cursor.execute('SELECT DISTINCT tag FROM memories WHERE chat_id = ? AND tag IS NOT NULL AND tag != "" ORDER BY tag', (self.current_chat_id,))
        tags = [row[0] for row in cursor.fetchall()]
        current_filter = self.mem_filter.currentText() if self.mem_filter.count() > 0 else '全部'
        self.mem_filter.blockSignals(True)
        self.mem_filter.clear()
        self.mem_filter.addItem('全部')
        for t in tags:
            self.mem_filter.addItem(t)
        idx = self.mem_filter.findText(current_filter)
        if idx >= 0:
            self.mem_filter.setCurrentIndex(idx)
        self.mem_filter.blockSignals(False)

        self.mem_list.clear()
        filter_tag = self.mem_filter.currentText()
        cursor = self.conn.cursor()
        if filter_tag == '全部':
            cursor.execute('SELECT id, tag, content FROM memories WHERE chat_id = ? ORDER BY created_at DESC', (self.current_chat_id,))
        else:
            cursor.execute('SELECT id, tag, content FROM memories WHERE chat_id = ? AND tag = ? ORDER BY created_at DESC', (self.current_chat_id, filter_tag))
        for mid, tag, content in cursor.fetchall():
            display = f'[{tag}] {content}' if tag else content
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, mid)
            self.mem_list.addItem(item)

    def delete_memory(self, item):
        mid = item.data(Qt.UserRole)
        if mid:
            cursor = self.conn.cursor()
            cursor.execute('DELETE FROM memories WHERE id = ?', (mid,))
            self.conn.commit()
            self.refresh_memory_list()

    # ---------- 对话标题 / 自动记忆 / 清空 ----------
    def save_chat_title(self):
        if not self.current_chat_id:
            return
        title = self.chat_title_input.text().strip()
        if not title:
            title = '新会话'
        cursor = self.conn.cursor()
        cursor.execute('UPDATE chats SET title = ? WHERE id = ?', (title, self.current_chat_id))
        self.conn.commit()
        self.chat_title.setText(title)
        current_id = self.current_chat_id
        self.load_chats()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.data(Qt.UserRole) == current_id:
                self.chat_list.setCurrentRow(i)
                break
        self.chat_setting_label.setText(f'对话：{title}')
        self._refresh_chat_stats()

    def toggle_auto_memory(self):
        self._auto_memory_enabled = not self._auto_memory_enabled
        if self._auto_memory_enabled:
            self.auto_mem_switch.setText('✓ 自动提取记忆：已开启')
            self.auto_mem_switch.setChecked(True)
        else:
            self.auto_mem_switch.setText('○ 自动提取记忆：已关闭')
            self.auto_mem_switch.setChecked(False)

    def clear_current_chat(self):
        if not self.current_chat_id:
            return
        reply = QMessageBox.question(
            self, '清空对话消息',
            '确定清空当前对话的所有消息？\n（系统提示词、记忆、标题将保留）',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM messages WHERE chat_id = ?', (self.current_chat_id,))
        cursor.execute('UPDATE chats SET summary = NULL WHERE id = ?', (self.current_chat_id,))
        self.conn.commit()
        self.messages = []
        self._clear_chat_widgets()
        self.chat_content_layout.addStretch(1)
        self._show_empty_state()
        self._refresh_chat_stats()

    def _refresh_chat_stats(self):
        if not self.current_chat_id:
            self.chat_stats_label.setText('')
            return
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM messages WHERE chat_id = ?', (self.current_chat_id,))
        msg_n = cursor.fetchone()[0] or 0
        cursor.execute('SELECT COUNT(*) FROM memories WHERE chat_id = ?', (self.current_chat_id,))
        mem_n = cursor.fetchone()[0] or 0
        self.chat_stats_label.setText(f'当前对话：消息 {msg_n} 条 · 记忆 {mem_n} 条')


# ============================================================
#  启动
# ============================================================
def main():
    def _safe_excepthook(etype, value, tb):
        logger.error('未捕获异常', exc_info=(etype, value, tb))
        traceback.print_exception(etype, value, tb)
    sys.excepthook = _safe_excepthook

    logger.info('AI Chat 启动')
    app = QApplication(sys.argv)
    app.setStyle('Fusion')

    # 高 DPI 适配
    app.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    window = ChatWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
