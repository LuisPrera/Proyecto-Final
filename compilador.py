"""
Generador de código de tres direcciones.

Fases:
  1. Analisis lexico     -> tokenizar()
  2. Analisis sintactico -> Parser (descendente recursivo, construye el AST)
  3. Generacion de TAC   -> Generador (recorre el AST en postorden)
  4. Representaciones    -> cuadruplos() y triples()
  5. Ejecucion del TAC   -> ejecutar() (sirve para validar las operaciones)

Gramatica:
  programa   -> sentencia*
  sentencia  -> id = expr ;
              | if ( expr ) sentencia [ else sentencia ]
              | while ( expr ) sentencia
              | do sentencia while ( expr ) ;
              | { sentencia* }
  expr       -> conj ( (or | ||) conj )*
  conj       -> negacion ( (and | &&) negacion )*
  negacion   -> (not | !) negacion | relacional
  relacional -> suma [ (< | <= | > | >= | == | !=) suma ]
  suma       -> termino ( (+ | -) termino )*
  termino    -> unario ( (* | / | %) unario )*
  unario     -> - unario | primario
  primario   -> numero | id | true | false | ( expr )
"""

import re
from dataclasses import dataclass


class ErrorCompilacion(Exception):
    def __init__(self, tipo, mensaje, linea, columna):
        super().__init__(f"Error {tipo} en línea {linea}, columna {columna}: {mensaje}")
        self.linea = linea
        self.columna = columna


# ---------------------------------------------------------------- 1. LEXICO

@dataclass
class Token:
    tipo: str      # NUM, ID, PR (palabra reservada), SIM, FIN
    valor: str
    linea: int
    columna: int


RESERVADAS = {"if", "else", "while", "do", "and", "or", "not", "true", "false"}
EQUIVALENTES = {"&&": "and", "||": "or", "!": "not"}

PATRON = re.compile(r"""
    (?P<COMENTARIO>//[^\n]*)
  | (?P<SALTO>\n)
  | (?P<ESPACIO>[ \t\r]+)
  | (?P<NUM>\d+(?:\.\d+)?(?![A-Za-z_\d.]))
  | (?P<ID>[A-Za-z_]\w*)
  | (?P<SIM><=|>=|==|!=|&&|\|\||[-+*/%<>=!(){};])
  | (?P<ERROR>\d[\w.]*|.)
""", re.VERBOSE | re.ASCII)


def tokenizar(codigo):
    tokens, linea, inicio = [], 1, 0
    for m in PATRON.finditer(codigo):
        tipo, valor = m.lastgroup, m.group()
        columna = m.start() - inicio + 1
        if tipo == "SALTO":
            linea, inicio = linea + 1, m.end()
        elif tipo in ("ESPACIO", "COMENTARIO"):
            continue
        elif tipo == "ERROR":
            raise ErrorCompilacion("léxico", f"símbolo no reconocido '{valor}'", linea, columna)
        elif tipo == "ID" and valor.lower() in RESERVADAS:
            tokens.append(Token("PR", valor.lower(), linea, columna))
        elif valor in EQUIVALENTES:
            tokens.append(Token("PR", EQUIVALENTES[valor], linea, columna))
        else:
            tokens.append(Token(tipo, valor, linea, columna))
    tokens.append(Token("FIN", "fin de archivo", linea, len(codigo) - inicio + 1))
    return tokens


# ---------------------------------------------------------------- 2. SINTACTICO

@dataclass
class Nodo:
    clase: str           # num, id, bool, bin, rel, and, or, not, neg, asig, if, while, do, bloque
    valor: str = None
    hijos: tuple = ()
    token: Token = None


RELACIONALES = ("<", "<=", ">", ">=", "==", "!=")
CONDICIONES = ("rel", "and", "or", "not", "bool")


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    @property
    def actual(self):
        return self.tokens[self.pos]

    def error(self, mensaje, token=None, tipo="sintáctico"):
        t = token or self.actual
        raise ErrorCompilacion(tipo, mensaje, t.linea, t.columna)

    def es(self, *valores):
        return self.actual.tipo in ("PR", "SIM") and self.actual.valor in valores

    def avanzar(self):
        t = self.actual
        self.pos += 1
        return t

    def esperar(self, valor):
        if not self.es(valor):
            self.error(f"se esperaba '{valor}' y se encontró '{self.actual.valor}'")
        return self.avanzar()

    # --- sentencias
    def programa(self):
        lista = []
        while self.actual.tipo != "FIN":
            lista.append(self.sentencia())
        if not lista:
            self.error("no hay código para analizar")
        return Nodo("bloque", hijos=tuple(lista))

    def sentencia(self):
        t = self.actual
        if self.es("{"):
            self.avanzar()
            lista = []
            while not self.es("}"):
                if self.actual.tipo == "FIN":
                    self.error("falta cerrar la llave '}'")
                lista.append(self.sentencia())
            self.avanzar()
            return Nodo("bloque", hijos=tuple(lista), token=t)
        if self.es("if"):
            self.avanzar()
            cond = self.condicion()
            hijos = [cond, self.sentencia()]
            if self.es("else"):
                self.avanzar()
                hijos.append(self.sentencia())
            return Nodo("if", hijos=tuple(hijos), token=t)
        if self.es("while"):
            self.avanzar()
            cond = self.condicion()
            return Nodo("while", hijos=(cond, self.sentencia()), token=t)
        if self.es("do"):
            self.avanzar()
            cuerpo = self.sentencia()
            self.esperar("while")
            cond = self.condicion()
            self.esperar(";")
            return Nodo("do", hijos=(cuerpo, cond), token=t)
        if t.tipo == "ID":
            self.avanzar()
            self.esperar("=")
            expr = self.aritmetica(self.expr())
            self.esperar(";")
            return Nodo("asig", t.valor, (expr,), t)
        self.error(f"sentencia no válida, no puede iniciar con '{t.valor}'")

    def condicion(self):
        self.esperar("(")
        cond = self.logica(self.expr())
        self.esperar(")")
        return cond

    # --- validacion de tipos
    def aritmetica(self, nodo):
        if nodo.clase in CONDICIONES:
            self.error("se esperaba una operación aritmética, no una condición",
                       nodo.token, "semántico")
        return nodo

    def logica(self, nodo):
        if nodo.clase not in CONDICIONES:
            self.error("se esperaba una condición (por ejemplo a < b)",
                       nodo.token, "semántico")
        return nodo

    # --- expresiones, de menor a mayor precedencia
    def expr(self):
        nodo = self.conjuncion()
        while self.es("or"):
            t = self.avanzar()
            nodo = Nodo("or", "or", (self.logica(nodo), self.logica(self.conjuncion())), t)
        return nodo

    def conjuncion(self):
        nodo = self.negacion()
        while self.es("and"):
            t = self.avanzar()
            nodo = Nodo("and", "and", (self.logica(nodo), self.logica(self.negacion())), t)
        return nodo

    def negacion(self):
        if self.es("not"):
            t = self.avanzar()
            return Nodo("not", "not", (self.logica(self.negacion()),), t)
        return self.relacional()

    def relacional(self):
        nodo = self.suma()
        if self.es(*RELACIONALES):
            t = self.avanzar()
            nodo = Nodo("rel", t.valor,
                        (self.aritmetica(nodo), self.aritmetica(self.suma())), t)
        return nodo

    def binaria(self, siguiente, *operadores):
        nodo = siguiente()
        while self.es(*operadores):
            t = self.avanzar()
            nodo = Nodo("bin", t.valor,
                        (self.aritmetica(nodo), self.aritmetica(siguiente())), t)
        return nodo

    def suma(self):
        return self.binaria(self.termino, "+", "-")

    def termino(self):
        return self.binaria(self.unario, "*", "/", "%")

    def unario(self):
        if self.es("-"):
            t = self.avanzar()
            return Nodo("neg", "-", (self.aritmetica(self.unario()),), t)
        return self.primario()

    def primario(self):
        t = self.actual
        if t.tipo in ("NUM", "ID"):
            self.avanzar()
            return Nodo(t.tipo.lower(), t.valor, token=t)
        if self.es("true", "false"):
            self.avanzar()
            return Nodo("bool", t.valor, token=t)
        if self.es("("):
            self.avanzar()
            nodo = self.expr()
            self.esperar(")")
            return nodo
        self.error(f"se esperaba un número, variable o '(' y se encontró '{t.valor}'")


# ---------------------------------------------------------------- 3. GENERACION DE TAC

@dataclass
class Instruccion:
    op: str            # +, -, *, /, %, uminus, =, label, goto, if, ifFalse
    arg1: str = ""
    arg2: str = ""
    res: str = ""      # temporal, variable o etiqueta destino
    rel: str = ""      # operador relacional de los saltos condicionales

    def texto(self):
        if self.op == "label":
            return f"{self.res}:"
        if self.op == "goto":
            return f"goto {self.res}"
        if self.op in ("if", "ifFalse"):
            return f"{self.op} {self.arg1} {self.rel} {self.arg2} goto {self.res}"
        if self.op == "=":
            return f"{self.res} = {self.arg1}"
        if self.op == "uminus":
            return f"{self.res} = - {self.arg1}"
        return f"{self.res} = {self.arg1} {self.op} {self.arg2}"


class Generador:
    def __init__(self, variables):
        self.codigo = []
        self.variables = variables   # para que un temporal no choque con una variable
        self.n_temp = 0
        self.n_etiq = 0

    def nuevo_temp(self):
        self.n_temp += 1
        while f"t{self.n_temp}" in self.variables:
            self.n_temp += 1
        return f"t{self.n_temp}"

    def nueva_etiqueta(self):
        self.n_etiq += 1
        return f"L{self.n_etiq}"

    def gen(self, op, arg1="", arg2="", res="", rel=""):
        self.codigo.append(Instruccion(op, arg1, arg2, res, rel))

    def expresion(self, n):
        """Genera el codigo de una expresion y devuelve su direccion."""
        if n.clase in ("num", "id"):
            return n.valor
        if n.clase == "neg":
            a = self.expresion(n.hijos[0])
            t = self.nuevo_temp()
            self.gen("uminus", a, res=t)
            return t
        a = self.expresion(n.hijos[0])
        b = self.expresion(n.hijos[1])
        t = self.nuevo_temp()
        self.gen(n.valor, a, b, t)
        return t

    def saltar(self, n, destino, cuando):
        """Salta a 'destino' si la condicion n vale 'cuando' (cortocircuito)."""
        if n.clase == "rel":
            a = self.expresion(n.hijos[0])
            b = self.expresion(n.hijos[1])
            self.gen("if" if cuando else "ifFalse", a, b, destino, n.valor)
        elif n.clase == "bool":
            if (n.valor == "true") == cuando:
                self.gen("goto", res=destino)
        elif n.clase == "not":
            self.saltar(n.hijos[0], destino, not cuando)
        else:
            izq, der = n.hijos
            # or saltando en verdadero / and saltando en falso: basta un operando
            if (n.clase == "or") == cuando:
                self.saltar(izq, destino, cuando)
                self.saltar(der, destino, cuando)
            else:
                seguir = self.nueva_etiqueta()
                self.saltar(izq, seguir, not cuando)
                self.saltar(der, destino, cuando)
                self.gen("label", res=seguir)

    def sentencia(self, n):
        if n.clase == "bloque":
            for hijo in n.hijos:
                self.sentencia(hijo)
        elif n.clase == "asig":
            direccion = self.expresion(n.hijos[0])
            self.gen("=", direccion, res=n.valor)
        elif n.clase == "if":
            falso = self.nueva_etiqueta()
            fin = self.nueva_etiqueta() if len(n.hijos) == 3 else None
            self.saltar(n.hijos[0], falso, False)
            self.sentencia(n.hijos[1])
            if fin:
                self.gen("goto", res=fin)
            self.gen("label", res=falso)
            if fin:
                self.sentencia(n.hijos[2])
                self.gen("label", res=fin)
        elif n.clase == "while":
            inicio, fin = self.nueva_etiqueta(), self.nueva_etiqueta()
            self.gen("label", res=inicio)
            self.saltar(n.hijos[0], fin, False)
            self.sentencia(n.hijos[1])
            self.gen("goto", res=inicio)
            self.gen("label", res=fin)
        elif n.clase == "do":
            inicio = self.nueva_etiqueta()
            self.gen("label", res=inicio)
            self.sentencia(n.hijos[0])
            self.saltar(n.hijos[1], inicio, True)


def compilar(codigo_fuente):
    """Devuelve la lista de instrucciones TAC o lanza ErrorCompilacion."""
    tokens = tokenizar(codigo_fuente)
    try:
        arbol = Parser(tokens).programa()
        generador = Generador({t.valor for t in tokens if t.tipo == "ID"})
        generador.sentencia(arbol)
    except RecursionError:
        raise ErrorCompilacion("sintáctico", "demasiados niveles de anidamiento", 1, 1)
    return generador.codigo


def formatear_tac(codigo):
    """Texto con las etiquetas en la misma linea de la instruccion."""
    lineas, pendiente = [], ""
    for ins in codigo:
        if ins.op == "label":
            if pendiente:
                lineas.append(pendiente)
            pendiente = ins.texto()
        else:
            lineas.append(f"{pendiente:<6}{ins.texto()}")
            pendiente = ""
    if pendiente:
        lineas.append(pendiente)
    return "\n".join(lineas)


# ---------------------------------------------------------------- 4. CUADRUPLOS Y TRIPLES

def cuadruplos(codigo):
    """Filas (#, op, arg1, arg2, resultado)."""
    return [(i, ins.op + (f" {ins.rel}" if ins.rel else ""), ins.arg1, ins.arg2, ins.res)
            for i, ins in enumerate(codigo)]


def triples(codigo):
    """Filas (#, op, arg1, arg2). Los temporales se sustituyen por (posicion)."""
    filas, posicion = [], {}
    variables = {ins.res for ins in codigo if ins.op == "="}
    temporales = {ins.res for ins in codigo
                  if ins.op not in ("=", "label", "goto", "if", "ifFalse")} - variables

    def ref(x):
        return posicion.get(x, x)

    def agregar(op, a="", b=""):
        filas.append((len(filas), op, a, b))
        return f"({len(filas) - 1})"

    for ins in codigo:
        if ins.op in ("label", "goto"):
            agregar(ins.op, ins.res)
        elif ins.op in ("if", "ifFalse"):
            # un triple solo admite dos argumentos: comparacion y salto van aparte
            comparacion = agregar(ins.rel, ref(ins.arg1), ref(ins.arg2))
            agregar(ins.op, comparacion, ins.res)
        elif ins.op == "=":
            agregar("=", ins.res, ref(ins.arg1))
        else:
            p = agregar(ins.op, ref(ins.arg1), ref(ins.arg2))
            if ins.res in temporales:
                posicion[ins.res] = p
    return filas


# ---------------------------------------------------------------- 5. EJECUCION

OPERACIONES = {
    "+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
    "/": lambda a, b: a / b, "%": lambda a, b: a % b,
    "<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


def ejecutar(codigo, limite=100_000):
    """
    Ejecuta el TAC. Devuelve (valores_finales, variables_sin_inicializar).
    Las variables sin valor previo empiezan en 0. Lanza RuntimeError.
    """
    etiquetas = {ins.res: i for i, ins in enumerate(codigo) if ins.op == "label"}
    memoria, sin_valor = {}, []

    def valor(x):
        if x[0].isdigit():
            return float(x) if "." in x else int(x)
        if x not in memoria:
            memoria[x] = 0
            sin_valor.append(x)
        return memoria[x]

    pc = pasos = 0
    try:
        while pc < len(codigo):
            ins = codigo[pc]
            pasos += 1
            if pasos > limite:
                raise RuntimeError(f"Se superaron {limite} pasos: posible ciclo infinito.")
            if ins.op == "goto":
                pc = etiquetas[ins.res]
                continue
            if ins.op in ("if", "ifFalse"):
                resultado = OPERACIONES[ins.rel](valor(ins.arg1), valor(ins.arg2))
                if resultado == (ins.op == "if"):
                    pc = etiquetas[ins.res]
                    continue
            elif ins.op == "=":
                memoria[ins.res] = valor(ins.arg1)
            elif ins.op == "uminus":
                memoria[ins.res] = -valor(ins.arg1)
            elif ins.op != "label":
                r = OPERACIONES[ins.op](valor(ins.arg1), valor(ins.arg2))
                if isinstance(r, int) and r.bit_length() > 4000:
                    raise RuntimeError("Un valor creció demasiado.")
                memoria[ins.res] = r
            pc += 1
    except ZeroDivisionError:
        raise RuntimeError(f"División entre cero en: {codigo[pc].texto()}")
    except OverflowError:
        raise RuntimeError(f"Número demasiado grande en: {codigo[pc].texto()}")
    return memoria, sin_valor
