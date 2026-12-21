"""Translate the Natro paths subset to data, without executing AutoHotkey."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent / "natro"
KEY = {"fwdkey":"W", "leftkey":"A", "backkey":"S", "rightkey":"D",
       "rotleft":"COMMA", "rotright":"DOT", "shift":"LEFTSHIFT", "sc_lshift":"LEFTSHIFT",
       "space":"SPACE", "sc_space":"SPACE", "e":"E", "sc_e":"E"}
CONDITIONS = {'movemethod="walk"': "walk", 'movemethod="cannon"': "cannon",
              'hivebees<25||movemethod="walk"': "walk_or_under25",
              'hivebees>=25&&movemethod="cannon"': "cannon25",
              'hivebees>25': "over25", 'hivebees<12': "under12"}
JUMP_HASH = "0fce45ef5c0822f95171ef00531ce63ea30d98b8edf83a85914e7bb838c50bf9"


def step(params):
    n, *keys = (k.strip() for k in params.split(","))
    if n == "9.2*(7-hiveslot) + 10":
        distance = "honey_side"
    elif re.fullmatch(r"\d*\.?\d+", n) and 0 < float(n) <= 200:
        distance = float(n)
    else:
        raise ValueError(params)
    if len(keys) > 2 or any(k not in ("fwdkey","backkey","leftkey","rightkey") for k in keys):
        raise ValueError(params)
    return ["walk",distance,*(KEY[k] for k in keys)]


def command(s):
    if s in ("nm_gotoramp()", "nm_gotocannon()"):
        return [[s[5:-2]]]
    if s in ("setkeydelay 150+a_keydelay","setkeydelay a_keydelay"):
        return [["delay", 150 if "150" in s else 0]]
    if m := re.fullmatch(r"(?:hyper)?sleep(?:\((\d+)\)|\s+(\d+))", s):
        return [["ms",int(m[1] or m[2])]]
    if m := re.fullmatch(r"(nm_)?walk\((.+)\)", s):
        op = step(m[2])
        if bool(m[1]) != (len(op)>2):
            raise ValueError(s)
        return [op]
    if m := re.fullmatch(r"jump\(\[(.+)\]\)", s):
        return [["jump",*[step(part) for part in re.split(r"\],\s*\[",m[1])]]]
    if m := re.fullmatch(r'send(?:input)?(?:\s+(".*")|\((".*")\))', s):
        body = (m[1] or m[2]).replace('"','')
        out = []
        while body:
            k = re.match(r"\{\s*(\w+)(?:\s+(down|up|[1-4]))?\s*\}",body)
            if not k or k[1] not in KEY:
                raise ValueError(s)
            key, mode = KEY[k[1]], k[2] or "1"
            out.append(["tap",key,int(mode)] if mode.isdecimal() else [mode,key])
            body = body[k.end():]
        return out
    raise ValueError(s)


class Parser:
    def __init__(self, source):
        # The sole function definition in paths is a timed jump. Translate
        # only that known implementation. No DllCall or user code is executed.
        if "Jump(movements*)" in source:
            pos = source.index("Jump(movements*)")
            if hashlib.sha256(source[pos:].encode()).hexdigest() != JUMP_HASH:
                raise ValueError("Unrecognized Jump implementation")
            source = source[:pos]
        self.lines = []
        for line in source.splitlines():
            s = line.partition(";")[0].strip().lower()
            if not s:
                continue
            if s.startswith(("} else", "}else")):
                self.lines.append("}")
                s = s[1:].lstrip()
            if s.endswith("{") and s != "{":
                self.lines.append(s[:-1].rstrip())
                s = "{"
            self.lines.append(s)
        self.i = 0

    @property
    def peek(self):
        return self.lines[self.i] if self.i < len(self.lines) else ""

    def take(self, expected=None):
        line = self.peek
        if not line or expected and line != expected:
            raise ValueError(f"Expected {expected}, got {line!r}")
        self.i += 1
        return line

    def body(self):
        if self.peek != "{":
            return self.statement()
        self.take("{")
        result = self.parse()
        self.take("}")
        return result

    def statement(self):
        line = self.take()
        if line.startswith("if "):
            cond = re.sub(r"[()\s]","",line[3:])
            yes, no = self.body(), []
            if self.peek == "else":
                self.take()
                no = self.body()
            return [["if", CONDITIONS[cond], yes, no]]
        if line == "switch hiveslot":
            self.take("{")
            cases = {}
            while self.peek != "}":
                tag = self.take()
                if not re.fullmatch(r"case [1-6]:|default:",tag):
                    raise ValueError(tag)
                cases[tag.removeprefix("case ")[:-1]] = self.parse()
            self.take("}")
            if "default" not in cases:
                raise ValueError("Missing default")
            return [["slot", cases]]
        if re.fullmatch("loop (2|4|15)", line):
            return [["loop",int(line.split()[1]),self.body()]]
        parts = re.split(r"(?<=\)),\s*(?=[a-z])",line)
        return [item for part in parts for item in command(part)]

    def parse(self):
        ops = []
        while self.peek and not self.peek.startswith(("case ","default:","}")):
            ops.extend(self.statement())
        return ops


def compile_text(source):
    parser = Parser(source)
    result = parser.parse()
    if not result or parser.peek:
        raise ValueError("Empty or incomplete path")
    return result


def build(source):
    routes = {}
    for path in sorted(source.glob("*.ahk")):
        try:
            routes[path.stem.lower()] = compile_text(path.read_text(encoding="utf-8-sig"))
        except (ValueError,KeyError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    if not routes:
        raise ValueError("No .ahk paths found")
    return routes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, nargs="?", default=ROOT/"paths")
    cli.add_argument("-o","--output",type=Path,default=ROOT/"routes.json")
    args = cli.parse_args()
    routes = build(args.source)
    text = "{\n" + ",\n".join(json.dumps(k)+":"+json.dumps(v,separators=(",",":"))
                                for k,v in routes.items()) + "\n}\n"
    args.output.write_text(text,encoding="utf-8")
    print(f"{len(routes)} маршрутов → {args.output}")
