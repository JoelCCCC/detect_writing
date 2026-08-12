"""Real-time digital math-writing detector.

Draw numbers / math symbols / functions on the canvas with your mouse.
When you pause writing for a moment, the canvas is snapshotted and sent
to a local Ollama vision model, which transcribes the equation into
structured JSON shown in the side panel.
"""
import json
import threading
import tkinter as tk
from tkinter import ttk
from pathlib import Path

from PIL import Image, ImageDraw

from vision_client import recognize_math

CANVAS_W, CANVAS_H = 700, 400
PEN_WIDTH = 6
IDLE_MS = 1200  # ms of no drawing before triggering detection
SCRATCH_DIR = Path("/tmp/claude-1000/-home-lavid-writing-detect/0606ef41-a77f-437f-8fe4-243f38c201a8/scratchpad")
SNAPSHOT_PATH = SCRATCH_DIR / "canvas_snapshot.png"


class MathWritingApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Digital Math Writing Detector")

        self._build_ui()

        self.image = Image.new("RGB", (CANVAS_W, CANVAS_H), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.last_x = None
        self.last_y = None
        self.idle_job = None
        self.has_new_strokes = False
        self.detecting = False

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Write numbers / math symbols / functions below:").pack(anchor="w")

        self.canvas = tk.Canvas(left, width=CANVAS_W, height=CANVAS_H, bg="white", cursor="pencil")
        self.canvas.pack(pady=6)
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        btns = ttk.Frame(left)
        btns.pack(fill="x")
        ttk.Button(btns, text="Clear", command=self._clear).pack(side="left")
        ttk.Button(btns, text="Detect Now", command=self._trigger_detect).pack(side="left", padx=6)

        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(left, textvariable=self.status_var, foreground="gray").pack(anchor="w", pady=(4, 0))

        right = ttk.Frame(main, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)

        ttk.Label(right, text="Detected equation").pack(anchor="w")
        self.raw_var = tk.StringVar(value="")
        ttk.Label(right, textvariable=self.raw_var, font=("TkDefaultFont", 16, "bold")).pack(anchor="w", pady=(0, 8))

        ttk.Label(right, text="Structured JSON").pack(anchor="w")
        self.json_box = tk.Text(right, width=48, height=20, wrap="word")
        self.json_box.pack(fill="both", expand=True)

    def _on_press(self, event):
        self.last_x, self.last_y = event.x, event.y
        self._cancel_idle_timer()

    def _on_move(self, event):
        if self.last_x is not None:
            self.canvas.create_line(
                self.last_x, self.last_y, event.x, event.y,
                width=PEN_WIDTH, capstyle=tk.ROUND, smooth=True, fill="black",
            )
            self.draw.line(
                [self.last_x, self.last_y, event.x, event.y],
                fill="black", width=PEN_WIDTH, joint="curve",
            )
        self.last_x, self.last_y = event.x, event.y
        self.has_new_strokes = True

    def _on_release(self, event):
        self.last_x, self.last_y = None, None
        self._schedule_idle_timer()

    def _cancel_idle_timer(self):
        if self.idle_job is not None:
            self.root.after_cancel(self.idle_job)
            self.idle_job = None

    def _schedule_idle_timer(self):
        self._cancel_idle_timer()
        self.idle_job = self.root.after(IDLE_MS, self._trigger_detect)

    def _clear(self):
        self.canvas.delete("all")
        self.image = Image.new("RGB", (CANVAS_W, CANVAS_H), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.has_new_strokes = False
        self.raw_var.set("")
        self.json_box.delete("1.0", tk.END)
        self.status_var.set("Idle")

    def _trigger_detect(self):
        self.idle_job = None
        if not self.has_new_strokes or self.detecting:
            return
        self.has_new_strokes = False
        self.detecting = True
        self.status_var.set("Detecting...")

        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        self.image.save(SNAPSHOT_PATH)

        thread = threading.Thread(target=self._run_detection, daemon=True)
        thread.start()

    def _run_detection(self):
        try:
            result = recognize_math(str(SNAPSHOT_PATH))
            error = None
        except Exception as exc:  # network/ollama errors surfaced to UI
            result = None
            error = str(exc)
        self.root.after(0, self._on_detection_done, result, error)

    def _on_detection_done(self, result, error):
        self.detecting = False
        if error:
            self.status_var.set(f"Error: {error}")
            return
        self.status_var.set("Done")
        self.raw_var.set(result.get("raw_text") or "(nothing detected)")
        self.json_box.delete("1.0", tk.END)
        self.json_box.insert("1.0", json.dumps(result, indent=2))


def main():
    root = tk.Tk()
    MathWritingApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
