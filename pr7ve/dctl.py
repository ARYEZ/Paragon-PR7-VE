"""DCTL files (Resolve's DaVinci CTL colour transforms), no Qt, no MLT.

A DCTL is a small C-like program whose `transform(p_Width, p_Height, p_X, p_Y, p_R, p_G, p_B)` returns each pixel's
new colour. PR7-VE runs the colour-only ones: the program is read by our own tokenizer and parser into a tree and
evaluated here over numpy arrays (never handed to Python's exec / eval, so a file can't run code), once over the
grade's 33^3 grid, and the result is used like a .cube in the node's LUT slot (`grade._user_lut`).

What's understood: comments, `#define NAME number`, `DEFINE_UI_PARAMS` (sliders, value boxes, check boxes and combo
boxes, at their default values), `__CONSTANT__` values, helper `__DEVICE__` functions (float / int / bool / float3
arguments and results), declarations, = += -= *= /=, `.x .y .z`, if / else (each pixel takes its own branch: masks),
`?:`, && || !, comparisons, casts, `make_float3` and the `_powf` family of maths functions. Refused with a reason
(`DctlError`): a transform that reads the pixel's place or the frame size (p_X, p_Y, p_Width, p_Height: not a colour
transform, so not a LUT), loops, textures (`_tex2D`), arrays and anything else unknown.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

MAX_SIZE = 256 * 1024
POSITION = {"p_X", "p_Y", "p_Width", "p_Height"}
TYPES = {"float", "int", "bool", "float3", "void", "unsigned", "const"}


class DctlError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------- tokens
TOKEN = re.compile(r"""
    (?P<num>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[fF]?)
  | (?P<id>[A-Za-z_]\w*)
  | (?P<op>\+=|-=|\*=|/=|==|!=|<=|>=|&&|\|\||\+\+|--|[-+*/%<>=!?:;,.(){}\[\]])
  | (?P<str>"(?:[^"\\]|\\.)*")
""", re.VERBOSE)


def strip(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def tokens(text: str) -> list[tuple[str, str]]:
    out, i = [], 0
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        m = TOKEN.match(text, i)
        if not m:
            raise DctlError(f"Can't read '{text[i:i + 12].strip()}'.")
        kind = m.lastgroup
        out.append((kind, m.group()))
        i = m.end()
    return out


# ------------------------------------------------------------------------------------------------- parsing
class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else ("end", "")

    def at(self, value, k=0) -> bool:
        return self.peek(k)[1] == value

    def take(self, value=None):
        tok = self.peek()
        if tok[0] == "end":
            raise DctlError("The file ends too early.")
        if value is not None and tok[1] != value:
            raise DctlError(f"Expected '{value}' but found '{tok[1]}'.")
        self.i += 1
        return tok

    def name(self) -> str:
        kind, v = self.take()
        if kind != "id":
            raise DctlError(f"Expected a name but found '{v}'.")
        return v

    def type_(self) -> str:
        words = []
        while self.peek()[0] == "id" and self.peek()[1] in TYPES:
            words.append(self.take()[1])
        base = [w for w in words if w not in ("const", "unsigned")]
        if not base:
            return "int" if "unsigned" in words else ""
        return base[-1]

    # statements
    def block(self) -> list:
        self.take("{")
        body = []
        while not self.at("}"):
            body.append(self.statement())
        self.take("}")
        return body

    def statement(self):
        kind, v = self.peek()
        if v == "{":
            return ("block", self.block())
        if v == "if":
            self.take()
            self.take("(")
            cond = self.expr()
            self.take(")")
            yes = self.statement()
            no = None
            if self.at("else"):
                self.take()
                no = self.statement()
            return ("if", cond, yes, no)
        if v in ("for", "while", "do", "switch", "goto"):
            raise DctlError(f"'{v}' loops and jumps aren't supported.")
        if v == "return":
            self.take()
            e = None if self.at(";") else self.expr()
            self.take(";")
            return ("return", e)
        if v == ";":
            self.take()
            return ("block", [])
        if kind == "id" and v in TYPES:
            typ = self.type_()
            decls = []
            while True:
                n = self.name()
                if self.at("["):
                    raise DctlError("Arrays aren't supported.")
                e = None
                if self.at("="):
                    self.take()
                    e = self.expr()
                decls.append((n, e))
                if self.at(","):
                    self.take()
                    continue
                break
            self.take(";")
            return ("decl", typ, decls)
        target = self.postfix()
        op = self.peek()[1]
        if op in ("=", "+=", "-=", "*=", "/="):
            self.take()
            e = self.expr()
            self.take(";")
            return ("assign", target, op, e)
        if op in ("++", "--"):
            self.take()
            self.take(";")
            return ("assign", target, "+=" if op == "++" else "-=", ("num", 1.0))
        self.take(";")
        return ("expr", target)

    # expressions, lowest precedence first
    def expr(self):
        cond = self.binary(0)
        if self.at("?"):
            self.take()
            a = self.expr()
            self.take(":")
            b = self.expr()
            return ("ternary", cond, a, b)
        return cond

    LEVELS = [("||",), ("&&",), ("==", "!="), ("<", ">", "<=", ">="), ("+", "-"), ("*", "/", "%")]

    def binary(self, level):
        if level == len(self.LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while self.peek()[1] in self.LEVELS[level] and self.peek()[0] == "op":
            op = self.take()[1]
            left = ("bin", op, left, self.binary(level + 1))
        return left

    def unary(self):
        v = self.peek()[1]
        if v in ("-", "+", "!") and self.peek()[0] == "op":
            self.take()
            return ("un", v, self.unary())
        if v == "(" and self.peek(1)[0] == "id" and self.peek(1)[1] in TYPES and self.at(")", 2):
            self.take()
            typ = self.take()[1]
            self.take(")")
            return ("cast", typ, self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            if self.at("("):
                if e[0] != "var":
                    raise DctlError("Only named functions can be called.")
                self.take()
                args = []
                while not self.at(")"):
                    args.append(self.expr())
                    if self.at(","):
                        self.take()
                self.take(")")
                e = ("call", e[1], args)
            elif self.at("."):
                self.take()
                e = ("member", e, self.name())
            elif self.at("["):
                raise DctlError("Arrays aren't supported.")
            else:
                return e

    def primary(self):
        kind, v = self.take()
        if kind == "num":
            return ("num", float(v.rstrip("fF")))
        if kind == "id":
            if v in ("true", "false"):
                return ("num", 1.0 if v == "true" else 0.0)
            return ("var", v)
        if v == "(":
            e = self.expr()
            self.take(")")
            return e
        raise DctlError(f"Unexpected '{v}'.")


# ------------------------------------------------------------------------------------------------- running
def _f3(v):
    return isinstance(v, tuple)


def _map(fn, *args):
    if any(_f3(a) for a in args):
        parts = [a if _f3(a) else (a, a, a) for a in args]
        return tuple(fn(*(p[i] for p in parts)) for i in range(3))
    return fn(*args)


def _where(mask, a, b):
    return _map(lambda x, y: np.where(mask, x, y), a, b)


def _num(x):
    return np.asarray(x, dtype=np.float64)


MATHS = {
    "powf": np.power, "pow": lambda a, b: np.power(a, b),
    "fabs": np.abs, "fabsf": np.abs, "abs": np.abs, "fmaxf": np.maximum, "fminf": np.minimum,
    "fmax": np.maximum, "fmin": np.minimum, "sqrtf": np.sqrt, "sqrt": np.sqrt, "expf": np.exp, "exp": np.exp,
    "exp2f": np.exp2, "exp10f": lambda a: np.power(10.0, a), "logf": np.log, "log": np.log, "log2f": np.log2,
    "log10f": np.log10, "sinf": np.sin, "cosf": np.cos, "tanf": np.tan, "asinf": np.arcsin, "acosf": np.arccos,
    "atanf": np.arctan, "atan2f": np.arctan2, "floorf": np.floor, "floor": np.floor, "ceilf": np.ceil,
    "ceil": np.ceil, "round": np.round, "roundf": np.round, "truncf": np.trunc, "fmodf": np.fmod, "fmod": np.fmod,
    "hypotf": np.hypot, "cbrtf": np.cbrt, "copysignf": np.copysign, "fdividef": np.divide,
    "clampf": lambda x, a, b: np.minimum(np.maximum(x, a), b), "saturatef": lambda x: np.clip(x, 0, 1),
    "mix": lambda a, b, t: a + (b - a) * t, "rsqrtf": lambda a: 1 / np.sqrt(a),
}


class _Return(Exception):
    pass


class Program:
    """A parsed DCTL: `run(rgb)` -> rgb over arrays shaped (..., 3)."""

    def __init__(self, text: str):
        text = strip(text)
        self.consts: dict = {}
        for name, value in re.findall(r"^\s*#\s*define\s+(\w+)\s+([-+]?[\d.]+(?:[eE][+-]?\d+)?)[fF]?\s*$", text, re.M):
            self.consts[name] = float(value)
        text = re.sub(r"^\s*#[^\n]*", " ", text, flags=re.M)
        if "_tex2D" in text:
            raise DctlError("Texture reads (_tex2D) aren't supported: only colour transforms can be used.")
        text = self._ui_params(text)
        p = Parser(tokens(text.replace("__DEVICE__", " ").replace("__CONSTANT__", " ")
                          .replace("__CONSTANTREF__", " ").replace("inline", " ")))
        self.functions: dict = {}
        while p.peek()[0] != "end":
            if p.at("typedef") or p.at("struct"):
                raise DctlError("Structs aren't supported.")
            if p.at(";"):
                p.take()
                continue
            typ = p.type_()
            if not typ:
                raise DctlError(f"Unexpected '{p.peek()[1]}' at the top of the file.")
            name = p.name()
            if p.at("("):
                p.take()
                params = []
                while not p.at(")"):
                    ptyp = p.type_()
                    if p.at("&") or p.at("*"):
                        raise DctlError("Pointers and references aren't supported.")
                    params.append((ptyp, p.name()))
                    if p.at(","):
                        p.take()
                p.take(")")
                self.functions[name] = (typ, params, p.block())
            else:
                p.i -= 1                                 # back to the name: a constant's declaration
                decls = []
                while True:
                    n = p.name()
                    e = None
                    if p.at("="):
                        p.take()
                        e = p.expr()
                    decls.append((n, e))
                    if p.at(","):
                        p.take()
                        continue
                    break
                p.take(";")
                stmt = ("decl", typ, decls)
                env = dict(self.consts, __types__={})
                self._statement(stmt, env, np.ones((), bool), {})
                env.pop("__types__")
                self.consts.update(env)
        if "transform" not in self.functions:
            raise DctlError("There's no transform function.")
        _, params, body = self.functions["transform"]
        used = self._names(body)
        if used & POSITION:
            raise DctlError("This DCTL reads the pixel's place or the frame size: it isn't a plain colour "
                            "transform, so it can't be used as a LUT.")
        self.params = [n for _, n in params]

    def _ui_params(self, text: str) -> str:
        """DEFINE_UI_PARAMS(name, label, kind, default, ...) -> a constant at its default (combo boxes: the default
        entry's index, and each entry's name as its index)."""
        out = []
        pos = 0
        for m in re.finditer(r"DEFINE_UI_PARAMS\s*\(", text):
            out.append(text[pos:m.start()])
            depth, j = 1, m.end()
            while j < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            inner = text[m.end():j - 1]
            if j < len(text) and text[j:j + 1] == ";":
                j += 1
            parts = [x.strip() for x in re.split(r",(?![^{]*\})", inner)]
            if len(parts) < 4:
                raise DctlError("A DEFINE_UI_PARAMS line is incomplete.")
            name, kind, default = parts[0], parts[2], parts[3]
            if kind == "DCTLUI_COMBO_BOX":
                names = re.findall(r"\w+", parts[4]) if len(parts) > 4 else []
                for k, n in enumerate(names):
                    self.consts[n] = float(k)
                try:
                    value = float(default)
                except ValueError:
                    value = self.consts.get(default, 0.0)
            elif kind == "DCTLUI_CHECK_BOX":
                value = 1.0 if default.strip().lower() in ("1", "true") else 0.0
            else:
                try:
                    value = float(default.rstrip("fF"))
                except ValueError:
                    raise DctlError(f"Can't read the default of {name}.") from None
            self.consts[name] = value
            pos = j
        out.append(text[pos:])
        return "".join(out)

    def _names(self, node) -> set:
        found = set()
        if isinstance(node, tuple):
            if node and node[0] == "var":
                found.add(node[1])
            if node and node[0] == "call" and node[1] in self.functions and node[1] != "transform":
                found |= self._names(self.functions[node[1]][2])
            for x in node:
                found |= self._names(x)
        elif isinstance(node, list):
            for x in node:
                found |= self._names(x)
        return found

    # evaluation: `mask` = pixels still running (a return clears them), env = variables
    def _call(self, name, args, depth):
        if name == "make_float3":
            if len(args) != 3:
                raise DctlError("make_float3 takes three values.")
            return tuple(_num(a) if not _f3(a) else a[0] for a in args)
        key = name[1:] if name.startswith("_") else name
        if name not in self.functions and key in MATHS:
            with np.errstate(all="ignore"):
                return _map(MATHS[key], *args)
        if name not in self.functions:
            raise DctlError(f"Unknown function {name}.")
        if depth > 32:
            raise DctlError("Functions call each other too deeply.")
        typ, params, body = self.functions[name]
        if len(params) != len(args):
            raise DctlError(f"{name} takes {len(params)} values.")
        env = dict(self.consts, __types__={pname: ptyp for ptyp, pname in params})
        for (ptyp, pname), a in zip(params, args):
            env[pname] = self._typed(ptyp, a)
        result = {}
        mask = np.ones(np.broadcast(*[_num(x) for a in args for x in (a if _f3(a) else (a,))]).shape
                       if args else (), bool)
        self._run(body, env, mask, result, depth + 1)
        if "value" not in result:
            raise DctlError(f"{name} doesn't return a value.")
        return self._typed(typ, result["value"])

    def _typed(self, typ, v):
        if typ == "float3":
            return v if _f3(v) else (v, v, v)
        if _f3(v):
            raise DctlError("A float3 can't be used as a single number.")
        v = _num(v)
        if typ == "int":
            return np.trunc(v)
        if typ == "bool":
            return (v != 0).astype(np.float64)
        return v

    def _run(self, body, env, mask, result, depth=0):
        for stmt in body:
            if not np.any(mask):
                break
            mask = self._statement(stmt, env, mask, result, depth)
        return mask

    def _statement(self, stmt, env, mask, result, depth=0):
        kind = stmt[0]
        if kind == "block":
            inner = dict(env)
            m = self._run(stmt[1], inner, mask, result, depth)
            for k in env:
                env[k] = inner[k]
            return m
        if kind == "decl":
            _, typ, decls = stmt
            for n, e in decls:
                v = self._typed(typ, self._expr(e, env, depth)) if e is not None else self._typed(typ, 0.0)
                env[n] = v
                env["__types__"][n] = typ
            return mask
        if kind == "assign":
            _, target, op, e = stmt
            value = self._expr(e, env, depth)
            if target[0] == "var":
                n = target[1]
                if n not in env:
                    raise DctlError(f"{n} is used before it's declared.")
                old = env[n]
                new = value if op == "=" else self._arith(op[0], old, value)
                typ = env["__types__"].get(n, "float3" if _f3(old) else "float")
                env[n] = _where(mask, self._typed(typ, new), old)
            elif target[0] == "member" and target[1][0] == "var":
                n, axis = target[1][1], "xyz".find(target[2])
                old = env.get(n)
                if not _f3(old) or axis < 0:
                    raise DctlError(f"Can't set {n}.{target[2]}.")
                part = value if op == "=" else self._arith(op[0], old[axis], value)
                parts = list(old)
                parts[axis] = np.where(mask, _num(part), old[axis])
                env[n] = tuple(parts)
            else:
                raise DctlError("Only variables can be set.")
            return mask
        if kind == "expr":
            self._expr(stmt[1], env, depth)
            return mask
        if kind == "if":
            _, cond, yes, no = stmt
            c = _num(self._expr(cond, env, depth)) != 0
            m_yes, m_no = mask & c, mask & ~c
            after = mask
            if np.any(m_yes):
                left = self._statement(yes, env, m_yes, result, depth)
                after = after & ~(m_yes & ~left)
            if no is not None and np.any(m_no):
                left = self._statement(no, env, m_no, result, depth)
                after = after & ~(m_no & ~left)
            return after
        if kind == "return":
            v = self._expr(stmt[1], env, depth) if stmt[1] is not None else 0.0
            if "value" in result:
                result["value"] = _where(mask, v, result["value"])
            else:
                result["value"] = _where(mask, v, v)
            return np.zeros_like(mask)
        raise DctlError("Unknown statement.")

    def _arith(self, op, a, b):
        with np.errstate(all="ignore"):
            if op == "+":
                return _map(np.add, a, b)
            if op == "-":
                return _map(np.subtract, a, b)
            if op == "*":
                return _map(np.multiply, a, b)
            if op == "/":
                return _map(np.divide, a, b)
            if op == "%":
                return _map(np.fmod, a, b)
        raise DctlError(f"Unknown operator {op}.")

    def _expr(self, e, env, depth=0):
        kind = e[0]
        if kind == "num":
            return np.float64(e[1])
        if kind == "var":
            if e[1] in env:
                return env[e[1]]
            if e[1] in self.consts:
                return self.consts[e[1]]
            raise DctlError(f"Unknown name {e[1]}.")
        if kind == "member":
            v = self._expr(e[1], env, depth)
            axis = "xyz".find(e[2])
            if not _f3(v) or axis < 0 or len(e[2]) != 1:
                raise DctlError(f"Can't read .{e[2]}.")
            return v[axis]
        if kind == "call":
            return self._call(e[1], [self._expr(a, env, depth) for a in e[2]], depth)
        if kind == "cast":
            return self._typed(e[1], self._expr(e[2], env, depth))
        if kind == "un":
            v = self._expr(e[2], env, depth)
            if e[1] == "-":
                return _map(np.negative, v)
            if e[1] == "!":
                return (_num(v) == 0).astype(np.float64)
            return v
        if kind == "ternary":
            c = _num(self._expr(e[1], env, depth)) != 0
            return _where(c, self._expr(e[2], env, depth), self._expr(e[3], env, depth))
        if kind == "bin":
            op = e[1]
            a, b = self._expr(e[2], env, depth), self._expr(e[3], env, depth)
            if op in "+-*/%":
                return self._arith(op, a, b)
            a, b = _num(a), _num(b)
            out = {"<": np.less, ">": np.greater, "<=": np.less_equal, ">=": np.greater_equal,
                   "==": np.equal, "!=": np.not_equal}.get(op)
            if out is not None:
                return out(a, b).astype(np.float64)
            if op == "&&":
                return ((a != 0) & (b != 0)).astype(np.float64)
            if op == "||":
                return ((a != 0) | (b != 0)).astype(np.float64)
        raise DctlError("Unknown expression.")

    def run(self, rgb: np.ndarray) -> np.ndarray:
        rgb = np.asarray(rgb, dtype=np.float64)
        args = {"p_R": rgb[..., 0], "p_G": rgb[..., 1], "p_B": rgb[..., 2]}
        values = [args.get(n, np.float64(0)) for n in self.params]
        out = self._call("transform", values, 0)
        if not _f3(out):
            raise DctlError("transform must return a float3.")
        res = np.stack([np.broadcast_to(_num(c), rgb.shape[:-1]) for c in out], axis=-1)
        return np.nan_to_num(res, nan=0.0, posinf=1.0, neginf=0.0)


_cache: dict = {}


def load(path) -> Program:
    """The DCTL at `path`, parsed and checked on a small grid (DctlError says why it can't be used); cached by the
    file's size and time."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError as e:
        raise DctlError(f"Can't read {p.name}: {e.strerror or e}.") from None
    key = (str(p), st.st_size, st.st_mtime_ns)
    if key in _cache:
        return _cache[key]
    if st.st_size > MAX_SIZE:
        raise DctlError("The file is too big for a DCTL.")
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise DctlError(f"Can't read {p.name}: {e.strerror or e}.") from None
    prog = Program(text)
    prog.run(np.random.default_rng(0).random((4, 3)))
    _cache[key] = prog
    return prog


def is_dctl(path) -> bool:
    return str(path).lower().endswith(".dctl")
