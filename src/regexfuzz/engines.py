"""Motores: detecção léxica de recursos, tradução por motor e worker Python.

O texto canônico de uma regex usa a sintaxe do Python (`(?P<n>...)`, `(?P=n)`).
Cada motor recebe uma tradução; o que não tem tradução vira `unsupported`
(mitigação A3) e não conta como divergência.

Este módulo também é o processo worker dos motores Python:
    python -m regexfuzz.engines <motor>
lê uma requisição JSON por linha e responde uma linha por resultado.
"""
import ctypes
import ctypes.util
import json
import re as _re
import sys

# --------------------------------------------------------------------------
# Detecção léxica de recursos (usada para cobertura, assinatura e suporte)
# --------------------------------------------------------------------------
COMMON_FEATURES = [
    "literal", "escaped_literal", "dot", "class", "neg_class", "class_range",
    "class_shorthand", "shorthand", "anchor_start", "anchor_end",
    "word_boundary", "non_word_boundary", "alternation", "empty_alt",
    "capture_group", "noncap_group", "star", "plus", "optional",
    "counted", "lazy",
]
EXT_FEATURES = [
    "named_group", "lookahead", "neg_lookahead", "lookbehind", "neg_lookbehind",
    "backref", "named_backref", "atomic", "possessive", "inline_flag_i",
]
ALL_FEATURES = COMMON_FEATURES + EXT_FEATURES

UNSUPPORTED = {
    "re": set(),
    "regex": set(),
    "pcre2": set(),
    "re2": {"lookahead", "neg_lookahead", "lookbehind", "neg_lookbehind",
            "backref", "named_backref", "atomic", "possessive"},
    "node": {"atomic", "possessive"},
}

_COUNTED = _re.compile(r"\{\d+(,\d*)?\}")


def features(p):
    """Conjunto de recursos presentes no texto da regex (análise léxica)."""
    f = set()
    i, n = 0, len(p)
    prev = None  # último token relevante para detectar alternativa vazia
    while i < n:
        c = p[i]
        if c == "\\" and i + 1 < n:
            d = p[i + 1]
            if d in "dwsDWS":
                f.add("shorthand")
            elif d == "b":
                f.add("word_boundary")
            elif d == "B":
                f.add("non_word_boundary")
            elif d.isdigit():
                f.add("backref")
            else:
                f.add("escaped_literal")
            i += 2
            prev = "atom"
            continue
        if c == "[":
            j = i + 1
            f.add("class")
            if j < n and p[j] == "^":
                f.add("neg_class")
                j += 1
            start = j
            first = True
            while j < n and (p[j] != "]" or first):
                first = False
                if p[j] == "\\" and j + 1 < n:
                    if p[j + 1] in "dwsDWS":
                        f.add("class_shorthand")
                    j += 2
                    continue
                if p[j] == "-" and j + 1 < n and p[j + 1] != "]" and j > start:
                    f.add("class_range")
                j += 1
            i = j + 1
            prev = "atom"
            continue
        if c == "(":
            rest = p[i + 1:i + 5]
            if rest.startswith("?:"):
                f.add("noncap_group")
            elif rest.startswith("?="):
                f.add("lookahead")
            elif rest.startswith("?!"):
                f.add("neg_lookahead")
            elif rest.startswith("?<="):
                f.add("lookbehind")
            elif rest.startswith("?<!"):
                f.add("neg_lookbehind")
            elif rest.startswith("?P<"):
                f.add("named_group")
            elif rest.startswith("?<"):  # sintaxe .NET/JS; não é gerada pela gramática
                f.add("named_group_angle")
            elif rest.startswith("?P="):
                f.add("named_backref")
            elif rest.startswith("?>"):
                f.add("atomic")
            elif rest.startswith("?i"):
                f.add("inline_flag_i")
            elif not rest.startswith("?"):
                f.add("capture_group")
            i += 1
            prev = "open"
            continue
        if c == "|":
            f.add("alternation")
            if prev in (None, "open", "alt"):
                f.add("empty_alt")
            if i + 1 >= n or p[i + 1] in "|)":
                f.add("empty_alt")
            prev = "alt"
            i += 1
            continue
        if c in "*+?" or (c == "{" and _COUNTED.match(p, i)):
            if c == "{":
                f.add("counted")
                i = _COUNTED.match(p, i).end()
            else:
                f.add({"*": "star", "+": "plus", "?": "optional"}[c])
                i += 1
            if i < n and p[i] == "?":
                f.add("lazy")
                i += 1
            elif i < n and p[i] == "+":
                f.add("possessive")
                i += 1
            prev = "atom"
            continue
        if c == ".":
            f.add("dot")
        elif c == "^":
            f.add("anchor_start")
        elif c == "$":
            f.add("anchor_end")
        elif c == ")":
            pass
        else:
            f.add("literal")
        prev = "atom"
        i += 1
    return f


def base_engine(name):
    """Motor de base de um nome (`re_mut_0001` -> `re`, `regex_mut_id` -> `regex`)."""
    return name.split("_mut_")[0]


def translate(p, engine, feats=None):
    """Tradução do texto canônico para o motor; None se não suportado."""
    feats = features(p) if feats is None else feats
    engine = base_engine(engine)
    if feats & UNSUPPORTED[engine]:
        return None
    if engine == "node":
        p = p.replace("(?P<", "(?<")
        p = _re.sub(r"\(\?P=(\w+)\)", r"\\k<\1>", p)
    return p


# --------------------------------------------------------------------------
# Motores Python (rodam dentro do worker)
# --------------------------------------------------------------------------
class PyEngine:
    """Adaptador para `re`, `regex` e `re2` (mesma API de módulo)."""

    def __init__(self, module):
        self.mod = module
        self.error = getattr(module, "error", None)

    def compile(self, p):
        return self.mod.compile(p)

    def run(self, rx, s, op):
        m = rx.fullmatch(s) if op == "fullmatch" else rx.search(s)
        if m is None:
            return {"m": False}
        groups = []
        for g in range(1, rx.groups + 1):
            sp = m.span(g)
            groups.append(None if sp[0] < 0 else list(sp))
        return {"m": True, "span": list(m.span()), "groups": groups}


class Pcre2Engine:
    """PCRE2 via ctypes na biblioteca do sistema (sem compilar nada)."""
    ANCHORED = 0x80000000
    ENDANCHORED = 0x20000000
    INFO_CAPTURECOUNT = 4
    CONFIG_VERSION = 11
    UNSET = ctypes.c_size_t(-1).value

    def __init__(self):
        name = ctypes.util.find_library("pcre2-8") or "libpcre2-8.so.0"
        L = self.lib = ctypes.CDLL(name)
        L.pcre2_compile_8.restype = ctypes.c_void_p
        L.pcre2_compile_8.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32,
                                      ctypes.POINTER(ctypes.c_int),
                                      ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p]
        L.pcre2_match_data_create_from_pattern_8.restype = ctypes.c_void_p
        L.pcre2_match_data_create_from_pattern_8.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        L.pcre2_match_8.restype = ctypes.c_int
        L.pcre2_match_8.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
                                    ctypes.c_size_t, ctypes.c_uint32, ctypes.c_void_p,
                                    ctypes.c_void_p]
        L.pcre2_get_ovector_pointer_8.restype = ctypes.POINTER(ctypes.c_size_t)
        L.pcre2_get_ovector_pointer_8.argtypes = [ctypes.c_void_p]
        L.pcre2_pattern_info_8.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        L.pcre2_get_error_message_8.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t]
        L.pcre2_code_free_8.argtypes = [ctypes.c_void_p]
        L.pcre2_match_data_free_8.argtypes = [ctypes.c_void_p]
        L.pcre2_config_8.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        self._cur = None

    def version(self):
        buf = ctypes.create_string_buffer(64)
        self.lib.pcre2_config_8(self.CONFIG_VERSION, buf)
        return buf.value.decode()

    def compile(self, p):
        if self._cur:  # um padrão por vez no worker
            self.lib.pcre2_match_data_free_8(self._cur[1])
            self.lib.pcre2_code_free_8(self._cur[0])
            self._cur = None
        b = p.encode("ascii")
        err, off = ctypes.c_int(), ctypes.c_size_t()
        code = self.lib.pcre2_compile_8(b, len(b), 0, ctypes.byref(err), ctypes.byref(off), None)
        if not code:
            buf = ctypes.create_string_buffer(256)
            self.lib.pcre2_get_error_message_8(err.value, buf, 256)
            raise ValueError(buf.value.decode())
        md = self.lib.pcre2_match_data_create_from_pattern_8(code, None)
        cnt = ctypes.c_uint32()
        self.lib.pcre2_pattern_info_8(code, self.INFO_CAPTURECOUNT, ctypes.byref(cnt))
        self._cur = (code, md, cnt.value)
        return self._cur

    def run(self, rx, s, op):
        code, md, ngroups = rx
        b = s.encode("ascii")
        opts = self.ANCHORED | self.ENDANCHORED if op == "fullmatch" else 0
        rc = self.lib.pcre2_match_8(code, b, len(b), 0, opts, md, None)
        if rc == -1:  # PCRE2_ERROR_NOMATCH
            return {"m": False}
        if rc < 0:
            return {"rterr": rc}
        ov = self.lib.pcre2_get_ovector_pointer_8(md)
        groups = []
        for g in range(1, ngroups + 1):
            a, e = ov[2 * g], ov[2 * g + 1]
            groups.append(None if a == self.UNSET or g >= rc else [a, e])
        return {"m": True, "span": [ov[0], ov[1]], "groups": groups}


def load(engine):
    if "_mut_" in engine:  # M1: mutante isolado, na pasta REGEXFUZZ_MUT_PATH
        import importlib
        import os
        sys.path.insert(0, os.environ["REGEXFUZZ_MUT_PATH"])
        return PyEngine(importlib.import_module(engine))
    if engine == "re":
        import re
        return PyEngine(re)
    if engine == "regex":
        import regex
        return PyEngine(regex)
    if engine == "re2":
        import re2
        return PyEngine(re2)
    if engine == "pcre2":
        return Pcre2Engine()
    raise ValueError(engine)


def serve(engine):
    """Laço do worker: uma requisição JSON por linha.

    Requisição: {"p": padrão, "items": [[string, op], ...]}
    Resposta: uma linha {"c": "ok"} ou {"c": "err", "e": msg}, depois uma
    linha por item (só se compilou).
    """
    import os
    lim = os.environ.get("REGEXFUZZ_RLIMIT_AS_MB")
    if lim:  # M1: um mutante não pode esgotar a RAM da máquina
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (int(lim) << 20, int(lim) << 20))
    out = sys.stdout
    sys.stdout = sys.stderr  # o que o motor imprimir (ex.: modo DEBUG) não corrompe o protocolo
    try:
        eng = load(engine)
    except Exception as e:  # mutante que nem importa: toda compilação falha com erro interno
        eng, load_err = None, e
    for line in sys.stdin:
        req = json.loads(line)
        try:
            if eng is None:
                raise load_err
            rx = eng.compile(req["p"])
        except Exception as e:  # erro de compilação de qualquer motor
            # "x": exceção interna (não é a classe de erro documentada do motor)
            internal = eng is None or (getattr(eng, "error", None) is not None
                                       and not isinstance(e, eng.error))
            out.write(json.dumps({"c": "err", "e": str(e)[:200], "t": type(e).__name__,
                                  "x": internal}) + "\n")
            out.flush()
            continue
        out.write('{"c": "ok"}\n')
        out.flush()
        for s, op in req["items"]:
            try:
                r = eng.run(rx, s, op)
            except Exception as e:
                r = {"rterr": str(e)[:200], "t": type(e).__name__}
            out.write(json.dumps(r) + "\n")
            out.flush()


if __name__ == "__main__":
    serve(sys.argv[1])
