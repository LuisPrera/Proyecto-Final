"""Interfaz grafica del generador de codigo de tres direcciones.

Ejecutar:  py main.py     (compilador.py debe estar en la misma carpeta)
"""

import tkinter as tk
from tkinter import ttk

from compilador import (ErrorCompilacion, compilar, cuadruplos, ejecutar,
                        triples)

EJEMPLOS = {
    "If-Else": """a = 3;
b = 7;
if (a < b) {
    x = a + b * 2;
} else {
    x = a - b;
}""",
    "While": """i = 0;
suma = 0;
while (i < 10) {
    suma = suma + i;
    i = i + 1;
}""",
    "Do-While": """i = 1;
f = 1;
do {
    f = f * i;
    i = i + 1;
} while (i <= 5);""",
    "Lógicos": """a = 5;
b = 8;
c = 0;
if (a < b and not (c == 1) or a >= 100) {
    c = 1;
} else {
    c = 2;
}""",
    "Aritmética": """a = 4;
b = 6;
c = 9;
d = 4;
e = 8;
f = 3;
x = (a + b) * (c - d) / (e % 3) + -f;""",
}

DESCRIPCIONES = {
    "=": "Copia",
    "uminus": "Asignación unaria",
    "goto": "Salto incondicional",
    "if": "Salto condicional",
    "ifFalse": "Salto condicional negado",
    "label": "Etiqueta",
    "<": "Comparación", "<=": "Comparación", ">": "Comparación",
    ">=": "Comparación", "==": "Comparación", "!=": "Comparación",
}


def describir(operador):
    return DESCRIPCIONES.get(operador.split()[0], "Asignación binaria")


def texto_tac(codigo):
    """Etiquetas en su propia linea e instrucciones con sangria."""
    return "\n".join(ins.texto() if ins.op == "label" else "    " + ins.texto()
                     for ins in codigo)


class Aplicacion(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Generador de código de tres direcciones")
        self.geometry("1200x680")
        self.minsize(900, 520)

        estilo = ttk.Style(self)
        # apariencia nativa en Windows, 'clam' en otros sistemas
        estilo.theme_use("vista" if "vista" in estilo.theme_names() else "clam")
        estilo.configure("Treeview", rowheight=22)

        barra = ttk.Frame(self, padding=(10, 10, 10, 0))
        barra.pack(fill="x")
        ttk.Button(barra, text="Generar código  (F5)", command=self.generar).pack(side="left")
        ttk.Button(barra, text="Limpiar", command=self.limpiar).pack(side="left", padx=6)
        ttk.Label(barra, text="Ejemplo:").pack(side="left", padx=(20, 4))
        self.ejemplo = ttk.Combobox(barra, values=list(EJEMPLOS), state="readonly", width=14)
        self.ejemplo.pack(side="left")
        self.ejemplo.bind("<<ComboboxSelected>>", self.cargar_ejemplo)

        self.estado = ttk.Label(self, padding=10, anchor="w")
        self.estado.pack(side="bottom", fill="x")

        paneles = ttk.PanedWindow(self, orient="horizontal")
        paneles.pack(fill="both", expand=True, padx=10, pady=(10, 0))

        izquierda = ttk.LabelFrame(paneles, text="Código fuente", padding=6)
        self.entrada = self.crear_texto(izquierda, undo=True)
        paneles.add(izquierda, weight=2)

        pestanas = ttk.Notebook(paneles)
        paneles.add(pestanas, weight=3)

        marco = ttk.Frame(pestanas, padding=6)
        self.salida = self.crear_texto(marco, state="disabled", bg="#f4f4f4")
        pestanas.add(marco, text="Código de 3 direcciones")

        self.tabla_c = self.crear_tabla(pestanas, "Cuádruplos",
            ("#", "op", "arg1", "arg2", "resultado", "descripción"))
        self.tabla_t = self.crear_tabla(pestanas, "Triples",
            ("#", "op", "arg1", "arg2", "descripción"))
        self.tabla_v = self.crear_tabla(pestanas, "Ejecución",
            ("variable", "valor final", "descripción"))

        self.bind("<F5>", lambda e: self.generar())
        self.ejemplo.current(0)
        self.cargar_ejemplo()

    def crear_texto(self, padre, **opciones):
        texto = tk.Text(padre, font=("Consolas", 11), wrap="none", width=30,
                        padx=8, pady=6, **opciones)
        barra = ttk.Scrollbar(padre, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        texto.pack(side="left", fill="both", expand=True)
        texto.tag_configure("error", background="#ffd6d6")
        return texto

    def crear_tabla(self, pestanas, titulo, columnas):
        marco = ttk.Frame(pestanas, padding=6)
        pestanas.add(marco, text=titulo)
        tabla = ttk.Treeview(marco, columns=columnas, show="headings")
        for col in columnas:
            tabla.heading(col, text=col)
            if col == "descripción":
                tabla.column(col, anchor="w", width=190, minwidth=170)
            else:
                ancho = 40 if col == "#" else 80
                tabla.column(col, anchor="center", width=ancho, minwidth=40)
        barra = ttk.Scrollbar(marco, orient="vertical", command=tabla.yview)
        tabla.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        tabla.pack(side="left", fill="both", expand=True)
        return tabla

    def escribir_salida(self, texto):
        self.salida.configure(state="normal")
        self.salida.delete("1.0", "end")
        self.salida.insert("1.0", texto)
        self.salida.configure(state="disabled")

    def llenar(self, tabla, filas):
        tabla.delete(*tabla.get_children())
        for fila in filas:
            tabla.insert("", "end", values=[str(v) for v in fila])

    def vaciar_resultados(self):
        self.entrada.tag_remove("error", "1.0", "end")
        self.escribir_salida("")
        for tabla in (self.tabla_c, self.tabla_t, self.tabla_v):
            self.llenar(tabla, [])
        self.estado.configure(text="")

    def generar(self):
        self.vaciar_resultados()
        try:
            codigo = compilar(self.entrada.get("1.0", "end-1c"))
        except ErrorCompilacion as error:
            self.entrada.tag_add("error", f"{error.linea}.0", f"{error.linea}.end+1c")
            self.entrada.see(f"{error.linea}.0")
            self.estado.configure(text=f"✘ {error}", foreground="#b00020")
            return

        self.escribir_salida(texto_tac(codigo))
        self.llenar(self.tabla_c, [(*f, describir(f[1])) for f in cuadruplos(codigo)])
        self.llenar(self.tabla_t, [(*f, describir(f[1])) for f in triples(codigo)])
        mensaje = "✔ Entrada válida. Código de 3 direcciones generado."

        try:
            valores, sin_valor = ejecutar(codigo)
            # temporales: resultados que no salen de una asignacion del usuario
            variables = {ins.res for ins in codigo if ins.op == "="}
            temporales = {ins.res for ins in codigo if ins.op not in
                          ("=", "label", "goto", "if", "ifFalse")} - variables
            self.llenar(self.tabla_v, [
                (nombre, valor, "Temporal" if nombre in temporales else "Variable")
                for nombre, valor in valores.items()])
            if sin_valor:
                mensaje += f" (Se tomó 0 para: {', '.join(sin_valor)})"
        except RuntimeError as error:
            mensaje += f" Ejecución detenida: {error}"
        self.estado.configure(text=mensaje, foreground="#1b7f2a")

    def limpiar(self):
        self.entrada.delete("1.0", "end")
        self.ejemplo.set("")
        self.vaciar_resultados()

    def cargar_ejemplo(self, evento=None):
        self.entrada.delete("1.0", "end")
        self.entrada.insert("1.0", EJEMPLOS[self.ejemplo.get()])
        self.generar()


if __name__ == "__main__":
    Aplicacion().mainloop()