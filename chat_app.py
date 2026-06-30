import os
os.environ['DEEPSEEK_API_KEY'] = 'sk-d2b46e211a8e41beb6cab66ea3e6d1e9'

import json
import urllib.request
import sqlite3
import threading
from tkinter import *

COLOR = {
    'bg': '#1E1E22',
    'sidebar': '#1E1E22',
    'chat_card': '#141418',
    'input_bg': '#2A2A30',
    'text': '#E4E4E7',
    'text_mid': '#A1A1AA',
    'text_sub': '#71717A',
    'primary': '#6366F1',
    'user_bubble': '#2A2A30',
    'assistant_bubble': '#222228',
    'hover': '#2A2A30',
    'selected': '#323238'
}

FONT = {
    'title': ('Microsoft YaHei UI', 13, 'bold'),
    'body': ('Microsoft YaHei UI', 11),
    'small': ('Microsoft YaHei UI', 10),
    'tiny': ('Microsoft YaHei UI', 9)
}


class ChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title('AI Chat')
        self.root.geometry('1100x720')
        self.root.configure(bg=COLOR['bg'])
        self.root.minsize(850, 550)

        self.current_chat_id = None
        self.messages = []
        self.chat_items = []
        self.bubble_frames = []

        self.init_db()
        self.init_ui()
        self.load_chats()

    def init_db(self):
        self.conn = sqlite3.connect('memory.db')
        cursor = self.conn.cursor()
        cursor.execute('CREATE TABLE IF NOT EXISTS chats '
                      '(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, created_at TEXT)')
        cursor.execute('CREATE TABLE IF NOT EXISTS messages '
                      '(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, '
                      'role TEXT, content TEXT, created_at TEXT)')
        self.conn.commit()

    def init_ui(self):
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self.sidebar_frame = Frame(self.root, bg=COLOR['sidebar'], width=250)
        self.sidebar_frame.grid(row=0, column=0, sticky='nsw')
        self.sidebar_frame.grid_propagate(False)

        content_frame = Frame(self.root, bg=COLOR['bg'])
        content_frame.grid(row=0, column=1, sticky='nsew')
        content_frame.grid_rowconfigure(0, weight=1)
        content_frame.grid_columnconfigure(0, weight=1)

        self._setup_sidebar()
        self._setup_content_area(content_frame)

    def _setup_sidebar(self):
        header = Frame(self.sidebar_frame, bg=COLOR['sidebar'])
        header.pack(fill=X, pady=(18, 4), padx=16)
        Label(header, text='工作区', bg=COLOR['sidebar'], fg=COLOR['text'], font=FONT['title']).pack(side=LEFT, anchor='w')

        new_row = Frame(self.sidebar_frame, bg=COLOR['sidebar'])
        new_row.pack(fill=X, pady=(8, 4), padx=12)

        new_btn = Button(new_row, text='＋ 新建任务', bg=COLOR['sidebar'], fg=COLOR['text'],
                        font=FONT['body'], bd=0, highlightthickness=0,
                        cursor='hand2', justify=LEFT, anchor='w',
                        command=self.new_chat)
        new_btn.pack(fill=X, padx=4)
        new_btn.bind('<Enter>', lambda e: new_btn.config(bg=COLOR['hover']))
        new_btn.bind('<Leave>', lambda e: new_btn.config(bg=COLOR['sidebar']))

        section = Frame(self.sidebar_frame, bg=COLOR['sidebar'])
        section.pack(fill=X, pady=(10, 0), padx=16)
        Label(section, text='任务列表', bg=COLOR['sidebar'], fg=COLOR['text_sub'], font=FONT['small']).pack(anchor='w')

        list_container = Frame(self.sidebar_frame, bg=COLOR['sidebar'])
        list_container.pack(fill=BOTH, expand=True, pady=(4, 0))

        self.list_canvas = Canvas(list_container, bg=COLOR['sidebar'], highlightthickness=0)
        self.list_canvas.pack(side=LEFT, fill=BOTH, expand=True)

        list_scrollbar = Scrollbar(list_container, orient=VERTICAL, command=self.list_canvas.yview,
                                  bg=COLOR['sidebar'], troughcolor=COLOR['sidebar'],
                                  activebackground=COLOR['text_sub'])
        list_scrollbar.pack(side=RIGHT, fill=Y)
        self.list_canvas.configure(yscrollcommand=list_scrollbar.set)

        self.list_inner = Frame(self.list_canvas, bg=COLOR['sidebar'])
        self.list_canvas.create_window((0, 0), window=self.list_inner, anchor='nw')
        self.list_inner.bind('<Configure>', lambda e:
                            self.list_canvas.configure(scrollregion=self.list_canvas.bbox('all')))
        self.list_canvas.bind('<Configure>', lambda e:
                             self.list_canvas.itemconfigure(1, width=e.width))

        user_row = Frame(self.sidebar_frame, bg=COLOR['sidebar'])
        user_row.pack(fill=X, side=BOTTOM, pady=(10, 16), padx=12)

        user_btn = Button(user_row, text='叶衍\n免费版', bg=COLOR['sidebar'], fg=COLOR['text'],
                         font=FONT['small'], bd=0, highlightthickness=0,
                         cursor='hand2', justify=LEFT, anchor='w',
                         compound='left')
        user_btn.pack(fill=X, padx=4)
        user_btn.bind('<Enter>', lambda e: user_btn.config(bg=COLOR['hover']))
        user_btn.bind('<Leave>', lambda e: user_btn.config(bg=COLOR['sidebar']))

    def _setup_content_area(self, parent):
        bg_canvas = Canvas(parent, bg=COLOR['bg'], highlightthickness=0)
        bg_canvas.grid(row=0, column=0, sticky='nsew', padx=12, pady=12)
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        inner_frame = Frame(bg_canvas, bg=COLOR['chat_card'])
        inner_frame_id = bg_canvas.create_window((0, 0), window=inner_frame, anchor='nw')

        def resize_chat(event=None):
            w = bg_canvas.winfo_width()
            h = bg_canvas.winfo_height()
            bg_canvas.itemconfigure(inner_frame_id, width=w, height=h)
            bg_canvas.coords(inner_frame_id, 16, 16)
            bg_canvas.delete('bg')
            if w > 32 and h > 32:
                r = 16
                bg_canvas.create_rectangle(r, 0, w-r, h, fill=COLOR['chat_card'], outline='', tags='bg')
                bg_canvas.create_rectangle(0, r, w, h-r, fill=COLOR['chat_card'], outline='', tags='bg')
                bg_canvas.create_arc(0, 0, r*2, r*2, start=90, extent=90, fill=COLOR['chat_card'], outline='', tags='bg')
                bg_canvas.create_arc(w-r*2, 0, w, r*2, start=0, extent=90, fill=COLOR['chat_card'], outline='', tags='bg')
                bg_canvas.create_arc(0, h-r*2, r*2, h, start=180, extent=90, fill=COLOR['chat_card'], outline='', tags='bg')
                bg_canvas.create_arc(w-r*2, h-r*2, w, h, start=270, extent=90, fill=COLOR['chat_card'], outline='', tags='bg')
            inner_frame.configure(width=max(1, w-32), height=max(1, h-32))

        bg_canvas.bind('<Configure>', resize_chat)

        inner_frame.grid_rowconfigure(1, weight=1)
        inner_frame.grid_columnconfigure(0, weight=1)

        top_bar = Frame(inner_frame, bg=COLOR['chat_card'])
        top_bar.grid(row=0, column=0, sticky='ew', padx=20, pady=(16, 8))

        self.top_title = Label(top_bar, text='', bg=COLOR['chat_card'], fg=COLOR['text'], font=FONT['title'])
        self.top_title.pack(side=LEFT, anchor='w')

        chat_frame = Frame(inner_frame, bg=COLOR['chat_card'])
        chat_frame.grid(row=1, column=0, sticky='nsew', padx=20, pady=(0, 8))
        chat_frame.grid_rowconfigure(0, weight=1)
        chat_frame.grid_columnconfigure(0, weight=1)

        self.chat_canvas = Canvas(chat_frame, bg=COLOR['chat_card'], highlightthickness=0)
        self.chat_canvas.grid(row=0, column=0, sticky='nsew')

        scrollbar = Scrollbar(chat_frame, orient=VERTICAL, command=self.chat_canvas.yview,
                              bg=COLOR['chat_card'], troughcolor=COLOR['chat_card'],
                              activebackground=COLOR['text_sub'])
        scrollbar.grid(row=0, column=1, sticky='ns')
        self.chat_canvas.configure(yscrollcommand=scrollbar.set)

        self.chat_inner = Frame(self.chat_canvas, bg=COLOR['chat_card'])
        self.chat_canvas.create_window((0, 0), window=self.chat_inner, anchor='nw')
        self.chat_inner.bind('<Configure>', lambda e:
                            self.chat_canvas.configure(scrollregion=self.chat_canvas.bbox('all')))
        self.chat_canvas.bind('<Configure>', lambda e:
                             self.chat_canvas.itemconfigure(1, width=e.width))

        def on_mousewheel(event):
            self.chat_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
        self.chat_canvas.bind_all('<MouseWheel>', on_mousewheel)

        input_frame = Frame(inner_frame, bg=COLOR['input_bg'])
        input_frame.grid(row=2, column=0, sticky='ew', padx=20, pady=(0, 16))
        input_frame.grid_columnconfigure(0, weight=1)

        self.input_text = Text(input_frame, height=2, bd=0, bg=COLOR['input_bg'], fg=COLOR['text'],
                              font=FONT['body'], wrap=WORD, highlightthickness=0,
                              insertbackground=COLOR['text'], insertwidth=1,
                              relief='flat', padx=12, pady=8)
        self.input_text.grid(row=0, column=0, sticky='ew')
        self.input_text.bind('<Return>', self.send_message_event)

        send_btn = Button(input_frame, text='↑', bg=COLOR['primary'], fg='#FFFFFF',
                          font=('Microsoft YaHei UI', 12, 'bold'),
                          bd=0, highlightthickness=0, cursor='hand2',
                          width=4, height=2, command=self.send_message)
        send_btn.grid(row=0, column=1, sticky='e', padx=8)

        self.current_chat_title = ''

    def load_chats(self):
        for item in self.chat_items:
            item.destroy()
        self.chat_items = []

        cursor = self.conn.cursor()
        cursor.execute('SELECT id, title FROM chats ORDER BY created_at DESC')
        rows = cursor.fetchall()

        if not rows:
            empty = Label(self.list_inner, text='还没有任务', bg=COLOR['sidebar'], fg=COLOR['text_sub'], font=FONT['small'])
            empty.pack(fill=X, pady=12, padx=16, anchor='w')
            self.chat_items.append(empty)
        else:
            for row in rows:
                self._create_list_item(row[0], row[1], selected=(row[0] == self.current_chat_id))

        self.list_inner.update_idletasks()
        self.list_canvas.configure(scrollregion=self.list_canvas.bbox('all'))

    def _create_list_item(self, chat_id, title, selected=False):
        item_frame = Frame(self.list_inner, bg=COLOR['sidebar'] if not selected else COLOR['selected'])
        item_frame.pack(fill=X, padx=8)

        item_btn = Button(item_frame, text=title, bg=COLOR['sidebar'] if not selected else COLOR['selected'],
                         fg=COLOR['text'], font=FONT['small'], bd=0, highlightthickness=0,
                         cursor='hand2', justify=LEFT, anchor='w',
                         command=lambda: self.select_chat(chat_id))
        item_btn.pack(fill=X, padx=8, pady=6)
        item_btn.bind('<Enter>', lambda e, f=item_frame, b=item_btn: (f.config(bg=COLOR['hover']), b.config(bg=COLOR['hover'])))
        item_btn.bind('<Leave>', lambda e, f=item_frame, b=item_btn, s=selected: (f.config(bg=COLOR['selected'] if s else COLOR['sidebar']), b.config(bg=COLOR['selected'] if s else COLOR['sidebar'])))

        self.chat_items.append(item_frame)

    def new_chat(self):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO chats (title, created_at) VALUES ('新任务', datetime('now'))")
        self.conn.commit()
        chat_id = cursor.lastrowid
        self.load_chats()
        self.select_chat(chat_id)

    def select_chat(self, chat_id):
        self.current_chat_id = chat_id
        self.messages = []

        for frame in self.bubble_frames:
            frame.destroy()
        self.bubble_frames = []

        cursor = self.conn.cursor()
        cursor.execute('SELECT title FROM chats WHERE id = ?', (chat_id,))
        row = cursor.fetchone()
        if row:
            self.top_title.config(text=row[0])
            self.current_chat_title = row[0]

        cursor.execute('SELECT role, content FROM messages WHERE chat_id = ? ORDER BY created_at', (chat_id,))
        rows = cursor.fetchall()
        for role, content in rows:
            self.messages.append({'role': role, 'content': content})
            self.add_message(role, content)

        self.load_chats()

    def add_message(self, role, content):
        bubble_frame = Frame(self.chat_inner, bg=COLOR['chat_card'])
        bubble_frame.pack(fill=X, pady=(8, 0), padx=8)

        if role == 'user':
            bubble = Frame(bubble_frame, bg=COLOR['user_bubble'])
            bubble.pack(side=RIGHT, fill=X, padx=(100, 0))
            label = Label(bubble, text=content, bg=COLOR['user_bubble'], fg=COLOR['text'],
                         font=FONT['body'], justify=LEFT, wraplength=500, padx=16, pady=10)
            label.pack(anchor='e')
        else:
            bubble = Frame(bubble_frame, bg=COLOR['assistant_bubble'])
            bubble.pack(side=LEFT, fill=X, padx=(0, 100))
            label = Label(bubble, text=content, bg=COLOR['assistant_bubble'], fg=COLOR['text'],
                         font=FONT['body'], justify=LEFT, wraplength=500, padx=16, pady=10)
            label.pack(anchor='w')

        self.bubble_frames.append(bubble_frame)
        self.chat_inner.update_idletasks()
        self.chat_canvas.yview_moveto(1.0)

    def send_message_event(self, event):
        if event.state & 0x0004:
            self.input_text.insert(END, '\n')
            return 'break'
        self.send_message()
        return 'break'

    def send_message(self):
        content = self.input_text.get('1.0', END).strip()
        if not content:
            return

        self.input_text.delete('1.0', END)
        self.messages.append({'role': 'user', 'content': content})
        self.add_message('user', content)

        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, 'user', ?, datetime('now'))",
                      (self.current_chat_id, content))
        self.conn.commit()

        cursor.execute('SELECT title FROM chats WHERE id = ?', (self.current_chat_id,))
        row = cursor.fetchone()
        if row and row[0] == '新任务':
            new_title = content[:20] + '...' if len(content) > 20 else content
            cursor.execute('UPDATE chats SET title = ? WHERE id = ?', (new_title, self.current_chat_id))
            self.conn.commit()
            self.top_title.config(text=new_title)
            self.current_chat_title = new_title
            self.load_chats()

        self.messages.append({'role': 'assistant', 'content': '...'})
        self.add_message('assistant', '...')

        threading.Thread(target=self.fetch_response, daemon=True).start()

    def fetch_response(self):
        try:
            url = 'https://api.deepseek.com/v1/chat/completions'
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {os.environ["DEEPSEEK_API_KEY"]}'
            }

            data = {
                'model': 'deepseek-chat',
                'messages': self.messages[:-1]
            }

            req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode('utf-8'))
                response_text = result['choices'][0]['message']['content']

            self.messages[-1]['content'] = response_text
            self.bubble_frames[-1].destroy()
            self.bubble_frames.pop()
            self.add_message('assistant', response_text)

            cursor = self.conn.cursor()
            cursor.execute("INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, 'assistant', ?, datetime('now'))",
                          (self.current_chat_id, response_text))
            self.conn.commit()

        except Exception as e:
            self.messages[-1]['content'] = f'Error: {str(e)}'
            self.bubble_frames[-1].destroy()
            self.bubble_frames.pop()
            self.add_message('assistant', f'Error: {str(e)}')


if __name__ == '__main__':
    root = Tk()
    app = ChatApp(root)
    root.mainloop()