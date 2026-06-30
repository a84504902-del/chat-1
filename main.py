import os
import sys
import re
import json
import sqlite3
import requests
from datetime import datetime
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QScrollArea, QSizePolicy, QLineEdit, QStackedWidget, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QRadioButton,
    QButtonGroup
)
from PySide6.QtCore import Qt, QThread, Signal, QSize, QEvent
from PySide6.QtGui import QIcon, QColor


# 数据目录：始终放在"脚本/可执行文件"所在目录（PyInstaller 打包后即为 exe 目录）
# - 开发运行 .py：脚本所在目录
# - 打包运行 .exe：exe 所在目录
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
CONFIG_FILE = os.path.join(APP_DIR, 'config.json')
DB_FILE = os.path.join(APP_DIR, 'memory.db')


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
            pass
    return [], None


def save_config(providers, default_id):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                'providers': providers,
                'default_provider': default_id
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ============ 全局样式（用于所有滚动条） ============
GLOBAL_STYLE = """
QMainWindow { background-color: #1E1E22; }
QWidget { background-color: #1E1E22; color: #E4E4E7; }

QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 6px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #3F3F46;
    min-height: 30px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover { background: #52525B; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::sub-page:vertical, QScrollBar::add-page:vertical { background: transparent; }

QScrollBar:horizontal {
    border: none;
    background: transparent;
    height: 0px;
}

QListWidget {
    background-color: #1E1E22;
    border: none;
    outline: 0;
}
QListWidget::item {
    padding: 6px 12px;
    margin: 1px 8px;
    border-radius: 8px;
    color: #E4E4E7;
}
QListWidget::item:hover { background-color: #2A2A30; }
QListWidget::item:selected { background-color: #3F3F46; color: #FFFFFF; }

QLineEdit {
    background-color: #2A2A30;
    color: #E4E4E7;
    border: none;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
}
QLineEdit:focus { background-color: #32323A; }

QTextEdit {
    background-color: #2A2A30;
    color: #E4E4E7;
    border: none;
    border-radius: 14px;
    padding: 10px 14px;
    font-size: 13px;
}
QTextEdit:focus { background-color: #32323A; }

QPushButton {
    background-color: #3F3F46;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 13px;
}
QPushButton:hover { background-color: #52525B; }
QPushButton:pressed { background-color: #3F3F46; }
QPushButton:disabled { background-color: #2A2A30; color: #71717A; }

QComboBox {
    background-color: #2A2A30;
    color: #E4E4E7;
    border: none;
    border-radius: 10px;
    padding: 6px 14px;
    font-size: 13px;
}
QComboBox:hover { background-color: #32323A; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background-color: #2A2A30;
    color: #E4E4E7;
    border-radius: 8px;
    selection-background-color: #3F3F46;
    padding: 4px;
}

QTableWidget {
    background-color: #1E1E22;
    color: #E4E4E7;
    border: 1px solid #2A2A30;
    border-radius: 12px;
    font-size: 13px;
    gridline-color: #2A2A30;
}
QHeaderView::section {
    background-color: #141418;
    color: #A1A1AA;
    border: none;
    padding: 8px;
    font-weight: bold;
}
QTableWidget::item { padding: 6px 8px; }
QTableWidget::item:selected { background-color: #3F3F46; color: #FFFFFF; }

QTabWidget::pane {
    border: none;
    background: transparent;
    top: -1px;
}
QTabBar::tab {
    background: #2A2A30;
    color: #A1A1AA;
    padding: 8px 20px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-size: 13px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    background: #0A0A0E;
    color: #FFFFFF;
}
QTabBar::tab:hover:!selected { background-color: #32323A; color: #E4E4E7; }

QRadioButton {
    background-color: transparent;
    padding: 4px;
}
QRadioButton::indicator {
    width: 16px;
    height: 16px;
    border-radius: 8px;
    border: 2px solid #52525B;
    background-color: #1E1E22;
}
QRadioButton::indicator:checked {
    background-color: #6366F1;
    border: 2px solid #6366F1;
}
"""


class ChatWorker(QThread):
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, messages, api_key, base_url, model):
        super().__init__()
        self.messages = messages
        self.api_key = api_key
        self.base_url = base_url
        self.model = model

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
            self.error.emit('请求失败：' + str(e))


class ChatWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_chat_id = None
        self.current_system_prompt = ''
        self.messages = []
        self.worker = None
        self._summary_workers = []  # 保存摘要线程引用，避免 GC 回收
        self._auto_memory_enabled = True  # 自动记忆提取开关（默认开）
        self.providers, self.default_provider_id = load_config()
        self.init_db()
        self.init_ui()
        self.load_chats()
        # 安装全局事件过滤器，支持整窗快捷键（Esc / Ctrl+N / Ctrl+,）
        self.installEventFilter(self)

    def get_default_provider(self):
        if not self.providers:
            return None, None, None, None
        if self.default_provider_id:
            for p in self.providers:
                if p.get('id') == self.default_provider_id:
                    return p.get('name', ''), p.get('api_key', ''), p.get('base_url', ''), p.get('model', '')
        p = self.providers[0]
        return p.get('name', ''), p.get('api_key', ''), p.get('base_url', ''), p.get('model', '')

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

        # 迁移：给旧表补列（幂等，多次运行安全）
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

    # ============ 主结构 ============
    def init_ui(self):
        self.setWindowTitle('AI Chat')
        self.resize(1200, 780)
        self.setStyleSheet(GLOBAL_STYLE)

        # 外层水平布局：左侧栏 + 主区域
        outer = QWidget()
        self.setCentralWidget(outer)
        outer_layout = QHBoxLayout(outer)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # 左侧栏
        sidebar = QFrame()
        sidebar.setStyleSheet("background-color: #1E1E22;")
        sidebar.setFixedWidth(260)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(0, 12, 0, 12)
        sb_layout.setSpacing(8)

        # 聊天按钮（装饰）
        chat_mode_btn = QPushButton('💬  聊天界面')
        chat_mode_btn.setCursor(Qt.PointingHandCursor)
        chat_mode_btn.setStyleSheet("""
            QPushButton {
                background-color: #3F3F46; color: #FFFFFF; border: none;
                padding: 10px 12px; text-align: left; border-radius: 10px;
                margin: 0 12px; font-size: 13px; font-weight: bold;
            }
            QPushButton:hover { background-color: #52525B; }
        """)
        chat_mode_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        sb_layout.addWidget(chat_mode_btn)

        # 新建会话按钮
        new_chat_btn = QPushButton('＋  新建会话')
        new_chat_btn.setCursor(Qt.PointingHandCursor)
        new_chat_btn.setStyleSheet("""
            QPushButton {
                background-color: #2A2A30; color: #E4E4E7; border: none;
                padding: 8px 12px; text-align: left; border-radius: 8px;
                margin: 0 12px; font-size: 13px;
            }
            QPushButton:hover { background-color: #3F3F46; }
        """)
        new_chat_btn.clicked.connect(self.new_chat)
        sb_layout.addWidget(new_chat_btn)

        # 会话列表标题
        sessions_title = QLabel('   会话列表')
        sessions_title.setStyleSheet("color: #A1A1AA; font-size: 11px; padding: 6px 20px 4px 20px; background-color: transparent;")
        sb_layout.addWidget(sessions_title)

        self.chat_list = QListWidget()
        self.chat_list.setCursor(Qt.PointingHandCursor)
        self.chat_list.itemClicked.connect(self.on_chat_selected)
        sb_layout.addWidget(self.chat_list, 1)

        # 删除当前会话按钮
        del_chat_btn = QPushButton('🗑  删除当前会话')
        del_chat_btn.setCursor(Qt.PointingHandCursor)
        del_chat_btn.setStyleSheet("""
            QPushButton {
                background-color: #2A2A30; color: #E4E4E7; border: none;
                padding: 8px 12px; text-align: left; border-radius: 8px;
                margin: 0 12px; font-size: 13px;
            }
            QPushButton:hover { background-color: #3F1F1F; color: #FECACA; }
        """)
        del_chat_btn.clicked.connect(self.delete_current_chat)
        sb_layout.addWidget(del_chat_btn)

        # 设置按钮
        settings_mode_btn = QPushButton('⚙  设置')
        settings_mode_btn.setCursor(Qt.PointingHandCursor)
        settings_mode_btn.setStyleSheet("""
            QPushButton {
                background-color: #2A2A30; color: #E4E4E7; border: none;
                padding: 10px 12px; text-align: left; border-radius: 10px;
                margin: 0 12px; font-size: 13px;
            }
            QPushButton:hover { background-color: #3F3F46; }
        """)
        settings_mode_btn.clicked.connect(self.go_to_settings)
        sb_layout.addWidget(settings_mode_btn)

        outer_layout.addWidget(sidebar)

        # 主区域：StackedWidget
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet("background-color: #1E1E22;")
        outer_layout.addWidget(self.stacked_widget, 1)

        # ============ Page 0：聊天页 ============
        chat_page = QWidget()
        cp_layout = QVBoxLayout(chat_page)
        cp_layout.setContentsMargins(16, 16, 16, 16)
        cp_layout.setSpacing(0)

        # 黑色圆角聊天卡片（核心）
        self.chat_card = QFrame()
        self.chat_card.setAttribute(Qt.WA_StyledBackground, True)
        self.chat_card.setStyleSheet("""
            QFrame {
                background-color: #0A0A0E;
                border-radius: 20px;
            }
        """)
        card_layout = QVBoxLayout(self.chat_card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # 当前 Provider 信息
        self.provider_label = QLabel()
        self.provider_label.setAlignment(Qt.AlignLeft)
        self.provider_label.setStyleSheet("color: #71717A; font-size: 11px; padding: 12px 24px 4px 24px; background-color: transparent;")
        self.update_provider_label()
        card_layout.addWidget(self.provider_label)

        # 聊天标题
        self.chat_title = QLabel('选择或新建一个会话')
        self.chat_title.setAlignment(Qt.AlignLeft)
        self.chat_title.setStyleSheet("color: #E4E4E7; font-size: 15px; font-weight: bold; padding: 4px 24px 8px 24px; background-color: transparent;")
        card_layout.addWidget(self.chat_title)

        # 消息滚动区
        chat_scroll = QScrollArea()
        chat_scroll.setWidgetResizable(True)
        chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        chat_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        chat_scroll.setFrameShape(QFrame.NoFrame)
        chat_scroll.setStyleSheet("background-color: #0A0A0E; border: none;")

        self.chat_content = QWidget()
        self.chat_content.setStyleSheet("background-color: #0A0A0E;")
        self.chat_content_layout = QVBoxLayout(self.chat_content)
        self.chat_content_layout.setContentsMargins(20, 8, 20, 8)
        self.chat_content_layout.setSpacing(10)
        self.chat_content_layout.addStretch(1)
        chat_scroll.setWidget(self.chat_content)
        card_layout.addWidget(chat_scroll, 1)

        # 输入区（浅灰卡片）
        input_container = QFrame()
        input_container.setAttribute(Qt.WA_StyledBackground, True)
        input_container.setStyleSheet("""
            QFrame {
                background-color: #2A2A30;
                border-radius: 16px;
                margin: 8px 24px 20px 24px;
            }
        """)
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(14, 8, 8, 8)
        input_layout.setSpacing(8)

        self.input_box = QTextEdit()
        self.input_box.setFixedHeight(56)
        self.input_box.setPlaceholderText('输入消息（Enter 发送，Shift+Enter 换行）')
        self.input_box.setStyleSheet("""
            QTextEdit {
                background-color: transparent;
                color: #E4E4E7;
                border: none;
                padding: 6px 8px;
                font-size: 14px;
            }
            QScrollBar:vertical { width: 0px; }
        """)
        self.input_box.installEventFilter(self)
        input_layout.addWidget(self.input_box, 1)

        self.send_btn = QPushButton('↑')
        self.send_btn.setFixedSize(56, 56)
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.clicked.connect(self.send_message)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #6366F1;
                color: #FFFFFF;
                border: none;
                border-radius: 12px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #818CF8; }
            QPushButton:pressed { background-color: #4F46E5; }
            QPushButton:disabled { background-color: #3F3F46; color: #A1A1AA; }
        """)
        input_layout.addWidget(self.send_btn)

        card_layout.addWidget(input_container)
        cp_layout.addWidget(self.chat_card, 1)
        self.stacked_widget.addWidget(chat_page)
        self.chat_scroll = chat_scroll

        # ============ Page 1：设置页 ============
        self._build_settings_page()

    def _build_settings_page(self):
        settings_page = QWidget()
        sp_layout = QVBoxLayout(settings_page)
        sp_layout.setContentsMargins(16, 16, 16, 16)
        sp_layout.setSpacing(12)

        # 返回按钮 + 标题
        top_row = QHBoxLayout()
        back_btn = QPushButton('← 返回聊天')
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.setStyleSheet("""
            QPushButton {
                background-color: #0A0A0E;
                color: #E4E4E7;
                border: none;
                border-radius: 10px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #141418; }
        """)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        top_row.addWidget(back_btn)
        top_row.addStretch(1)
        settings_title = QLabel('设置')
        settings_title.setAlignment(Qt.AlignCenter)
        settings_title.setStyleSheet("color: #E4E4E7; font-size: 18px; font-weight: bold; background-color: transparent; padding: 0 20px;")
        top_row.addWidget(settings_title)
        top_row.addStretch(1)
        spacer = QLabel('')
        spacer.setFixedWidth(back_btn.sizeHint().width())
        top_row.addWidget(spacer)
        sp_layout.addLayout(top_row)

        # Tab 容器（黑色卡片）
        tab_card = QFrame()
        tab_card.setAttribute(Qt.WA_StyledBackground, True)
        tab_card.setStyleSheet("background-color: #0A0A0E; border-radius: 20px;")
        tab_card_layout = QVBoxLayout(tab_card)
        tab_card_layout.setContentsMargins(20, 20, 20, 20)
        tab_card_layout.setSpacing(12)

        tabs = QTabWidget()

        # ==================== Tab 0：当前对话设置 ====================
        chat_tab = QWidget()
        chat_layout = QVBoxLayout(chat_tab)
        chat_layout.setContentsMargins(8, 8, 8, 8)
        chat_layout.setSpacing(12)

        # 当前对话标识
        self.chat_setting_label = QLabel('对话：（未选择）')
        self.chat_setting_label.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent; padding: 4px 8px;")
        chat_layout.addWidget(self.chat_setting_label)

        # -- 系统提示词 --
        sp_box = QFrame()
        sp_box.setAttribute(Qt.WA_StyledBackground, True)
        sp_box.setStyleSheet("background-color: #141418; border-radius: 14px;")
        spb = QVBoxLayout(sp_box)
        spb.setContentsMargins(16, 12, 16, 12)
        spb.setSpacing(8)

        sp_title = QLabel('系统提示词（System Prompt）')
        sp_title.setStyleSheet("color: #E4E4E7; font-size: 13px; font-weight: bold; background-color: transparent;")
        spb.addWidget(sp_title)

        sp_hint = QLabel('这段文字会作为对话的第一条 system 消息，影响所有回复。每个对话独立保存。')
        sp_hint.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent;")
        sp_hint.setWordWrap(True)
        spb.addWidget(sp_hint)

        self.system_prompt_input = QTextEdit()
        self.system_prompt_input.setPlaceholderText('例如：你是一名贴心的助理，请用温暖的语气回复用户...')
        self.system_prompt_input.setFixedHeight(110)
        self.system_prompt_input.setStyleSheet("""
            QTextEdit {
                background-color: #1E1E22;
                color: #E4E4E7;
                border: none;
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 13px;
            }
        """)
        spb.addWidget(self.system_prompt_input)

        sp_save_row = QHBoxLayout()
        sp_save_row.addStretch(1)
        sp_save_btn = QPushButton('保存系统提示词')
        sp_save_btn.setCursor(Qt.PointingHandCursor)
        sp_save_btn.clicked.connect(self.save_system_prompt)
        sp_save_row.addWidget(sp_save_btn)
        spb.addLayout(sp_save_row)
        chat_layout.addWidget(sp_box)

        # -- 对话设置（标题 + 自动记忆开关 + 清空）--
        chat_opt_box = QFrame()
        chat_opt_box.setAttribute(Qt.WA_StyledBackground, True)
        chat_opt_box.setStyleSheet("background-color: #141418; border-radius: 14px;")
        cob = QVBoxLayout(chat_opt_box)
        cob.setContentsMargins(16, 12, 16, 12)
        cob.setSpacing(10)

        co_title = QLabel('对话设置')
        co_title.setStyleSheet("color: #E4E4E7; font-size: 13px; font-weight: bold; background-color: transparent;")
        cob.addWidget(co_title)

        # 标题编辑
        title_row = QHBoxLayout()
        title_lbl = QLabel('对话标题')
        title_lbl.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent;")
        title_lbl.setFixedWidth(60)
        self.chat_title_input = QLineEdit()
        self.chat_title_input.setPlaceholderText('新对话')
        self.chat_title_input.setStyleSheet("""
            QLineEdit {
                background-color: #1E1E22;
                color: #E4E4E7;
                border: none;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
            }
        """)
        title_save = QPushButton('保存')
        title_save.setCursor(Qt.PointingHandCursor)
        title_save.setStyleSheet("""
            QPushButton {
                background-color: #2A2A30;
                color: #E4E4E7;
                border: none;
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #3A3A44; }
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
        self.auto_mem_switch.setStyleSheet("""
            QPushButton {
                background-color: #1E3A2A;
                color: #74E39A;
                border: none;
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 13px;
                text-align: left;
            }
            QPushButton:unchecked {
                background-color: #2A2A30;
                color: #A1A1AA;
            }
            QPushButton:hover { background-color: #3A3A44; }
        """)
        self.auto_mem_switch.clicked.connect(self.toggle_auto_memory)
        cob.addWidget(self.auto_mem_switch)

        # 对话操作按钮行（清空当前对话）
        action_row = QHBoxLayout()
        action_row.addStretch(1)
        clear_btn = QPushButton('🗑 清空当前对话消息')
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #3A1A1A;
                color: #FF8A8A;
                border: none;
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #4A2A2A; }
        """)
        clear_btn.clicked.connect(self.clear_current_chat)
        action_row.addWidget(clear_btn)
        cob.addLayout(action_row)

        # 消息/记忆数量
        self.chat_stats_label = QLabel('')
        self.chat_stats_label.setStyleSheet("color: #71717A; font-size: 12px; background-color: transparent; padding-top: 4px;")
        cob.addWidget(self.chat_stats_label)

        chat_layout.addWidget(chat_opt_box)

        # -- 记忆管理 --
        mem_box = QFrame()
        mem_box.setAttribute(Qt.WA_StyledBackground, True)
        mem_box.setStyleSheet("background-color: #141418; border-radius: 14px;")
        mb = QVBoxLayout(mem_box)
        mb.setContentsMargins(16, 12, 16, 12)
        mb.setSpacing(8)

        mem_title = QLabel('对话记忆（仅当前对话生效）')
        mem_title.setStyleSheet("color: #E4E4E7; font-size: 13px; font-weight: bold; background-color: transparent;")
        mb.addWidget(mem_title)

        mem_tag_row = QHBoxLayout()
        mem_tag_label = QLabel('标签')
        mem_tag_label.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent;")
        mem_tag_label.setFixedWidth(60)
        self.mem_tag_input = QLineEdit()
        self.mem_tag_input.setPlaceholderText('例如：喜好、习惯、工作...')
        mem_tag_row.addWidget(mem_tag_label)
        mem_tag_row.addWidget(self.mem_tag_input, 1)
        mb.addLayout(mem_tag_row)

        self.mem_content_input = QTextEdit()
        self.mem_content_input.setPlaceholderText('输入记忆内容...')
        self.mem_content_input.setFixedHeight(50)
        self.mem_content_input.setStyleSheet("""
            QTextEdit {
                background-color: #1E1E22;
                color: #E4E4E7;
                border: none;
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 13px;
            }
        """)
        mb.addWidget(self.mem_content_input)

        mem_add_row = QHBoxLayout()
        mem_add_row.addStretch(1)
        mem_add_btn = QPushButton('＋ 添加记忆')
        mem_add_btn.setCursor(Qt.PointingHandCursor)
        mem_add_btn.clicked.connect(self.add_memory)
        mem_add_row.addWidget(mem_add_btn)
        mb.addLayout(mem_add_row)

        mem_filter_row = QHBoxLayout()
        mem_filter_label = QLabel('按标签筛选')
        mem_filter_label.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent;")
        mem_filter_label.setFixedWidth(80)
        self.mem_filter = QComboBox()
        self.mem_filter.addItem('全部')
        self.mem_filter.currentIndexChanged.connect(lambda _: self.refresh_memory_list())
        mem_filter_row.addWidget(mem_filter_label)
        mem_filter_row.addWidget(self.mem_filter, 1)
        mb.addLayout(mem_filter_row)

        self.mem_list = QListWidget()
        self.mem_list.itemDoubleClicked.connect(self.delete_memory)
        mb.addWidget(self.mem_list, 1)

        chat_layout.addWidget(mem_box, 1)

        tabs.addTab(chat_tab, '当前对话设置')

        # ==================== Tab 1：API 配置 ====================
        api_tab = QWidget()
        api_layout = QVBoxLayout(api_tab)
        api_layout.setContentsMargins(8, 8, 8, 8)
        api_layout.setSpacing(12)

        api_hint = QLabel('添加多个 AI 服务提供商，通过单选按钮选择默认使用。（全局设置，对所有对话生效）')
        api_hint.setStyleSheet("color: #A1A1AA; font-size: 12px; background-color: transparent; padding: 4px 8px;")
        api_hint.setWordWrap(True)
        api_layout.addWidget(api_hint)

        self.api_table = QTableWidget(0, 6)
        self.api_table.setHorizontalHeaderLabels(['默认', '名称', 'API Key', 'Base URL', '模型', '操作'])
        self.api_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.api_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.api_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.api_table.verticalHeader().setVisible(False)
        api_layout.addWidget(self.api_table, 1)

        api_btn_row = QHBoxLayout()
        api_btn_row.addStretch(1)
        add_api_btn = QPushButton('＋ 添加 Provider')
        add_api_btn.setCursor(Qt.PointingHandCursor)
        add_api_btn.clicked.connect(self.add_new_provider_row)
        api_btn_row.addWidget(add_api_btn)

        save_api_btn = QPushButton('保存设置')
        save_api_btn.setCursor(Qt.PointingHandCursor)
        save_api_btn.clicked.connect(self.save_api_settings)
        api_btn_row.addWidget(save_api_btn)
        api_layout.addLayout(api_btn_row)

        tabs.addTab(api_tab, 'API 配置')

        tab_card_layout.addWidget(tabs)
        sp_layout.addWidget(tab_card, 1)
        self.stacked_widget.addWidget(settings_page)

    # ============ 侧边栏 & 聊天逻辑 ============
    def load_chats(self):
        self.chat_list.clear()
        cursor = self.conn.cursor()
        # 同时统计每个会话的消息数量
        cursor.execute(
            'SELECT c.id, c.title, COUNT(m.id) '
            'FROM chats c LEFT JOIN messages m ON m.chat_id = c.id '
            'GROUP BY c.id, c.title, c.created_at ORDER BY c.created_at DESC'
        )
        rows = cursor.fetchall()
        for row in rows:
            cid, title, msg_n = row[0], row[1] or '新会话', row[2] or 0
            # 显示为：标题   (N 条)
            display = f'{title}   · {msg_n}'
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
        """删除当前选中的会话，及其所有消息、记忆、人物、关系。"""
        if not self.current_chat_id:
            return
        # 二次确认
        from PySide6.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self,
            '删除会话',
            '确定删除当前会话及其所有消息、记忆、人物、关系？\n此操作不可恢复。',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        chat_id = self.current_chat_id
        cursor = self.conn.cursor()

        # 级联删除该会话的所有相关数据
        cursor.execute('DELETE FROM messages WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM memories WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM persons WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM relations WHERE chat_id = ?', (chat_id,))
        cursor.execute('DELETE FROM chats WHERE id = ?', (chat_id,))
        self.conn.commit()

        # 重置当前状态
        self.current_chat_id = None
        self.current_system_prompt = ''
        self.messages = []

        # 清空聊天区
        for i in reversed(range(self.chat_content_layout.count())):
            item = self.chat_content_layout.itemAt(i)
            if item.widget():
                item.widget().deleteLater()
        self.chat_content_layout.addStretch(1)
        self.chat_title.setText('')

        # 重新加载列表；有其他会话则选中第一个，否则新建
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

        for i in reversed(range(self.chat_content_layout.count())):
            item = self.chat_content_layout.itemAt(i)
            if item.widget():
                item.widget().deleteLater()
        self.chat_content_layout.addStretch(1)

        cursor = self.conn.cursor()
        cursor.execute('SELECT title, system_prompt FROM chats WHERE id = ?', (chat_id,))
        row = cursor.fetchone()
        if row:
            self.chat_title.setText(row[0] or '')
            self.current_system_prompt = row[1] or ''

        cursor.execute('SELECT role, content FROM messages WHERE chat_id = ? ORDER BY created_at', (chat_id,))
        rows = cursor.fetchall()
        for role, content in rows:
            self.messages.append({'role': role, 'content': content})
            self.add_message(role, content)

    def add_message(self, role, content):
        # 外层容器，用于控制左右对齐
        row_widget = QWidget()
        row_widget.setStyleSheet("background-color: transparent;")
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 4, 0, 4)
        row_layout.setSpacing(0)

        # 计算气泡宽度：70%~90% 聊天区宽度
        chat_w = self.chat_content.width() if self.chat_content.width() > 100 else 900
        bubble_min_w = int(chat_w * 0.70)
        bubble_max_w = int(chat_w * 0.90)

        # 气泡
        bubble = QFrame()
        bubble.setAttribute(Qt.WA_StyledBackground, True)
        if role == 'user':
            bubble.setStyleSheet("""
                QFrame {
                    background-color: #3F3F46;
                    border-radius: 14px;
                    padding: 0px;
                }
            """)
            row_layout.addStretch(1)
            row_layout.addWidget(bubble)
        else:
            bubble.setStyleSheet("""
                QFrame {
                    background-color: #141418;
                    border-radius: 14px;
                    padding: 0px;
                }
            """)
            row_layout.addWidget(bubble)
            row_layout.addStretch(1)

        # 气泡宽度硬约束
        bubble.setMinimumWidth(bubble_min_w)
        bubble.setMaximumWidth(bubble_max_w)

        # 气泡内的文本
        inner_layout = QVBoxLayout(bubble)
        inner_layout.setContentsMargins(16, 12, 16, 12)
        text_label = QLabel(content)
        text_label.setWordWrap(True)
        text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text_label.setStyleSheet("color: #E4E4E7; font-size: 13px; background-color: transparent;")
        inner_layout.addWidget(text_label)

        self.chat_content_layout.insertWidget(self.chat_content_layout.count() - 1, row_widget)
        self.chat_scroll.verticalScrollBar().setValue(self.chat_scroll.verticalScrollBar().maximum())

    def eventFilter(self, obj, event):
        if obj == self.input_box and event.type() == QEvent.KeyPress:
            # Enter 发送（Shift+Enter 换行）
            if event.key() == Qt.Key_Return and not (event.modifiers() & Qt.ShiftModifier):
                self.send_message()
                return True
            # Esc 清空输入框
            if event.key() == Qt.Key_Escape:
                self.input_box.clear()
                return True
            # Ctrl+N 新建会话
            if event.key() == Qt.Key_N and (event.modifiers() & Qt.ControlModifier):
                self.new_chat()
                return True
            # Ctrl+, 打开设置页
            if event.key() == Qt.Key_Comma and (event.modifiers() & Qt.ControlModifier):
                self.go_to_settings()
                return True
        # 全局快捷键：聊天页也支持 Ctrl+N / Ctrl+,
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

        cursor.execute('SELECT title FROM chats WHERE id = ?', (self.current_chat_id,))
        row = cursor.fetchone()
        if row and row[0] == '新会话':
            new_title = content[:20] + '...' if len(content) > 20 else content
            cursor.execute('UPDATE chats SET title = ? WHERE id = ?', (new_title, self.current_chat_id))
            self.conn.commit()
            self.chat_title.setText(new_title)
            self.load_chats()
            for i in range(self.chat_list.count()):
                item = self.chat_list.item(i)
                if item.data(Qt.UserRole) == self.current_chat_id:
                    self.chat_list.setCurrentRow(i)
                    break

        # ========== 上下文组装：系统提示词 + 记忆 + 对话摘要 + 最近若干轮对话 ==========
        RECENT_ROUNDS = 15  # 保留最近 15 轮完整对话（让 AI 记得更久）
        SUMMARY_THRESHOLD = 16  # 消息总数超过 16 条（约 8 轮）时，自动生成摘要

        cursor = self.conn.cursor()

        # --- 系统提示词 + 对话摘要 + 记忆（仅当前对话）---
        cursor.execute('SELECT system_prompt, summary FROM chats WHERE id = ?', (self.current_chat_id,))
        chat_row = cursor.fetchone()
        system_prompt = chat_row[0] or ''
        summary_text = chat_row[1] or ''

        cursor.execute('SELECT tag, content FROM memories WHERE chat_id = ? ORDER BY created_at', (self.current_chat_id,))
        memories = cursor.fetchall()

        # --- 组合 system 消息（永远放最前面，保证不被截断）---
        # 顺序：系统提示词 → 已知记忆 → 对话摘要（记忆比摘要更重要，放前面）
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

        # --- 最近 RECENT_ROUNDS 轮完整对话（约 2*N 条消息）---
        total_msgs = len(self.messages)
        if total_msgs > 0:
            take = min(total_msgs, RECENT_ROUNDS * 2)
            recent = self.messages[-take:]
            # 确保第一条是 user 开头（避免被截断成 assistant 起头）
            if recent and recent[0]['role'] == 'assistant' and len(recent) > 1:
                recent = recent[1:]
            final_messages.extend(recent)

        # --- 判断是否需要生成新摘要：总消息数超过阈值 ---
        self._need_summary = (total_msgs >= SUMMARY_THRESHOLD) and self.messages

        self.send_btn.setEnabled(False)
        self.worker = ChatWorker(final_messages, api_key, base_url, model)
        self.worker.finished.connect(self.on_response)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_response(self, text):
        self.messages.append({'role': 'assistant', 'content': text})
        self.add_message('assistant', text)
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
                      (self.current_chat_id, text, datetime.now().isoformat()))
        self.conn.commit()
        self.send_btn.setEnabled(True)

        # 刷新侧边栏（消息数更新），并保持当前选中
        current_id = self.current_chat_id
        self.load_chats()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.data(Qt.UserRole) == current_id:
                self.chat_list.setCurrentRow(i)
                break

        # --- 如果需要生成新摘要：异步让AI总结 ---
        if getattr(self, '_need_summary', False):
            self._need_summary = False
            self._async_generate_summary()

        # --- 每轮回复后：异步尝试提取长期记忆 ---
        self._async_extract_memory(text)

    def _async_generate_summary(self):
        """让AI总结当前对话，存到 chats.summary。后台异步执行，不阻塞界面。"""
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
            # 关键：把 worker 存到实例列表，避免被 GC 回收导致窗口崩溃
            self._summary_workers.append(worker)

            cid = self.current_chat_id

            def _on_done(text, w=worker):
                try:
                    self._save_summary(cid, text)
                finally:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)

            def _on_err(_e, w=worker):
                # 摘要失败默默忽略，不要影响界面
                try:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)
                except Exception:
                    pass

            worker.finished.connect(_on_done)
            worker.error.connect(_on_err)
            worker.start()
        except Exception:
            pass

    def _async_extract_memory(self, ai_reply):
        """每轮对话后后台调用 AI 提取长期记忆。成功就写进 memories 表。"""
        try:
            if not self.current_chat_id or not self._auto_memory_enabled:
                return
            _, api_key, base_url, model = self.get_default_provider()
            if not api_key:
                return

            # 取最近一轮对话（用户提问 + AI 回答）作为提取素材
            last_user = ''
            for m in reversed(self.messages):
                if m.get('role') == 'user':
                    last_user = m.get('content', '') or ''
                    break
            if not last_user and not ai_reply:
                return

            # 极短回复（像"好的"/"嗯"）直接跳过，省 token
            short_ai = (ai_reply or '').strip()
            if len(short_ai) < 6 and len(last_user) < 10:
                return

            # 构造提取提示：让 AI 输出"【关键词】内容"一行一条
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
            # 保存在实例列表防止 GC
            self._summary_workers.append(worker)
            cid = self.current_chat_id

            def _on_done(text, w=worker):
                try:
                    self._save_extracted_memories(cid, text)
                except Exception:
                    pass
                finally:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)

            def _on_err(_e, w=worker):
                try:
                    if w in self._summary_workers:
                        self._summary_workers.remove(w)
                except Exception:
                    pass

            worker.finished.connect(_on_done)
            worker.error.connect(_on_err)
            worker.start()
        except Exception:
            pass

    def _save_extracted_memories(self, chat_id, raw_text):
        """解析 AI 返回的记忆文本并写入 memories 表（自动去重）。"""
        try:
            if not raw_text:
                return
            raw_text = str(raw_text).strip()
            if not raw_text or raw_text == '无' or raw_text.lower() == 'none' or raw_text.lower() == 'n/a':
                return

            # 解析每一行：支持 【关键词】内容 / [关键词]内容 / 1.关键词：内容 等格式
            lines = []
            for line in raw_text.splitlines():
                line = line.strip()
                if not line or line == '无':
                    continue
                # 去掉行首编号："1.xxx" / "1、xxx" / "- xxx"
                line = re.sub(r'^\s*[\-\*\d]+[\.\、\)\s]+', '', line).strip()
                if not line:
                    continue
                lines.append(line)

            if not lines:
                return

            # 提取每条记忆的 tag 和 content
            parsed = []  # list of (tag, content)
            for line in lines[:3]:  # 最多 3 条
                tag = ''
                content = line
                # 匹配 【xxx】... 或 [xxx]... 或 xxx：...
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
                    # 去掉开头可能的冒号/空格
                    rest = re.sub(r'^[\s\:\：\-\,，\.。]+', '', rest).strip()
                    if rest:
                        content = rest
                else:
                    # 没识别到关键词 → 用前几个字做 tag，或整句存
                    content = line
                    tag = line[:6] if len(line) > 6 else line

                tag = tag.strip()[:30] or '对话'
                content = content.strip()[:500]
                if content and content != '无':
                    parsed.append((tag, content))

            if not parsed:
                return

            # 去重：检查当前会话中是否已有相似内容（同一 tag+content 开头 60% 以上重合视为重复）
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
                    continue  # 完全重复，跳过
                # 内容相似度粗略检查：已有记忆包含这条内容的主要部分时也跳过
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
        except Exception:
            pass

    def _save_summary(self, chat_id, text):
        """把AI生成的摘要写入数据库。"""
        try:
            text = (text or '').strip()
            if not text:
                return
            cursor = self.conn.cursor()
            cursor.execute('UPDATE chats SET summary = ? WHERE id = ?', (text, chat_id))
            self.conn.commit()
        except Exception:
            pass

    def on_error(self, error_msg):
        self.messages.append({'role': 'assistant', 'content': error_msg})
        self.add_message('assistant', error_msg)
        self.send_btn.setEnabled(True)

    # ============ 设置页：跳转 ============
    def go_to_settings(self):
        if not self.current_chat_id:
            # 没有选择对话，先新建一个
            self.new_chat()
        # 更新对话标题 + 系统提示词 + 标题输入框 + 自动记忆开关 + 统计
        cursor = self.conn.cursor()
        cursor.execute('SELECT title, system_prompt FROM chats WHERE id = ?', (self.current_chat_id,))
        row = cursor.fetchone()
        if row:
            title = row[0] or ''
            self.chat_setting_label.setText(f'对话：{title}')
            self.system_prompt_input.setPlainText(row[1] or '')
            # 填充标题输入框
            self.chat_title_input.setText(title)
            # 同步自动记忆开关状态
            if self._auto_memory_enabled:
                self.auto_mem_switch.setText('✓ 自动提取记忆：已开启')
                self.auto_mem_switch.setChecked(True)
            else:
                self.auto_mem_switch.setText('○ 自动提取记忆：已关闭')
                self.auto_mem_switch.setChecked(False)
        # 刷新统计
        self._refresh_chat_stats()
        self.refresh_api_table()
        self.refresh_memory_list()
        self.stacked_widget.setCurrentIndex(1)

    # ============ 设置页：API ============
    def refresh_api_table(self):
        self.api_table.blockSignals(True)
        self.api_table.setRowCount(0)
        for provider in self.providers:
            row = self.api_table.rowCount()
            self.api_table.insertRow(row)

            # 默认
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

            key_item = QTableWidgetItem(provider.get('api_key', ''))
            self.api_table.setItem(row, 2, key_item)

            url_item = QTableWidgetItem(provider.get('base_url', 'https://api.deepseek.com/v1'))
            self.api_table.setItem(row, 3, url_item)

            model_item = QTableWidgetItem(provider.get('model', 'deepseek-chat'))
            self.api_table.setItem(row, 4, model_item)

            del_widget = QWidget()
            del_layout = QHBoxLayout(del_widget)
            del_layout.setContentsMargins(0, 0, 0, 0)
            del_btn = QPushButton('删除')
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setStyleSheet("""
                QPushButton { background-color: #7F1D1D; color: #FECACA; border-radius: 8px; padding: 6px 12px; font-size: 12px; }
                QPushButton:hover { background-color: #991B1B; }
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
        del_btn.setStyleSheet("""
            QPushButton { background-color: #7F1D1D; color: #FECACA; border-radius: 8px; padding: 6px 12px; font-size: 12px; }
            QPushButton:hover { background-color: #991B1B; }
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
                'id': pid,
                'name': name,
                'api_key': api_key,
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
            mask = api_key[:4] + '...' + api_key[-4:] if len(api_key) > 8 else '***'
            self.provider_label.setText(f'当前：{pname} · {model} · Key: {mask}')
        else:
            self.provider_label.setText('⚠ 未配置 API Provider → 点击左下「设置」')

    # ============ 设置页：系统提示词 ============
    def save_system_prompt(self):
        if not self.current_chat_id:
            return
        prompt = self.system_prompt_input.toPlainText().strip()
        cursor = self.conn.cursor()
        cursor.execute('UPDATE chats SET system_prompt = ? WHERE id = ?', (prompt, self.current_chat_id))
        self.conn.commit()
        self.current_system_prompt = prompt

    # ============ 设置页：记忆 ============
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
        # 刷新标签下拉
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

    # ============ 设置页：对话标题 / 自动记忆 / 清空对话 ============
    def save_chat_title(self):
        """保存当前对话的自定义标题，并刷新聊天页标题和侧边栏。"""
        if not self.current_chat_id:
            return
        title = self.chat_title_input.text().strip()
        if not title:
            title = '新会话'
        cursor = self.conn.cursor()
        cursor.execute('UPDATE chats SET title = ? WHERE id = ?', (title, self.current_chat_id))
        self.conn.commit()
        # 刷新聊天页顶部标题
        self.chat_title.setText(title)
        # 刷新侧边栏，并保持当前选中
        current_id = self.current_chat_id
        self.load_chats()
        for i in range(self.chat_list.count()):
            item = self.chat_list.item(i)
            if item.data(Qt.UserRole) == current_id:
                self.chat_list.setCurrentRow(i)
                break
        # 更新设置页顶部的对话标识
        self.chat_setting_label.setText(f'对话：{title}')
        # 更新统计信息
        self._refresh_chat_stats()

    def toggle_auto_memory(self):
        """切换自动记忆提取开关，同步按钮文字和背景色。"""
        self._auto_memory_enabled = not self._auto_memory_enabled
        if self._auto_memory_enabled:
            self.auto_mem_switch.setText('✓ 自动提取记忆：已开启')
            self.auto_mem_switch.setChecked(True)
        else:
            self.auto_mem_switch.setText('○ 自动提取记忆：已关闭')
            self.auto_mem_switch.setChecked(False)

    def clear_current_chat(self):
        """清空当前对话的所有消息（保留系统提示词、记忆、标题）。"""
        if not self.current_chat_id:
            return
        from PySide6.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self,
            '清空对话消息',
            '确定清空当前对话的所有消息？\n（系统提示词、记忆、标题将保留）',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM messages WHERE chat_id = ?', (self.current_chat_id,))
        # 同时清空摘要，避免旧摘要与新对话不符
        cursor.execute('UPDATE chats SET summary = NULL WHERE id = ?', (self.current_chat_id,))
        self.conn.commit()
        # 重置内存中消息列表
        self.messages = []
        # 清空界面上的气泡
        for i in reversed(range(self.chat_content_layout.count())):
            item = self.chat_content_layout.itemAt(i)
            if item.widget():
                item.widget().deleteLater()
        self.chat_content_layout.addStretch(1)
        # 刷新统计信息
        self._refresh_chat_stats()

    def _refresh_chat_stats(self):
        """刷新「当前对话设置」里的消息/记忆数量统计。"""
        if not self.current_chat_id:
            self.chat_stats_label.setText('')
            return
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM messages WHERE chat_id = ?', (self.current_chat_id,))
        msg_count = cursor.fetchone()
        msg_n = msg_count[0] if msg_count else 0
        cursor.execute('SELECT COUNT(*) FROM memories WHERE chat_id = ?', (self.current_chat_id,))
        mem_count = cursor.fetchone()
        mem_n = mem_count[0] if mem_count else 0
        self.chat_stats_label.setText(f'📊 当前对话：消息 {msg_n} 条 · 记忆 {mem_n} 条')




def main():
    # ========== 全局异常捕获：任何未捕获异常不会让窗口消失 ==========
    import traceback
    _old_excepthook = sys.excepthook

    def _safe_excepthook(etype, value, tb):
        try:
            traceback.print_exception(etype, value, tb)
        except Exception:
            pass
    sys.excepthook = _safe_excepthook

    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = ChatWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
