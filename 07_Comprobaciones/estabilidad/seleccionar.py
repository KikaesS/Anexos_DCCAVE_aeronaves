"""Selecciona una entrada sin interpretar la ruta como un comando."""
import sys
from estabilidad import main

if __name__ == "__main__":
    try:
        from tkinter import Tk, filedialog, TclError
    except ImportError:
        path = input("Ruta del archivo JSON: ").strip()
    else:
        try:
            root = Tk()
            root.withdraw()
            path = filedialog.askopenfilename(title="Seleccionar estudio",
                                              filetypes=[("Estudio JSON","*.json")])
            root.destroy()
        except TclError:
            path = input("Ruta del archivo JSON: ").strip()
    if path:
        sys.exit(main([sys.argv[1], path]))
