"""Separate credential window: no secret enters geoprocessing history."""
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from otdem.credentials import CredentialError, read_key, remove_key, save_key


def main():
    root = tk.Tk()
    root.title("OpenTopography — API Key")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=20)
    frame.grid()
    ttk.Label(frame, text="OpenTopography DEM Downloader", font=("Segoe UI", 12, "bold")).grid(row=0, columnspan=3, sticky="w")
    ttk.Label(frame, text="Save one API key in your Windows Credential Manager.\n"
              "ArcGIS Pro tools and scripts running as you use this key.").grid(row=1, columnspan=3, sticky="w", pady=10)
    status = tk.StringVar()
    ttk.Label(frame, textvariable=status, wraplength=460).grid(row=2, columnspan=3, sticky="w", pady=6)
    ttk.Label(frame, text="New API key").grid(row=3, columnspan=3, sticky="w")
    entry = ttk.Entry(frame, show="•", width=60)
    entry.grid(row=4, columnspan=3, sticky="ew", pady=6)

    def refresh():
        try:
            key = read_key()
            status.set("Saved key: ••••" + key[-4:])
            key = None
        except CredentialError as error:
            status.set(str(error))

    def save():
        try:
            save_key(entry.get())
            entry.delete(0, tk.END)
            refresh()
            messagebox.showinfo("Key saved", "Saved securely. Authorization will be checked when you download.", parent=root)
        except CredentialError as error:
            messagebox.showerror("Could not save key", str(error), parent=root)

    def remove():
        if not messagebox.askyesno("Remove key", "Remove this plugin's saved key? This does not revoke it at OpenTopography.", parent=root):
            return
        try:
            remove_key()
            entry.delete(0, tk.END)
            refresh()
        except CredentialError as error:
            messagebox.showerror("Could not remove key", str(error), parent=root)

    def close():
        entry.delete(0, tk.END)
        root.destroy()

    ttk.Button(frame, text="Save / replace key", command=save).grid(row=5, column=0, sticky="w", pady=8)
    ttk.Button(frame, text="Remove saved key", command=remove).grid(row=5, column=1, padx=8)
    ttk.Button(frame, text="Close", command=close).grid(row=5, column=2, sticky="e")
    ttk.Button(frame, text="Get an OpenTopography API key ↗", command=lambda: webbrowser.open(
        "https://portal.opentopography.org/requestService?service=api")).grid(row=6, columnspan=3, sticky="w", pady=6)
    ttk.Label(frame, text="No API key is stored in toolbox parameters or project files.\n"
              "Other programs running as your Windows user may access saved credentials.",
              foreground="#555555").grid(row=7, columnspan=3, sticky="w", pady=6)
    root.protocol("WM_DELETE_WINDOW", close)
    refresh()
    entry.focus_set()
    root.mainloop()


if __name__ == "__main__":
    main()
