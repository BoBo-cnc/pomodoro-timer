#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
番茄钟 (Pomodoro Timer) - 桌面番茄工作法计时器
==============================================
纯 Python + tkinter 实现，无需额外依赖。

番茄工作法核心逻辑：
  工作 25 分钟 → 短休息 5 分钟 → 工作 25 分钟 → 短休息 5 分钟
  → 工作 25 分钟 → 短休息 5 分钟 → 工作 25 分钟 → 长休息 15 分钟
  → 循环往复

状态机：
  work ──(倒计时结束)──> short_break ──(倒计时结束)──> work ──> ...
  work ──(累计满4个番茄)──> long_break ──(倒计时结束)──> work ──> ...
"""

# ============================================================
# 导入依赖
# ============================================================
import tkinter as tk          # Python 标准 GUI 库，用于构建窗口和控件
from tkinter import ttk       # tkinter 的主题扩展，提供 Progressbar 等高级控件
import winsound               # Windows 系统提示音（Beep 蜂鸣），仅在 Windows 上可用
import threading              # 多线程，用于在后台线程中播放提示音，避免阻塞 UI


# ============================================================
# 配色方案 — 清透感浅色主题（参考小红书"9组配色"）
# ============================================================
# 主色调：薄荷绿 #b2e0dd ｜ 中性色：冷灰蓝 #ced9dd ｜ 点缀色：柔粉 #f7bcd0
COLORS = {
    "bg":           "#f0f4f5",   # 窗口背景色 — 极浅的薄荷灰（清透底色）
    "surface":      "#ffffff",   # 卡片/面板背景色 — 纯白（干净通透）
    "surface_alt":  "#f8fafa",   # 次级卡片背景 — 微冷白
    "text":         "#2c3e3e",   # 主文字颜色 — 深青灰（清晰不刺眼）
    "subtext":      "#7a9298",   # 次要文字颜色 — 灰蓝绿
    "work":         "#e8a0b4",   # 工作阶段标识色 — 柔粉（取自 #f7bcd0 加深）
    "short_break":  "#7ebdb5",   # 短休息标识色 — 薄荷绿（取自 #b2e0dd 加深）
    "long_break":   "#8daec7",   # 长休息标识色 — 雾蓝（与薄荷/粉色系协调）
    "accent":       "#6db3ab",   # 强调色 — 深薄荷绿（标题、进度条）
    "accent_light": "#d4eeea",   # 浅薄荷绿（进度条背景、悬停）
    "button":       "#e8f0f0",   # 按钮默认背景色 — 极浅薄荷
    "button_hover": "#d0e8e4",   # 按钮鼠标悬停时的背景色
    "button_text":  "#3d6560",   # 按钮文字颜色 — 深绿灰
    "progress_bg":  "#e2eceb",   # 进度条未填充部分的背景色 — 浅薄荷灰
    "border":       "#dce6e6",   # 边框/分隔线颜色
}


# ============================================================
# 主应用类
# ============================================================
class PomodoroApp:
    """
    番茄钟主应用

    核心状态变量说明：
    ┌──────────────┬──────────────────────────────────────┐
    │ 变量           │ 含义                                  │
    ├──────────────┼──────────────────────────────────────┤
    │ phase        │ 当前阶段: "work" / "short_break" /    │
    │              │           "long_break"                │
    │ remaining    │ 当前阶段剩余的秒数                      │
    │ running      │ 计时器是否正在运行                     │
    │ pomodoro_count│ 本轮已完成的番茄数 (0~3)              │
    │ _after_id    │ tkinter after() 回调 ID，用于取消定时器 │
    └──────────────┴──────────────────────────────────────┘
    """

    # ========== 时长配置（单位：秒） ==========
    WORK_TIME         = 25 * 60   # 工作时间：25 分钟
    SHORT_BREAK       = 5 * 60    # 短休息：5 分钟
    LONG_BREAK        = 15 * 60   # 长休息：15 分钟
    POMODOROS_PER_CYCLE = 4       # 每轮 4 个番茄后进入长休息

    # ============================================================
    # 初始化 — 创建窗口、初始化状态、构建 UI
    # ============================================================
    def __init__(self):
        # --- 创建主窗口 ---
        self.root = tk.Tk()                              # 创建 tkinter 根窗口
        self.root.title("🍅 番茄钟")                      # 设置窗口标题
        self.root.geometry("420x560")                    # 设置窗口初始大小（宽 x 高）
        self.root.resizable(False, False)                # 禁止用户拖拽调整窗口大小
        self.root.configure(bg=COLORS["bg"])             # 设置窗口背景色

        # --- 初始化运行时状态 ---
        self.phase            = "work"                   # 初始阶段：工作模式
        self.remaining        = self.WORK_TIME           # 初始倒计时：25 分钟（1500 秒）
        self.running          = False                    # 计时器默认不启动
        self.pomodoro_count   = 0                        # 完成的番茄数初始为 0
        self.sound_enabled    = tk.BooleanVar(value=True) # 提示音开关（默认开启），BooleanVar 会自动同步到 Checkbutton
        self.always_on_top    = tk.BooleanVar(value=False)# 窗口置顶开关（默认关闭）
        self._after_id        = None                     # 定时器 ID，用于取消已调度的回调

        # --- 构建用户界面 ---
        self._setup_ui()          # 创建所有控件（标签、按钮、进度条等）
        self._refresh_display()   # 根据初始状态刷新界面显示

        # --- 注册窗口关闭回调 ---
        # 当用户点击窗口右上角的 X 按钮时，调用 _on_close 清理资源
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ============================================================
    #  UI 构建方法
    # ============================================================

    def _setup_ui(self):
        """
        构建全部 UI 组件。

        UI 布局结构（从上到下）：
        ┌─────────────────────────────┐
        │        🍅 番茄钟 (标题)       │
        │        工  作  中 (阶段标签)   │
        │      ┌─────────────┐        │
        │      │   25:00     │ 计时器卡片│
        │      └─────────────┘        │
        │   ██████████░░░░░  60%      │  进度条
        │     🍅 🍅 ○ ○ (番茄计数)     │
        │   [ ▶ 开始 ] [ ⏸ 暂停 ]     │  控制按钮
        │        [ ↺ 重置 ]            │
        │   ☐ 窗口置顶  ☐ 🔔 提示音   │  设置选项
        └─────────────────────────────┘
        """
        # --- 主容器 Frame ---
        # 所有控件都放在这个 Frame 里面，padding 控制四周留白
        main = tk.Frame(self.root, bg=COLORS["bg"], padx=24, pady=20)
        main.pack(fill=tk.BOTH, expand=True)  # 填充整个窗口并随窗口扩展

        # --- ① 标题标签 ---
        tk.Label(
            main, text="🍅 番茄钟",
            font=("Microsoft YaHei UI", 22, "bold"),
            bg=COLORS["bg"], fg=COLORS["accent"]
        ).pack(pady=(0, 8))  # 上方 0 像素，下方 8 像素间距

        # --- ② 阶段标签（显示"工作中"/"短休息"/"长休息"）---
        # 保存为实例变量，因为后续需要动态修改其文字和颜色
        self.phase_label = tk.Label(
            main, text="工  作  中",
            font=("Microsoft YaHei UI", 13),
            bg=COLORS["bg"], fg=COLORS["work"]  # 初始为工作阶段的红色
        )
        self.phase_label.pack(pady=(0, 12))

        # --- ③ 计时器卡片（用白色面板包裹大号数字）---
        # 用白色 Frame 作为卡片背景，与浅灰背景形成层次感
        card = tk.Frame(main, bg=COLORS["surface"], relief=tk.FLAT,
                        highlightthickness=1, highlightbackground=COLORS["border"],
                        padx=30, pady=20)
        card.pack(pady=6)
        # 计时器数字 — 使用等宽字体 Consolas，确保数字变化时不会抖动
        self.timer_label = tk.Label(
            card, text="25:00",
            font=("Consolas", 56, "bold"),
            bg=COLORS["surface"], fg=COLORS["text"]
        )
        self.timer_label.pack()

        # --- ④ 进度条 ---
        # ttk.Progressbar 是主题化的进度条，比 tk 自带的更美观
        self.progress = ttk.Progressbar(
            main, length=340, mode="determinate",  # determinate = 确定模式（有具体百分比）
            style="Pomodoro.Horizontal.TProgressbar"  # 自定义样式名
        )
        self.progress.pack(pady=(14, 2))

        # 进度百分比文字（显示 "0%" ~ "100%"）
        self.progress_pct_label = tk.Label(
            main, text="0%",
            font=("Microsoft YaHei UI", 9),
            bg=COLORS["bg"], fg=COLORS["subtext"]
        )
        self.progress_pct_label.pack()

        # --- ⑤ 番茄计数圆点 ---
        # 4 个圆点，完成的显示 🍅，未完成的显示 ○
        dots_frame = tk.Frame(main, bg=COLORS["bg"])
        dots_frame.pack(pady=10)
        self._dot_labels = []  # 保存 4 个 Label 的引用，方便后续更新
        for i in range(self.POMODOROS_PER_CYCLE):
            lbl = tk.Label(dots_frame, text="○",
                           font=("Segoe UI", 22),
                           bg=COLORS["bg"], fg=COLORS["subtext"])
            lbl.pack(side=tk.LEFT, padx=6)  # 水平排列，左右各留 6 像素间距
            self._dot_labels.append(lbl)

        # --- ⑥ 控制按钮 ---
        # 第一行：开始 + 暂停（水平排列）
        btn_row1 = tk.Frame(main, bg=COLORS["bg"])
        btn_row1.pack(pady=(14, 4))

        self.start_btn = self._make_button(
            btn_row1, "▶  开 始", COLORS["short_break"], self.start_timer
        )
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.pause_btn = self._make_button(
            btn_row1, "⏸  暂 停", COLORS["accent"], self.pause_timer
        )
        self.pause_btn.pack(side=tk.LEFT, padx=5)
        self._set_btn_state(self.pause_btn, False)  # 暂停按钮初始为禁用状态

        # 第二行：重置（独占一行，宽度为两按钮之和）
        btn_row2 = tk.Frame(main, bg=COLORS["bg"])
        btn_row2.pack(pady=2)

        self.reset_btn = self._make_button(
            btn_row2, "↺  重 置", COLORS["work"], self.reset_timer, wide=True
        )
        self.reset_btn.pack()

        # --- ⑦ 设置选项（复选框）---
        settings_frame = tk.Frame(main, bg=COLORS["bg"])
        settings_frame.pack(pady=(16, 4))

        # "窗口置顶" 复选框 — 勾选后窗口始终在最前面
        self._make_checkbox(settings_frame, "窗口置顶", self.always_on_top,
                            self._toggle_always_on_top).pack(side=tk.LEFT, padx=14)
        # "提示音" 复选框 — 勾选后阶段结束时播放蜂鸣声
        self._make_checkbox(settings_frame, "🔔 提示音", self.sound_enabled,
                            lambda: None).pack(side=tk.LEFT, padx=14)

        # --- ⑧ 自定义进度条样式 ---
        # ttk.Style 允许我们覆盖默认控件的颜色
        style = ttk.Style()
        style.theme_use("default")  # 使用默认主题作为修改基础
        style.configure("Pomodoro.Horizontal.TProgressbar",
                        background=COLORS["accent"],       # 已填充部分的颜色 — 薄荷绿
                        troughcolor=COLORS["progress_bg"],  # 轨道（未填充部分）的颜色
                        bordercolor=COLORS["border"],       # 边框颜色
                        lightcolor=COLORS["accent"],        # 高光颜色
                        darkcolor=COLORS["accent"])         # 阴影颜色

    # ============================================================
    #  辅助 UI 方法
    # ============================================================

    def _make_button(self, parent, text, color, command, wide=False):
        """
        创建一个自定义扁平风格按钮。

        参数：
            parent  — 父容器
            text    — 按钮文字
            color   — 强调色（用于文字着色，区分功能）
            command — 点击回调函数
            wide    — True 表示宽按钮（22 字符宽），False 表示普通按钮（13 字符宽）
        """
        btn = tk.Button(
            parent, text=text,
            font=("Microsoft YaHei UI", 11, "bold"),
            bg=COLORS["button"],                      # 按钮背景色 — 浅薄荷
            fg=color,                                  # 按钮文字使用功能色
            activebackground=COLORS["button_hover"],   # 鼠标悬停时 — 稍深薄荷
            activeforeground=color,                    # 鼠标悬停时的文字色
            relief=tk.FLAT,                            # 扁平风格，无边框凸起
            bd=0,                                      # 边框宽度为 0
            padx=16, pady=8,                           # 文字与按钮边缘的内边距
            cursor="hand2",                            # 鼠标悬停时显示手型光标
            width=22 if wide else 13,                  # 按钮宽度（字符数）
            command=command
        )
        return btn

    def _set_btn_state(self, btn, enabled):
        """
        切换按钮的启用/禁用状态。

        启用时：浅色背景，可点击
        禁用时：更淡的背景，不可点击
        """
        if enabled:
            btn.configure(state=tk.NORMAL, bg=COLORS["button"])
        else:
            btn.configure(state=tk.DISABLED, bg=COLORS["surface_alt"])

    def _make_checkbox(self, parent, text, var, command):
        """
        创建一个自定义样式的复选框。

        参数：
            parent  — 父容器
            text    — 复选框旁边的文字
            var     — tkinter BooleanVar，存储勾选状态
            command — 勾选/取消勾选时的回调函数
        """
        cb = tk.Checkbutton(
            parent, text=text, variable=var, command=command,
            font=("Microsoft YaHei UI", 10),
            bg=COLORS["bg"], fg=COLORS["subtext"],
            selectcolor=COLORS["surface"],               # 勾选框的背景色
            activebackground=COLORS["bg"],               # 点击时的背景色
            activeforeground=COLORS["text"],             # 点击时的文字色
            relief=tk.FLAT, cursor="hand2"
        )
        return cb

    # ============================================================
    #  核心计时逻辑
    # ============================================================

    def _refresh_display(self):
        """
        刷新界面上的所有动态元素：
        1. 计时器数字（分:秒）
        2. 阶段标签（工作中/短休息/长休息）
        3. 进度条百分比
        4. 番茄计数圆点
        """
        # --- 1. 更新计时器数字 ---
        # divmod 同时返回商和余数：1500 秒 → (25, 0) → "25:00"
        mins, secs = divmod(self.remaining, 60)
        self.timer_label.configure(text=f"{mins:02d}:{secs:02d}")

        # --- 2. 更新阶段标签 ---
        # 根据当前阶段，切换文字和颜色
        phase_map = {
            "work":        ("工  作  中", COLORS["work"]),        # 粉红色
            "short_break": ("短 休 息",   COLORS["short_break"]),  # 绿色
            "long_break":  ("长 休 息",   COLORS["long_break"]),   # 蓝色
        }
        text, color = phase_map[self.phase]
        self.phase_label.configure(text=text, fg=color)

        # --- 3. 更新进度条 ---
        # 进度 = (已过时间 / 总时间) × 100
        total = self._total_seconds()  # 当前阶段的总秒数
        pct = int((total - self.remaining) / total * 100) if total > 0 else 0
        self.progress["value"] = pct
        self.progress_pct_label.configure(text=f"{pct}%")

        # --- 4. 更新番茄计数圆点 ---
        # 前 pomodoro_count 个显示 🍅，其余显示 ○
        for i in range(self.POMODOROS_PER_CYCLE):
            if i < self.pomodoro_count:
                self._dot_labels[i].configure(text="🍅", fg=COLORS["work"])
            else:
                self._dot_labels[i].configure(text="○", fg=COLORS["subtext"])

    def _total_seconds(self):
        """
        返回当前阶段的总秒数。

        不同阶段有不同的时长：
        - work:        25 分钟 (1500 秒)
        - short_break:  5 分钟 (300 秒)
        - long_break:  15 分钟 (900 秒)
        """
        if self.phase == "work":
            return self.WORK_TIME
        elif self.phase == "short_break":
            return self.SHORT_BREAK
        else:
            return self.LONG_BREAK

    # ============================================================
    #  计时控制方法（开始 / 暂停 / 重置）
    # ============================================================

    def start_timer(self):
        """
        开始或继续倒计时。

        调用后：
        - running 置为 True
        - 开始按钮变灰（禁用），暂停按钮变亮（启用）
        - 启动 _tick() 每秒回调
        """
        if self.running:
            return  # 已经在运行，忽略重复点击
        self.running = True
        self._set_btn_state(self.start_btn, False)   # 禁用"开始"按钮
        self._set_btn_state(self.pause_btn, True)    # 启用"暂停"按钮
        self._tick()  # 启动第一次 tick

    def _tick(self):
        """
        定时器核心 — 每秒被调用一次。

        执行流程：
        1. 检查 running 标志，如果已暂停则直接返回（停止递归）
        2. 如果 remaining > 0：减 1 秒 → 刷新显示 → 调度 1 秒后的下一次 _tick
        3. 如果 remaining == 0：设置 running=False → 触发阶段切换

        tkinter 的 after(1000, callback) 类似于 JavaScript 的 setTimeout，
        会在 1000 毫秒后在主线程中调用 callback。
        """
        if not self.running:
            return  # 计时器已被暂停，退出递归

        if self.remaining > 0:
            # 还有剩余时间：减 1 秒，刷新显示，1 秒后再来一次
            self.remaining -= 1
            self._refresh_display()
            # after(1000, self._tick) 返回一个 ID，保存到 _after_id
            # 后续可以用 after_cancel(_after_id) 来取消这个等待中的回调
            self._after_id = self.root.after(1000, self._tick)
        else:
            # 倒计时归零：停止运行，触发阶段结束逻辑
            self.running = False
            self._on_phase_end()

    def pause_timer(self):
        """
        暂停计时。

        操作：
        - running 置为 False → _tick() 中检测到后停止递归
        - 取消已调度但尚未执行的 after 回调（防止暂停后还触发一次 tick）
        - 按钮状态恢复：开始可用，暂停不可用
        """
        self.running = False
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)  # 取消等待中的 _tick 调用
            self._after_id = None
        self._set_btn_state(self.start_btn, True)
        self._set_btn_state(self.pause_btn, False)

    def reset_timer(self):
        """
        重置计时器到初始状态。

        无论当前在哪个阶段、完成了几个番茄，全部归零：
        - 回到工作阶段
        - 倒计时重置为 25 分钟
        - 番茄计数清零
        """
        self.running = False
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self.phase = "work"
        self.remaining = self.WORK_TIME
        self.pomodoro_count = 0
        self._set_btn_state(self.start_btn, True)
        self._set_btn_state(self.pause_btn, False)
        self._refresh_display()

    # ============================================================
    #  阶段切换逻辑
    # ============================================================

    def _on_phase_end(self):
        """
        当前阶段倒计时归零时调用。

        执行顺序：
        1. 播放提示音 + 弹出通知窗口
        2. 根据当前阶段决定下一个阶段：

           当前阶段          下一阶段          番茄计数变化
           ─────────        ─────────        ──────────────
           work             short_break      count += 1
           work (count=3)   long_break       count 清零
           short_break      work             count 不变
           long_break       work             count 不变

        3. 刷新界面
        4. 窗口短暂置顶以引起注意
        """
        # ① 通知用户
        self._notify_sound()   # 播放三声蜂鸣
        self._notify_popup()   # 弹出提醒窗口

        # ② 状态机：决定下一个阶段
        if self.phase == "work":
            # 刚完成一个工作番茄
            self.pomodoro_count += 1
            if self.pomodoro_count >= self.POMODOROS_PER_CYCLE:
                # 攒满 4 个番茄 → 进入长休息（15 分钟）
                self.phase = "long_break"
                self.remaining = self.LONG_BREAK
                self.pomodoro_count = 0  # 重置番茄计数，开始新一轮
            else:
                # 还没满 4 个 → 进入短休息（5 分钟）
                self.phase = "short_break"
                self.remaining = self.SHORT_BREAK
        else:
            # 刚结束一个休息（短休或长休）→ 回到工作阶段
            self.phase = "work"
            self.remaining = self.WORK_TIME

        # ③ 更新按钮状态和界面
        self._set_btn_state(self.start_btn, True)
        self._set_btn_state(self.pause_btn, False)
        self._refresh_display()

        # ④ 窗口短暂置顶，确保用户能看到（600 毫秒后恢复原来的置顶设置）
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(600, lambda: self.root.attributes(
            "-topmost", self.always_on_top.get()))

    # ============================================================
    #  通知方法（声音 + 弹窗）
    # ============================================================

    def _notify_sound(self):
        """
        播放三声提示音。

        使用 winsound.Beep(频率, 时长) 产生蜂鸣：
        - 频率 880Hz：类似 A5 音符，清脆但不刺耳
        - 时长 180ms：短促有力
        - 重复 3 次，间隔 120ms

        在子线程中执行，不会阻塞 UI 主线程。
        """
        if not self.sound_enabled.get():  # 用户关闭了提示音开关
            return

        def _beep():
            for _ in range(3):
                winsound.Beep(880, 180)       # 880Hz 蜂鸣，持续 180 毫秒
                import time; time.sleep(0.12)  # 间隔 120 毫秒
        # 启动守护线程（daemon=True 表示主窗口关闭时自动终止此线程）
        threading.Thread(target=_beep, daemon=True).start()

    def _notify_popup(self):
        """
        弹出番茄钟提醒窗口。

        窗口特性：
        - 显示在当前阶段结束时应展示的消息
        - 居中于主窗口
        - 5 秒后自动关闭
        - 用户也可以点击"知道了"手动关闭
        """
        # --- 创建弹窗 ---
        win = tk.Toplevel(self.root)          # Toplevel = 独立子窗口
        win.title("番茄钟提醒")
        win.geometry("280x110")
        win.resizable(False, False)
        win.configure(bg=COLORS["surface"])

        # --- 根据当前阶段选择提示文字 ---
        # 注意：此时 self.phase 还是"刚刚结束的阶段"
        #      work 结束 → 提示"休息一下吧"
        #      short_break/long_break 结束 → 提示"开始新的番茄"
        if self.phase == "work":
            msg = "🍅  工作时间结束！\n起来休息一下吧 ~"
        elif self.phase == "short_break":
            msg = "☕  短休息结束！\n准备开始新的番茄吧！"
        else:
            msg = "🌴  长休息结束！\n新一轮番茄开始！"

        # --- 消息文字 ---
        tk.Label(win, text=msg, font=("Microsoft YaHei UI", 12),
                 bg=COLORS["surface"], fg=COLORS["text"],
                 justify=tk.CENTER, wraplength=250   # 超过 250px 自动换行
                 ).pack(pady=18)

        # --- 关闭按钮 ---
        tk.Button(
            win, text="知道了", font=("Microsoft YaHei UI", 10, "bold"),
            bg=COLORS["accent"], fg="#ffffff",
            activebackground=COLORS["accent_light"],
            relief=tk.FLAT, padx=20, pady=4,
            cursor="hand2", command=win.destroy  # 点击后销毁弹窗
        ).pack()

        # --- 弹窗居中于主窗口 ---
        win.update_idletasks()  # 强制刷新以获取弹窗的实际宽高
        x = self.root.winfo_x() + (self.root.winfo_width() - 280) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 110) // 2
        win.geometry(f"+{x}+{y}")
        win.lift()        # 将弹窗提升到最前面
        win.focus_force() # 强制获取键盘焦点

        # --- 5 秒后自动销毁弹窗 ---
        win.after(5000, win.destroy)

    # ============================================================
    #  设置切换方法
    # ============================================================

    def _toggle_always_on_top(self):
        """
        切换窗口置顶状态。
        tkinter 的 attributes("-topmost", True/False) 控制窗口是否始终在最顶层。
        """
        self.root.attributes("-topmost", self.always_on_top.get())

    # ============================================================
    #  窗口关闭处理
    # ============================================================

    def _on_close(self):
        """
        关闭窗口时的清理工作。

        如果不取消 after 回调，关闭窗口后 tkinter 可能尝试
        更新一个已经不存在的控件，导致报错。
        """
        self.running = False                          # 停止计时
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)    # 取消等待中的定时器回调
        self.root.destroy()                           # 销毁窗口，退出主循环

    # ============================================================
    #  启动入口
    # ============================================================

    def run(self):
        """
        启动 tkinter 主循环。

        在执行 mainloop() 之前，先计算屏幕尺寸将窗口居中显示。
        mainloop() 是一个无限循环，持续监听用户操作（点击、键盘等）
        并分发事件，直到窗口被关闭。
        """
        # --- 窗口居中 ---
        self.root.update_idletasks()  # 强制刷新以获取窗口实际尺寸
        w, h = 420, 560               # 窗口宽高
        sw = self.root.winfo_screenwidth()   # 屏幕宽度
        sh = self.root.winfo_screenheight()  # 屏幕高度
        x = (sw - w) // 2             # 水平居中时的 x 坐标
        y = (sh - h) // 2             # 垂直居中时的 y 坐标
        self.root.geometry(f"{w}x{h}+{x}+{y}")  # 格式：宽x高+x坐标+y坐标

        # --- 进入事件循环 ---
        self.root.mainloop()


# ============================================================
# 程序入口
# ============================================================
# 只有当直接运行此文件时（python pomodoro.py）才启动应用。
# 如果被其他文件 import，则不会自动启动，方便作为模块使用。
if __name__ == "__main__":
    PomodoroApp().run()
