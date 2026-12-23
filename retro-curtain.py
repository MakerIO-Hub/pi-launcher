#!/usr/bin/env python3
import os
import signal
import tkinter as tk

with open("/tmp/retro-curtain.pid", "w") as f:
    f.write(str(os.getpid()))

root = tk.Tk()
root.title("Loading")
root.configure(bg="black")
root.attributes("-fullscreen", True)
root.attributes("-topmost", True)
root.config(cursor="none")

lbl = tk.Label(
    root,
    text="Loading...",
    fg="#F8FAFC",
    bg="black",
    font=("DejaVu Sans", 28, "bold"),
)
lbl.place(relx=0.5, rely=0.5, anchor="center")

dots = 3
def anim():
    global dots
    dots = (dots + 1) % 4
    lbl.config(text="Loading" + "." * dots)
    root.after(400, anim)

def drop_top():
    try:
        root.attributes("-topmost", False)
        root.lower()
    except Exception:
        pass

def handle_term(*_):
    try:
        root.destroy()
    except Exception:
        pass

signal.signal(signal.SIGTERM, handle_term)
signal.signal(signal.SIGINT, handle_term)
root.bind("<Escape>", lambda e: root.destroy())

root.after(400, anim)
root.after(900, drop_top)
root.mainloop()
