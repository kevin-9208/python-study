"""
桌面版语音助手（Tkinter + faster-whisper，离线识别）

安装依赖：
    pip install faster-whisper sounddevice numpy pyttsx3

运行：
    python voice_assistant.py

可选环境变量：
    WHISPER_MODEL   模型大小 tiny/base/small/medium，默认 small（首次运行会自动下载）
    AUDIO_DEVICE    麦克风设备编号，用 `python -m sounddevice` 查看列表
    LLM_API_KEY     设置后，内置指令答不上的问题会交给大模型（OpenAI 兼容接口）
    LLM_BASE_URL    默认 https://api.openai.com/v1
    LLM_MODEL       默认 gpt-4o-mini
"""
import collections
import json
import os
import queue
import re
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from datetime import datetime
from tkinter import ttk

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
BLOCK = 480                      # 30ms 一帧
SILENCE_BLOCKS = 30              # 约 0.9 秒静音视为说完
MAX_BLOCKS = 500                 # 单句最长约 15 秒
MIN_BLOCKS = 13                  # 少于约 0.4 秒的声音忽略
WAIT_SPEECH_SEC = 6              # 多久没开口就放弃本轮

LANGS = {
    "简体中文": ("zh", "以下是普通话的句子。"),
    "繁體中文": ("zh", "以下是普通話的句子。"),
    "English": ("en", None),
}
BG, PANEL, INK, MUTE, ACCENT, REC = "#E8EDF1", "#F6F8FA", "#14202B", "#5C6B78", "#2F5BFF", "#FF4F5A"
FONT = "Microsoft YaHei UI"


class Assistant:
    def __init__(self, root):
        self.root = root
        root.title("语音助手")
        root.geometry("560x720")
        root.minsize(420, 520)
        root.configure(bg=BG)

        self.q = queue.Queue()
        self.model = None
        self.active = False
        self.stop_flag = threading.Event()
        self.history = []
        self.level = 0.0
        self.cfg = {}

        self.lang_var = tk.StringVar(value="简体中文")
        self.tts_var = tk.BooleanVar(value=True)
        self.auto_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="正在加载识别模型…")

        self.build_ui()
        self.root.after(50, self.pump)
        threading.Thread(target=self.load_model, daemon=True).start()

    # ---------------- 界面 ----------------
    def build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCheckbutton", background=BG, foreground=INK, font=(FONT, 10))
        style.configure("TCombobox", font=(FONT, 10))

        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text="语音助手", bg=BG, fg=INK, font=(FONT, 18, "bold")).pack(side="left")
        combo = ttk.Combobox(top, textvariable=self.lang_var, values=list(LANGS), width=9, state="readonly")
        combo.pack(side="right")

        tk.Label(self.root, textvariable=self.status_var, bg=BG, fg=MUTE, font=(FONT, 10),
                 anchor="w").pack(fill="x", padx=16)

        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True, padx=16, pady=8)
        self.chat = tk.Text(frame, wrap="word", bg=BG, fg=INK, relief="flat", font=(FONT, 11),
                            state="disabled", cursor="arrow", padx=4, pady=4, spacing3=6)
        sb = ttk.Scrollbar(frame, command=self.chat.yview)
        self.chat.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.chat.pack(side="left", fill="both", expand=True)
        self.chat.tag_configure("user", background=INK, foreground=PANEL, justify="right",
                                lmargin1=90, lmargin2=90, rmargin=6, spacing1=6)
        self.chat.tag_configure("bot", background=PANEL, foreground=INK, justify="left",
                                lmargin1=6, lmargin2=6, rmargin=90, spacing1=6)
        self.chat.tag_configure("sys", foreground=MUTE, justify="center")

        self.meter = tk.Canvas(self.root, height=10, bg=BG, highlightthickness=0)
        self.meter.pack(fill="x", padx=16, pady=(0, 6))

        opts = tk.Frame(self.root, bg=BG)
        opts.pack(fill="x", padx=16)
        ttk.Checkbutton(opts, text="语音播报", variable=self.tts_var).pack(side="left")
        ttk.Checkbutton(opts, text="连续对话", variable=self.auto_var).pack(side="left", padx=12)

        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=16, pady=(8, 16))
        self.entry = tk.Entry(bottom, font=(FONT, 11), relief="flat", bg=PANEL, fg=INK,
                              highlightthickness=1, highlightbackground="#CBD5DD", highlightcolor=ACCENT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=9, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send_text())
        tk.Button(bottom, text="发送", command=self.send_text, relief="flat", bg=PANEL, fg=INK,
                  font=(FONT, 10), padx=12, pady=6, cursor="hand2").pack(side="left", padx=(0, 8))
        self.mic = tk.Button(bottom, text="🎤 说话", command=self.toggle, relief="flat", bg=ACCENT, fg="white",
                             font=(FONT, 11, "bold"), padx=16, pady=6, cursor="hand2", state="disabled")
        self.mic.pack(side="left")

        self.add_msg("sys", "点击“说话”，试试：现在几点 / 计算 12 乘以 8 / 定时 1 分钟 / 搜索 猫咪 / 讲个笑话")

    def add_msg(self, role, text):
        self.chat.configure(state="normal")
        self.chat.insert("end", f" {text} \n" if role != "sys" else f"{text}\n", role)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def pump(self):
        """主线程里处理后台线程发来的界面更新。"""
        try:
            while True:
                kind, *args = self.q.get_nowait()
                if kind == "msg":
                    self.add_msg(*args)
                elif kind == "status":
                    self.status_var.set(args[0])
                elif kind == "level":
                    self.level = self.level * 0.6 + args[0] * 0.4
                elif kind == "mic":
                    on = args[0]
                    self.mic.configure(text="■ 停止" if on else "🎤 说话", bg=REC if on else ACCENT)
                elif kind == "ready":
                    self.mic.configure(state="normal")
                elif kind == "clear":
                    self.chat.configure(state="normal")
                    self.chat.delete("1.0", "end")
                    self.chat.configure(state="disabled")
        except queue.Empty:
            pass
        self.draw_meter()
        self.root.after(50, self.pump)

    def draw_meter(self):
        w = self.meter.winfo_width()
        self.meter.delete("all")
        self.meter.create_rectangle(0, 3, w, 7, fill="#CBD5DD", width=0)
        if self.active:
            filled = min(1.0, self.level * 12) * w
            self.meter.create_rectangle(0, 3, filled, 7, fill=REC, width=0)

    def say(self, text):
        self.q.put(("status", text))

    def en(self):
        return LANGS[self.cfg.get("lang", self.lang_var.get())][0] == "en"

    def t(self, zh, en):
        return en if self.en() else zh

    # ---------------- 模型 ----------------
    def load_model(self):
        try:
            from faster_whisper import WhisperModel
            name = os.getenv("WHISPER_MODEL", "small")
            self.model = WhisperModel(name, device="cpu", compute_type="int8")
            self.say("点击“说话”开始")
            self.q.put(("ready",))
        except Exception as e:
            self.say("模型加载失败")
            self.q.put(("msg", "sys", f"模型加载失败：{e}\n首次运行需要联网下载模型。"))

    # ---------------- 录音 + 静音检测 ----------------
    def listen_once(self):
        device = os.getenv("AUDIO_DEVICE")
        device = int(device) if device and device.isdigit() else None
        pre = collections.deque(maxlen=10)
        frames, noise = [], []
        started, silence, threshold = False, 0, 0.015
        t0 = time.time()
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                            blocksize=BLOCK, device=device) as stream:
            while not self.stop_flag.is_set():
                data, _ = stream.read(BLOCK)
                x = data[:, 0]
                rms = float(np.sqrt(np.mean(x ** 2)))
                self.q.put(("level", rms))
                if len(noise) < 10:           # 开头约 0.3 秒用来估计环境噪音
                    noise.append(rms)
                    threshold = max(float(np.mean(noise)) * 3, 0.015)
                    pre.append(x)
                    continue
                if rms > threshold:
                    if not started:
                        started = True
                        frames.extend(pre)
                    frames.append(x)
                    silence = 0
                elif started:
                    frames.append(x)
                    silence += 1
                    if silence >= SILENCE_BLOCKS:
                        break
                else:
                    pre.append(x)
                    if time.time() - t0 > WAIT_SPEECH_SEC:
                        return None
                if started and len(frames) > MAX_BLOCKS:
                    break
        if self.stop_flag.is_set() or len(frames) < MIN_BLOCKS:
            return None
        return np.concatenate(frames)

    def transcribe(self, audio):
        code, prompt = LANGS[self.cfg["lang"]]
        segments, _ = self.model.transcribe(audio, language=code, beam_size=5,
                                            vad_filter=True, initial_prompt=prompt)
        return "".join(s.text for s in segments).strip()

    # ---------------- 对话流程 ----------------
    def toggle(self):
        if self.active:
            self.stop_flag.set()
            self.say("正在停止…")
            return
        self.stop_flag.clear()
        self.cfg = {"lang": self.lang_var.get(), "tts": self.tts_var.get(), "auto": self.auto_var.get()}
        threading.Thread(target=self.session, daemon=True).start()

    def session(self):
        self.active = True
        self.q.put(("mic", True))
        try:
            while not self.stop_flag.is_set():
                self.say(self.t("正在听…", "Listening…"))
                audio = self.listen_once()
                if audio is None:
                    if self.stop_flag.is_set() or not self.cfg["auto"]:
                        break
                    continue
                self.say(self.t("识别中…", "Transcribing…"))
                text = self.transcribe(audio)
                if not text:
                    if not self.cfg["auto"]:
                        break
                    continue
                if re.search(r"退出|再见|再見|拜拜|goodbye|bye", text.lower()) and self.cfg["auto"]:
                    self.q.put(("msg", "user", text))
                    self.reply(self.t("好的，再见！", "Goodbye!"))
                    break
                self.handle(text)
                if not self.cfg["auto"]:
                    break
        except Exception as e:
            self.q.put(("msg", "sys", f"出错了：{e}\n请检查麦克风是否可用（python -m sounddevice 可列出设备）。"))
        finally:
            self.active = False
            self.q.put(("mic", False))
            self.say(self.t("点击“说话”开始", "Click the mic to talk"))

    def send_text(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self.cfg = {"lang": self.lang_var.get(), "tts": self.tts_var.get(), "auto": False}
        threading.Thread(target=self.handle, args=(text,), daemon=True).start()

    def handle(self, text):
        self.q.put(("msg", "user", text))
        out = self.local_intent(text)
        if out is None:
            if os.getenv("LLM_API_KEY"):
                self.say(self.t("思考中…", "Thinking…"))
                try:
                    out = self.ask_llm(text)
                except Exception as e:
                    out = self.t(f"调用大模型失败：{e}", f"LLM request failed: {e}")
            else:
                out = self.t("我还不会这个。试试问时间、计算、定时、搜索，或设置 LLM_API_KEY 接入大模型。",
                             "I can't do that yet. Try time, math, timers, search, or set LLM_API_KEY.")
        self.reply(out)

    def reply(self, text):
        self.q.put(("msg", "bot", text))
        self.speak(text)

    # ---------------- 内置指令 ----------------
    def local_intent(self, text):
        s = text.lower()
        if re.search(r"清空|clear chat", s):
            self.history.clear()
            self.q.put(("clear",))
            return self.t("已清空对话。", "Chat cleared.")
        if re.search(r"几点|幾點|时间|時間|what time", s):
            return self.t("现在是 ", "It is ") + datetime.now().strftime("%H:%M:%S")
        if re.search(r"几号|幾號|日期|星期|今天|what.*date|what day|today", s):
            d = datetime.now()
            wd = "一二三四五六日"[d.weekday()]
            return d.strftime("%Y-%m-%d") + self.t(f" 星期{wd}", d.strftime(" %A"))
        if re.search(r"笑话|笑話|joke", s):
            jokes = (["Why do programmers prefer dark mode? Because light attracts bugs."] if self.en()
                     else ["程序员为什么喜欢黑色主题？因为光会吸引虫子，也就是 bug。",
                           "为什么程序员分不清万圣节和圣诞节？因为 Oct 31 等于 Dec 25。"])
            return jokes[int(time.time()) % len(jokes)]
        m = re.search(r"(?:定时|計時|计时|timer for|timer)\s*(\d+)\s*(秒|分钟|分鐘|分|小时|小時|seconds?|minutes?|hours?)", s)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            sec = n if re.search(r"秒|second", unit) else n * 3600 if re.search(r"时|時|hour", unit) else n * 60
            threading.Timer(sec, lambda: (self.q.put(("msg", "bot", self.t("定时结束了！", "Time is up!"))),
                                          self.speak(self.t("定时结束了", "Time is up")))).start()
            return self.t(f"好的，已设置 {n}{unit} 的定时。", f"Timer set for {n} {unit}.")
        m = re.search(r"(?:搜索|搜尋|查一下|search(?: for)?)\s*(.+)", text, re.I)
        if m:
            webbrowser.open("https://www.google.com/search?q=" + urllib.request.quote(m.group(1)))
            return self.t(f"已为你搜索“{m.group(1)}”。", f"Searching for “{m.group(1)}”.")
        m = re.search(r"(?:计算|計算|算一下|等于多少|calculate|what is|what's)\s*(.+)", s)
        if m:
            e = m.group(1)
            for a, b in [(r"乘以|乘|times|multiplied by|x", "*"), (r"除以|除|divided by|over", "/"),
                         (r"加上|加|plus", "+"), (r"减去|減去|减|減|minus", "-"), (r"[，,？?=等于]", "")]:
                e = re.sub(a, b, e)
            if re.fullmatch(r"[\d+\-*/().\s]+", e):
                try:
                    r = eval(e, {"__builtins__": {}}, {})
                    return f"{e.strip()} = {round(r, 6)}"
                except Exception:
                    pass
        if re.match(r"^(你好|您好|嗨|哈喽|hello|hi)\b", s):
            return self.t("你好，有什么可以帮你？", "Hello! How can I help?")
        return None

    def ask_llm(self, text):
        self.history.append({"role": "user", "content": text})
        base = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        system = self.t("你是简洁友好的语音助手。回答口语化，两三句话以内，不要使用 Markdown。",
                        "You are a concise, friendly voice assistant. Answer in two or three sentences, no Markdown.")
        body = json.dumps({"model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
                           "messages": [{"role": "system", "content": system}] + self.history[-12:]}).encode()
        req = urllib.request.Request(base + "/chat/completions", data=body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["LLM_API_KEY"]})
        with urllib.request.urlopen(req, timeout=30) as r:
            out = json.load(r)["choices"][0]["message"]["content"].strip()
        self.history.append({"role": "assistant", "content": out})
        return out

    # ---------------- 语音播报 ----------------
    def speak(self, text):
        if not self.cfg.get("tts"):
            return
        self.say(self.t("正在回答…", "Speaking…"))
        try:
            import pyttsx3
            engine = pyttsx3.init()
            want = ("english", "zira", "david") if self.en() else ("chinese", "huihui", "hanhan", "yaoyao", "kangkang")
            for v in engine.getProperty("voices"):
                if any(k in (v.name or "").lower() for k in want):
                    engine.setProperty("voice", v.id)
                    break
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception as e:
            self.q.put(("msg", "sys", f"语音播报失败：{e}"))


if __name__ == "__main__":
    root = tk.Tk()
    Assistant(root)
    root.mainloop()
