"""Lexer and parser for AQL 7.0.0 expressions (Acceleo 3.7.15, grammar Query.g4), in pure Python.

The precedence and the tokens follow the ANTLR grammar of AQL:

    expression : expression navigationSegment     (highest: '.' feature/call, '->' call)
               | 'not' expression | '-' expression (prefix: the operand stops at any binary operator)
               | expression ('*'|'/') expression
               | expression ('+'|'-') expression
               | expression ('<='|'>='|'!='|'<>'|'='|'=='|'<'|'>') expression
               | expression 'and' expression | ... 'or' ... | ... 'xor' ... | ... 'implies' ...
               | Ident | literal | '(' expression ')' | 'if' … 'endif' | 'let' … 'in' expression

So `not a = b` is `(not a) = b`, and `- x * y` is `(-x) * y`. Collection iterators (`select`,
`reject`, `collect`, `any`, `exists`, `forAll`, `isUnique`, `one`, `sortedBy`, `closure`) are
keywords; `Sequence{`, `OrderedSet{`, `Sequence(` and `OrderedSet(` are single tokens.

parse(text) returns (ast, diagnostics). The AST is made of Node objects; a syntax error is
reported once, with its position, and stops the parse (ast is then None).
"""

from __future__ import annotations

import difflib

from dataclasses import dataclass, field

KEYWORDS = {
    "not", "and", "or", "xor", "implies", "if", "then", "else", "endif", "let", "in",
    "true", "false", "null", "String", "Integer", "Real", "Boolean",
    "select", "reject", "collect", "any", "exists", "forAll", "isUnique", "one", "sortedBy", "closure",
}
ITERATORS = ("select", "reject", "collect", "any", "exists", "forAll", "isUnique", "one", "sortedBy", "closure")
TWO_CHAR = ("->", "<=", ">=", "!=", "<>", "==", "::")
ONE_CHAR = "(){},:=+-*/<>.|"
COMPARISONS = ("<=", ">=", "!=", "<>", "=", "==", "<", ">")
BINARY = {"implies": 1, "xor": 2, "or": 3, "and": 4, "+": 6, "-": 6, "*": 7, "/": 7}
BINARY.update({c: 5 for c in COMPARISONS})
# AQL service behind each operator
OPERATOR_SERVICE = {"implies": "implies", "xor": "xor", "or": "or", "and": "and", "+": "add", "-": "sub",
                    "*": "mult", "/": "divOp", "<=": "lessThanEqual", ">=": "greaterThanEqual",
                    "!=": "differs", "<>": "differs", "=": "equals", "==": "equals", "<": "lessThan",
                    ">": "greaterThan"}
PRIMITIVE_TYPES = ("String", "Integer", "Real", "Boolean")


@dataclass
class Token:
    kind: str      # 'ident', 'int', 'real', 'string', 'errstring', 'eof', or the keyword / operator text
    text: str
    start: int
    end: int


@dataclass
class Diagnostic:
    severity: str  # ERROR, WARNING, INFO
    source: str    # syntax, validation, trap
    message: str
    start: int = 0
    end: int = 0
    hint: str | None = None

    def as_dict(self) -> dict:
        d = {"severity": self.severity, "source": self.source, "message": self.message,
             "start": self.start, "end": self.end}
        if self.hint:
            d["hint"] = self.hint
        return d


@dataclass(eq=False)
class Node:
    kind: str                  # see the parser methods for the kinds and their fields
    start: int
    end: int
    name: str | None = None    # variable, feature, service, operator or literal text
    value: object = None       # literal value, type spec, enum literal parts
    args: list = field(default_factory=list)   # sub-expressions (receiver first for calls)
    arrow: bool = False        # '->' call
    var: str | None = None     # lambda variable
    var_type: object = None    # lambda variable / let binding declared type spec

    def __repr__(self) -> str:  # compact, for debugging
        inner = ", ".join(repr(a) for a in self.args)
        return f"{self.kind}({self.name!r}{', ' + inner if inner else ''})"


class ParseError(Exception):
    def __init__(self, message: str, start: int, end: int, hint: str | None = None):
        super().__init__(message)
        self.message, self.start, self.end, self.hint = message, start, end, hint


LEXER_HINTS = {
    '"': "AQL strings use single quotes: 'text'",
    "&": "AQL writes 'and', not '&&'",
    "!": "AQL writes 'not x' (and '<>' or '!=' for 'differs')",
    "[": "AQL has no [ ]: use ->at(i) (1-based) or ->select(…)",
    "]": "AQL has no [ ]: use ->at(i) (1-based) or ->select(…)",
    ";": "an AQL expression has no ';'",
    "?": "AQL has no '?:': use if … then … else … endif",
    "%": "AQL has no '%' operator",
    "#": "AQL has no '#'",
    "$": "AQL has no '$'",
}


def lex(src: str) -> tuple[list[Token], list[Diagnostic]]:
    toks: list[Token] = []
    diags: list[Diagnostic] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            i += 1
            continue
        if c == "'":
            j = i + 1
            while j < n:
                if src[j] == "\\" and j + 1 < n and src[j + 1] in "\\'":
                    j += 2
                    continue
                if src[j] == "'":
                    break
                j += 1
            if j < n:
                toks.append(Token("string", src[i:j + 1], i, j + 1))
                i = j + 1
            else:
                toks.append(Token("errstring", src[i:], i, n))
                i = n
            continue
        if c.isascii() and c.isdigit():
            j = i
            while j < n and src[j].isascii() and src[j].isdigit():
                j += 1
            if j + 1 < n and src[j] == "." and src[j + 1].isascii() and src[j + 1].isdigit():
                j += 1
                while j < n and src[j].isascii() and src[j].isdigit():
                    j += 1
                toks.append(Token("real", src[i:j], i, j))
            else:
                toks.append(Token("int", src[i:j], i, j))
            i = j
            continue
        if (c.isascii() and c.isalpha()) or c == "_":
            j = i
            while j < n and ((src[j].isascii() and src[j].isalnum()) or src[j] == "_"):
                j += 1
            word = src[i:j]
            if word in ("Sequence", "OrderedSet") and j < n and src[j] in "{(":
                toks.append(Token(word + src[j], word + src[j], i, j + 1))
                i = j + 1
                continue
            toks.append(Token(word if word in KEYWORDS else "ident", word, i, j))
            i = j
            continue
        two = src[i:i + 2]
        if two in TWO_CHAR:
            toks.append(Token(two, two, i, i + 2))
            i += 2
            continue
        if c in ONE_CHAR:
            toks.append(Token(c, c, i, i + 1))
            i += 1
            continue
        diags.append(Diagnostic("ERROR", "syntax", f"token recognition error at: '{c}'", i, i + 1,
                                LEXER_HINTS.get(c)))
        i += 1
    toks.append(Token("eof", "<EOF>", n, n))
    return toks, diags


def unescape(s: str) -> str:
    out, i = [], 0
    table = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "'": "'", "\\": "\\"}
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt in table:
                out.append(table[nxt])
                i += 2
                continue
            if nxt == "u" and i + 5 < len(s):
                try:
                    out.append(chr(int(s[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
        out.append(s[i])
        i += 1
    return "".join(out)


class Parser:
    def __init__(self, toks: list[Token]):
        self.toks = toks
        self.i = 0

    # ------------------------------------------------------------------ helpers
    def peek(self, k: int = 0) -> Token:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Token:
        t = self.toks[self.i]
        self.i = min(self.i + 1, len(self.toks) - 1)
        return t

    def expect(self, kind: str, what: str | None = None) -> Token:
        t = self.peek()
        if t.kind != kind:
            shown = what or f"'{kind}'"
            if t.kind == "eof":
                raise ParseError(f"missing {shown}", t.start, t.end)
            raise ParseError(f"mismatched input '{t.text}' expecting {shown}", t.start, t.end)
        return self.next()

    # --------------------------------------------------------------- grammar
    def parse_entry(self) -> Node:
        if self.peek().kind == "eof":
            raise ParseError("missing expression", 0, 0)
        e = self.parse_expr(0)
        t = self.peek()
        if t.kind != "eof":
            hint = None
            if t.kind == "ident" or t.kind in ("string", "int", "real"):
                hint = "two expressions follow each other: an operator, '.' or '->' is missing"
            elif t.kind == ")":
                hint = "one ')' too many"
            raise ParseError(f"extraneous input '{t.text}'", t.start, t.end, hint)
        return e

    def parse_expr(self, minp: int) -> Node:
        left = self.parse_unary()
        while True:
            t = self.peek()
            p = BINARY.get(t.kind)
            if p is None or p < minp:
                return left
            self.next()
            right = self.parse_expr(p + 1)
            left = Node("binary", left.start, right.end, name=t.kind, args=[left, right])

    def parse_unary(self) -> Node:
        t = self.peek()
        if t.kind in ("not", "-"):
            self.next()
            if self.peek().kind == "eof":
                raise ParseError("missing expression", self.peek().start, self.peek().end)
            operand = self.parse_unary()
            return Node("unary", t.start, operand.end, name=t.kind, args=[operand])
        return self.parse_postfix(self.parse_primary())

    def parse_postfix(self, e: Node) -> Node:
        while True:
            t = self.peek()
            if t.kind not in (".", "->"):
                return e
            self.next()
            arrow = t.kind == "->"
            n = self.peek()
            if n.kind in ITERATORS and self.peek(1).kind == "(":
                e = self.parse_iteration(e, arrow)
            elif n.kind == "ident" and self.peek(1).kind == "(":
                if self.peek(2).kind == "ident" and self.peek(3).kind in ("|", ":"):
                    close = difflib.get_close_matches(n.text, ITERATORS, 1, 0.6)
                    raise ParseError("missing collection service call", n.start, n.end,
                                     f"{n.text} is not an iterator: only {', '.join(ITERATORS)} take a "
                                     f"lambda (x | …)" + (f"; did you mean {close[0]}?" if close else ""))
                self.next()
                self.next()
                args = self.parse_sequence(")")
                close = self.expect(")", "')'")
                e = Node("call", e.start, close.end, name=n.text, args=[e] + args, arrow=arrow)
            elif n.kind == "ident" and not arrow:
                self.next()
                e = Node("feature", e.start, n.end, name=n.text, args=[e])
            elif n.kind == "ident" and arrow:
                raise ParseError(f"missing '(' after '->{n.text}'", n.start, n.end,
                                 f"'->' calls a collection service: write ->{n.text}(…), or use "
                                 f"'.{n.text}' for a feature")
            elif n.kind in ITERATORS:
                raise ParseError(f"missing '(' after '{n.text}'", n.start, n.end)
            elif n.kind == "eof":
                raise ParseError("missing feature or service name", n.start, n.end)
            else:
                hint = None
                if n.kind in KEYWORDS:
                    hint = f"'{n.text}' is a keyword of AQL and cannot be a feature name here"
                raise ParseError(f"mismatched input '{n.text}' after '{t.kind}'", n.start, n.end, hint)

    def parse_iteration(self, receiver: Node, arrow: bool) -> Node:
        name = self.next()
        self.expect("(")
        v = self.peek()
        if v.kind != "ident":
            raise ParseError(f"missing variable declaration in {name.text}(variable | expression)",
                             v.start, v.end, f"write ->{name.text}(x | …)")
        self.next()
        var_type = None
        if self.peek().kind == ":":
            self.next()
            var_type = self.parse_type_literal()
        if self.peek().kind != "|":
            t = self.peek()
            raise ParseError(f"missing '|' in {name.text}({v.text} | expression)", t.start, t.end,
                             f"AQL lambdas are written ->{name.text}({v.text} | …)")
        self.next()
        if self.peek().kind == ")":
            raise ParseError("missing expression", self.peek().start, self.peek().end)
        body = self.parse_expr(0)
        close = self.expect(")", "')'")
        return Node("iterate", receiver.start, close.end, name=name.text, args=[receiver, body],
                    arrow=arrow, var=v.text, var_type=var_type)

    def parse_sequence(self, closing: str) -> list[Node]:
        items: list[Node] = []
        if self.peek().kind == closing:
            return items
        if self.peek().kind == "eof":
            raise ParseError(f"missing '{closing}'", self.peek().start, self.peek().end)
        items.append(self.parse_expr(0))
        while self.peek().kind == ",":
            self.next()
            items.append(self.parse_expr(0))
        return items

    def parse_type_literal(self) -> tuple:
        t = self.peek()
        if t.kind in PRIMITIVE_TYPES:
            self.next()
            return ("prim", t.kind, t.start, t.end)
        if t.kind in ("Sequence(", "OrderedSet("):
            self.next()
            inner = self.parse_type_literal()
            close = self.expect(")", "')'")
            return ("seq" if t.kind == "Sequence(" else "set", inner, t.start, close.end)
        if t.kind == "{":
            self.next()
            items = [self.parse_classifier()]
            while self.peek().kind == "|":
                self.next()
                items.append(self.parse_classifier())
            close = self.expect("}", "'}'")
            return ("union", items, t.start, close.end)
        if t.kind == "ident":
            return self.parse_classifier()
        raise ParseError(f"missing type literal at '{t.text}'", t.start, t.end)

    def parse_classifier(self) -> tuple:
        a = self.expect("ident", "a type (package::Class)")
        if self.peek().kind != "::":
            t = self.peek()
            hint = "types are written package::Class, e.g. la::LogicalComponent"
            if t.kind == ":":
                raise ParseError(f"invalid type literal {a.text}:", a.start, t.end, hint)
            raise ParseError(f"missing '::' after '{a.text}'", t.start, t.end, hint)
        self.next()
        b = self.expect("ident", "a class name after '::'")
        return ("cls", a.text, b.text, a.start, b.end)

    def parse_primary(self) -> Node:
        t = self.peek()
        k = t.kind
        if k == "ident":
            if self.peek(1).kind == "::":
                return self.parse_qualified()
            if self.peek(1).kind == ":" and self.peek(2).kind == "ident":
                raise ParseError(f"invalid type literal {t.text}:", t.start, self.peek(1).end,
                                 "types are written package::Class (two colons)")
            self.next()
            return Node("var", t.start, t.end, name=t.text)
        if k == "int":
            self.next()
            return Node("lit", t.start, t.end, name="Integer", value=int(t.text))
        if k == "real":
            self.next()
            return Node("lit", t.start, t.end, name="Real", value=float(t.text))
        if k == "string":
            self.next()
            return Node("lit", t.start, t.end, name="String", value=unescape(t.text[1:-1]))
        if k == "errstring":
            raise ParseError("String literal is not terminated", t.start, t.end,
                             "close it with a single quote; a quote inside is written \\'")
        if k in ("true", "false"):
            self.next()
            return Node("lit", t.start, t.end, name="Boolean", value=(k == "true"))
        if k == "null":
            self.next()
            return Node("lit", t.start, t.end, name="null", value=None)
        if k in ("Sequence{", "OrderedSet{"):
            self.next()
            items = self.parse_sequence("}")
            close = self.expect("}", "'}'")
            return Node("collection", t.start, close.end, name=k[:-1], args=items)
        if k in PRIMITIVE_TYPES or k in ("Sequence(", "OrderedSet(", "{"):
            spec = self.parse_type_literal()
            return Node("type", t.start, spec[-1], value=spec)
        if k == "(":
            self.next()
            if self.peek().kind == ")":
                raise ParseError("missing expression", self.peek().start, self.peek().end)
            e = self.parse_expr(0)
            close = self.expect(")", "')'")
            e = Node("paren", t.start, close.end, args=[e])
            return e
        if k == "if":
            self.next()
            c = self.parse_expr(0)
            self.expect("then", "'then'")
            a = self.parse_expr(0)
            self.expect("else", "'else'")
            b = self.parse_expr(0)
            end = self.expect("endif", "'endif'")
            return Node("if", t.start, end.end, args=[c, a, b])
        if k == "let":
            self.next()
            bindings = [self.parse_binding()]
            while self.peek().kind == ",":
                self.next()
                bindings.append(self.parse_binding())
            self.expect("in", "'in'")
            body = self.parse_expr(0)
            return Node("let", t.start, body.end, value=bindings, args=[body])
        if k == "eof":
            raise ParseError("missing expression", t.start, t.end)
        hint = None
        if k in ("then", "else", "endif"):
            hint = "if … then … else … endif: the else branch is required"
        elif k == ")":
            hint = "an expression is missing before ')'"
        raise ParseError(f"mismatched input '{t.text}'", t.start, t.end, hint)

    def parse_binding(self) -> tuple:
        name = self.expect("ident", "a variable name")
        decl = None
        if self.peek().kind == ":":
            self.next()
            decl = self.parse_type_literal()
        self.expect("=", "'='")
        value = self.parse_expr(0)
        return (name.text, decl, value, name.start)

    def parse_qualified(self) -> Node:
        a = self.next()
        self.next()  # ::
        b = self.peek()
        if b.kind != "ident":
            raise ParseError(f"invalid type literal {a.text}::", a.start, b.end)
        self.next()
        if self.peek().kind == "::":
            self.next()
            c = self.peek()
            if c.kind != "ident":
                raise ParseError(f"invalid enum literal {a.text}::{b.text}::", a.start, c.end)
            self.next()
            return Node("enum", a.start, c.end, value=(a.text, b.text, c.text))
        if self.peek().kind == ":":
            raise ParseError(f"invalid enum literal {a.text}::{b.text}:", a.start, self.peek().end,
                             "enumeration literals are written package::Enum::LITERAL")
        return Node("type", a.start, b.end, value=("cls", a.text, b.text, a.start, b.end))


def parse(text: str) -> tuple[Node | None, list[Diagnostic]]:
    toks, diags = lex(text)
    try:
        ast = Parser(toks).parse_entry()
    except ParseError as e:
        if not diags:  # after a lexer error, parse errors are consequences of it
            diags.append(Diagnostic("ERROR", "syntax", e.message, e.start, e.end, e.hint))
        return None, diags
    return (ast if not diags else None), diags
