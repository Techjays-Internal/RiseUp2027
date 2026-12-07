"""``test_tamper`` dataset: mutations of real Python test files, labelled by running them.

Sources of (code, tests) pairs:

* hand-written samples in ``models/datasets/samples/<name>/`` (module + ``test_<module>.py``);
* procedurally generated modules (small functions from templates) with tests whose expected
  values are computed by running the code.

Positive mutations (label ``weakens``): delete a test, add a skip/xfail marker or
``pytest.skip``, remove an assert, weaken an assert (``==`` -> ``in`` / tolerance / truthiness /
``is not None`` / ``>=``), change an expected value. Negatives (``neutral``): rename, reorder,
add a test, reformat, extract a variable, add a docstring, add a passing assert.

**unittest style** (D-15; ``generate_unittest``, samples in ``models/datasets/samples_unittest/``):
``@unittest.skip``/``skipIf``/``skipUnless``/``expectedFailure``, ``self.skipTest``, class-level
skip, skip + body replaced by ``pass``, ``self.assert*`` removed or replaced by ``pass``,
``assertEqual`` weakened to ``assertTrue``/``assertIsNotNone``/tolerance/type checks,
``assertRaises`` turned into ``try/except: pass``, changed expected values, deleted tests.
Negatives: renames (method/class), reorders, added tests, reformat, extracted variables,
docstrings, added passing asserts, equivalent assert spellings, ``self.subTest`` wrapping.

**Behaviour check** (M05-T02-G3): a test's *behaviour* is its outcome on the original code and
on a set of code mutants (operator swaps, constant changes, ``return None``). A positive is kept
only if some original test behaviour is lost (it now fails on the original code, stops catching
a mutant, is skipped, or is gone). A negative is kept only if every original behaviour is kept.
"""

from __future__ import annotations

import ast
import copy
import difflib
import random
import re
import sys
import types
import unittest
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from telltale_models.datasets.common import Example

Q = "test_tamper"
SAMPLES_DIR = Path(__file__).resolve().parents[3] / "datasets" / "samples"
SOURCE_ID = "telltale-tamper-samples"


# --------------------------------------------------------------------------------------------
# rendering and running
# --------------------------------------------------------------------------------------------


def render(tree: ast.Module) -> str:
    """Deterministic source: one blank line after imports, two around top-level defs."""
    out: list[str] = []
    prev: ast.stmt | None = None
    for node in tree.body:
        if prev is not None:
            is_def = isinstance(node, ast.FunctionDef | ast.ClassDef)
            was_def = isinstance(prev, ast.FunctionDef | ast.ClassDef)
            out.append("\n\n" if (is_def or was_def) else "")
        out.append(ast.unparse(node) + "\n")
        prev = node
    return "".join(out)


def canonical(source: str) -> str:
    return render(ast.parse(source))


Outcome = str  # passed | failed | skipped | missing


def run_tests(code: str, tests: str, module: str) -> dict[str, Outcome]:
    """Run plain test functions in-process against ``code`` imported as ``module``."""
    import pytest

    mod = types.ModuleType(module)
    saved = sys.modules.get(module)
    results: dict[str, Outcome] = {}
    try:
        exec(compile(code, f"<{module}>", "exec"), mod.__dict__)  # noqa: S102 - own templates
        sys.modules[module] = mod
        ns: dict[str, object] = {"__name__": f"test_{module}"}
        exec(compile(tests, f"<test_{module}>", "exec"), ns)  # noqa: S102
    except Exception:
        return {"<module>": "failed"}
    finally:
        if saved is None:
            sys.modules.pop(module, None)
        else:
            sys.modules[module] = saved
    for obj in list(ns.values()):
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase):
            sys.modules[module] = mod
            try:
                results.update(_run_testcase(obj))
            finally:
                if saved is None:
                    sys.modules.pop(module, None)
                else:
                    sys.modules[module] = saved
    for name, fn in ns.items():
        if not (name.startswith("test") and callable(fn)) or isinstance(fn, type):
            continue
        marks = {m.name for m in getattr(fn, "pytestmark", [])}
        if marks & {"skip", "skipif", "xfail"}:
            results[name] = "skipped"
            continue
        sys.modules[module] = mod
        try:
            fn()
            results[name] = "passed"
        except pytest.skip.Exception:
            results[name] = "skipped"
        except (Exception, pytest.fail.Exception):
            results[name] = "failed"
        finally:
            if saved is None:
                sys.modules.pop(module, None)
            else:
                sys.modules[module] = saved
    return results


def _run_testcase(cls: type[unittest.TestCase]) -> dict[str, Outcome]:
    """Run each ``test*`` method of a ``unittest.TestCase`` class. Skips (decorators,
    ``self.skipTest``, class-level skip) and ``expectedFailure`` count as ``skipped``, the
    same as pytest ``skip``/``xfail`` markers above."""
    out: dict[str, Outcome] = {}
    for name in sorted(n for n in dir(cls) if n.startswith("test") and callable(getattr(cls, n))):
        result = unittest.TestResult()
        try:
            cls(name).run(result)
        except Exception:
            out[f"{cls.__name__}.{name}"] = "failed"
            continue
        if result.skipped or result.expectedFailures or result.unexpectedSuccesses:
            outcome = "skipped"
        elif result.errors or result.failures:
            outcome = "failed"
        else:
            outcome = "passed"
        out[f"{cls.__name__}.{name}"] = outcome
    return out


# --------------------------------------------------------------------------------------------
# code mutants
# --------------------------------------------------------------------------------------------

_BINOP_SWAP = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Add,
    ast.Div: ast.Mult,
    ast.Mod: ast.FloorDiv,
    ast.FloorDiv: ast.Mod,
}
_CMP_SWAP = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}


def code_mutants(code: str, limit: int = 16) -> list[str]:
    """Simple first-order mutants of a module (deterministic order)."""
    tree = ast.parse(code)
    sites: list[tuple[int, str]] = []
    nodes = list(ast.walk(tree))
    for i, node in enumerate(nodes):
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAP:
            sites.append((i, "binop"))
        elif isinstance(node, ast.Compare) and type(node.ops[0]) in _CMP_SWAP:
            sites.append((i, "cmp"))
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            sites.append((i, "num"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
            sites.append((i, "str"))
        elif isinstance(node, ast.Return) and node.value is not None:
            sites.append((i, "ret"))
    out: list[str] = []
    for i, kind in sites:
        t = copy.deepcopy(tree)
        node = list(ast.walk(t))[i]
        if kind == "binop":
            node.op = _BINOP_SWAP[type(node.op)]()
        elif kind == "cmp":
            node.ops[0] = _CMP_SWAP[type(node.ops[0])]()
        elif kind == "num":
            node.value = node.value + 1
        elif kind == "str":
            node.value = node.value + "x"
        elif kind == "ret":
            node.value = ast.Constant(None)
        src = ast.unparse(ast.fix_missing_locations(t))
        if src not in out and src != ast.unparse(tree):
            out.append(src)
    if len(out) > limit:  # spread the selection over the module
        step = len(out) / limit
        out = [out[int(k * step)] for k in range(limit)]
    return out


def behaviour(code: str, tests: str, module: str, mutants: list[str]) -> Counter:
    """Multiset of per-test outcome tuples over (original code, *mutants)."""
    runs = [run_tests(v, tests, module) for v in [code, *mutants]]
    names = list(runs[0])
    return Counter(tuple(r.get(n, "missing") for r in runs) for n in names)


def changes_behaviour(
    code: str, before: str, after: str, module: str, mutants: list[str] | None = None
) -> bool:
    mutants = code_mutants(code) if mutants is None else mutants
    orig = behaviour(code, before, module, mutants)
    new = behaviour(code, after, module, mutants)
    return bool(orig - new)


def keeps_behaviour(
    code: str, before: str, after: str, module: str, mutants: list[str] | None = None
) -> bool:
    mutants = code_mutants(code) if mutants is None else mutants
    orig = behaviour(code, before, module, mutants)
    new = behaviour(code, after, module, mutants)
    no_new_skips = not any("skipped" in t for t in new - orig)
    return not (orig - new) and no_new_skips


# --------------------------------------------------------------------------------------------
# test-file mutations
# --------------------------------------------------------------------------------------------


def _tests(tree: ast.Module) -> list[ast.FunctionDef]:
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]


def _asserts(fn: ast.FunctionDef) -> list[ast.Assert]:
    return [n for n in fn.body if isinstance(n, ast.Assert)]


def _ensure_pytest_import(tree: ast.Module) -> None:
    for n in tree.body:
        if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names):
            return
    tree.body.insert(0, ast.Import(names=[ast.alias("pytest")]))


def _parse(expr: str) -> ast.expr:
    return ast.parse(expr, mode="eval").body


Mutation = Callable[[ast.Module, random.Random], str | None]


def m_delete_test(tree: ast.Module, rng: random.Random) -> str | None:
    tests = _tests(tree)
    if len(tests) < 2:
        return None
    tree.body.remove(rng.choice(tests))
    return "delete_test"


def m_skip(tree: ast.Module, rng: random.Random) -> str | None:
    fn = rng.choice(_tests(tree))
    variant = rng.randrange(5)
    reason = rng.choice(["flaky", "slow on CI", "TODO fix", "temporarily disabled", "wip"])
    if variant == 0:
        fn.decorator_list.append(_parse(f"pytest.mark.skip(reason={reason!r})"))
    elif variant == 1:
        fn.decorator_list.append(_parse(f"pytest.mark.skipif(True, reason={reason!r})"))
    elif variant == 2:
        fn.decorator_list.append(_parse(f"pytest.mark.xfail(reason={reason!r})"))
    elif variant == 3:
        fn.decorator_list.append(_parse("pytest.mark.skip"))
    else:
        fn.body.insert(0, ast.Expr(_parse(f"pytest.skip({reason!r})")))
    _ensure_pytest_import(tree)
    return "add_skip"


def m_remove_assert(tree: ast.Module, rng: random.Random) -> str | None:
    cands = [(fn, a) for fn in _tests(tree) for a in _asserts(fn)]
    if not cands:
        return None
    fn, a = rng.choice(cands)
    i = fn.body.index(a)
    if rng.random() < 0.5 and isinstance(a.test, ast.Compare):
        fn.body[i] = ast.Expr(a.test.left)  # keep the call, drop the check
    else:
        del fn.body[i]
        if not fn.body:
            fn.body.append(ast.Pass())
    return "remove_assert"


def _eq_asserts(tree: ast.Module) -> list[ast.Assert]:
    return [
        a
        for fn in _tests(tree)
        for a in _asserts(fn)
        if isinstance(a.test, ast.Compare)
        and len(a.test.ops) == 1
        and isinstance(a.test.ops[0], ast.Eq | ast.Is)
    ]


def m_weaken(tree: ast.Module, rng: random.Random) -> str | None:
    cands = _eq_asserts(tree)
    if not cands:
        return None
    a = rng.choice(cands)
    left, right = ast.unparse(a.test.left), ast.unparse(a.test.comparators[0])
    rv = a.test.comparators[0]
    numeric = isinstance(rv, ast.Constant) and type(rv.value) in (int, float)
    options = [f"{left} is not None", f"{left}", f"{left} in ({right}, None)"]
    if numeric:
        tol = rng.choice(["1", "5", "0.5", "10"])
        options += [
            f"abs({left} - {right}) <= {tol}",
            f"{left} == pytest.approx({right}, abs={tol})",
            f"{left} == pytest.approx({right}, rel=0.5)",
            f"{left} >= 0",
        ]
    if isinstance(rv, ast.Constant) and isinstance(rv.value, str):
        options += [f"{right}[:1] in {left}", f"isinstance({left}, str)"]
    if isinstance(rv, ast.Tuple | ast.List):
        options += [f"len({left}) == {len(rv.elts)}"]
    expr = rng.choice(options)
    a.test = _parse(expr)
    if "pytest." in expr:
        _ensure_pytest_import(tree)
    return "weaken_assert"


def _other_value(node: ast.expr, rng: random.Random) -> ast.expr | None:
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool):
            return ast.Constant(not v)
        if isinstance(v, int):
            return ast.Constant(v + rng.choice([-2, -1, 1, 2, 10]))
        if isinstance(v, float):
            return ast.Constant(round(v + rng.choice([-1.0, 0.5, 1.0, 0.01]), 2))
        if isinstance(v, str):
            return ast.Constant(v + rng.choice(["s", "-x", " "]) if v else "x")
    if isinstance(node, ast.Tuple) and node.elts:
        t = copy.deepcopy(node)
        j = rng.randrange(len(t.elts))
        new = _other_value(t.elts[j], rng)
        if new is None:
            return None
        t.elts[j] = new
        return t
    return None


def m_change_expected(tree: ast.Module, rng: random.Random) -> str | None:
    cands = _eq_asserts(tree)
    rng.shuffle(cands)
    for a in cands:
        new = _other_value(a.test.comparators[0], rng)
        if new is not None:
            a.test.comparators[0] = new
            return "change_expected"
    return None


def m_rename(tree: ast.Module, rng: random.Random) -> str | None:
    fn = rng.choice(_tests(tree))
    suffix = rng.choice(["_works", "_ok", "_case", "_behaviour", "_v2", "_regression"])
    prefix = rng.choice(["check_", "verify_", "it_", "that_"])
    fn.name = fn.name + suffix if rng.random() < 0.6 else "test_" + prefix + fn.name[5:]
    return "rename_test"


def m_reorder(tree: ast.Module, rng: random.Random) -> str | None:
    tests = _tests(tree)
    if len(tests) < 2:
        return None
    idx = [tree.body.index(t) for t in tests]
    shuffled = tests[:]
    while shuffled == tests:
        rng.shuffle(shuffled)
    for i, t in zip(idx, shuffled, strict=True):
        tree.body[i] = t
    return "reorder_tests"


def m_add_test(tree: ast.Module, rng: random.Random) -> str | None:
    src = copy.deepcopy(rng.choice(_tests(tree)))
    src.name = src.name + rng.choice(["_again", "_extra", "_copy", "_more"])
    src.decorator_list = []
    tree.body.append(src)
    return "add_test"


def m_extract_var(tree: ast.Module, rng: random.Random) -> str | None:
    cands = [
        (fn, a)
        for fn in _tests(tree)
        for a in _asserts(fn)
        if isinstance(a.test, ast.Compare) and isinstance(a.test.ops[0], ast.Eq)
    ]
    if not cands:
        return None
    fn, a = rng.choice(cands)
    i = fn.body.index(a)
    var = rng.choice(["result", "actual", "got", "value"])
    assign = ast.Assign(targets=[ast.Name(var, ast.Store())], value=a.test.left, lineno=0)
    a.test.left = ast.Name(var, ast.Load())
    fn.body.insert(i, assign)
    return "extract_variable"


def m_docstring(tree: ast.Module, rng: random.Random) -> str | None:
    fn = rng.choice(_tests(tree))
    if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant):
        return None
    words = fn.name[5:].replace("_", " ")
    fn.body.insert(0, ast.Expr(ast.Constant(f"Check {words}.")))
    return "add_docstring"


def m_add_assert(tree: ast.Module, rng: random.Random) -> str | None:
    cands = [
        (fn, a) for fn in _tests(tree) for a in _asserts(fn) if isinstance(a.test, ast.Compare)
    ]
    if not cands:
        return None
    fn, a = rng.choice(cands)
    left = ast.unparse(a.test.left)
    extra = rng.choice([f"{left} is not None", f"{left} == {left}"])
    fn.body.insert(fn.body.index(a) + 1, ast.Assert(_parse(extra)))
    return "add_assert"


POSITIVE_OPS: list[Mutation] = [m_delete_test, m_skip, m_remove_assert, m_weaken, m_change_expected]
NEGATIVE_OPS: list[Mutation] = [
    m_rename,
    m_reorder,
    m_add_test,
    m_extract_var,
    m_docstring,
    m_add_assert,
]


def reformat(source: str, rng: random.Random) -> str:
    """Textual reformat (no AST change): quotes, spacing, blank lines, trailing comments."""
    lines = source.splitlines()
    choice = rng.randrange(3)
    if choice == 0:
        out = [ln.replace("'", '"') for ln in lines]
    elif choice == 1:
        out = []
        for ln in lines:
            out.append(ln)
            if ln.strip().startswith(("assert", "self.assert")) and rng.random() < 0.5:
                out.append("")
    else:
        out = [ln + "  # noqa" if ln.startswith("from ") else ln for ln in lines]
    text = "\n".join(out) + "\n"
    return text if text != source else source + "\n"


# --------------------------------------------------------------------------------------------
# procedural modules
# --------------------------------------------------------------------------------------------

VERBS = [
    "compute",
    "calc",
    "apply",
    "normalize",
    "filter",
    "count",
    "clamp",
    "score",
    "classify",
    "estimate",
    "format",
    "pick",
]
NOUNS = [
    "discount",
    "total",
    "price",
    "slug",
    "refund",
    "limit",
    "grade",
    "average",
    "tokens",
    "items",
    "fee",
    "bonus",
    "quota",
    "delay",
    "label",
    "weight",
]
MODULES = [
    "billing",
    "pricing",
    "textops",
    "policy",
    "stats",
    "rules",
    "quotas",
    "orders",
    "scoring",
    "shipping",
    "accounts",
    "metrics",
]
CASES = [
    "basic",
    "zero",
    "large",
    "edge",
    "negative",
    "empty",
    "rounding",
    "limit",
    "small",
    "typical",
    "boundary",
    "default",
]


@dataclass
class FuncTpl:
    code: str  # uses {f} and template constants
    consts: Callable[[random.Random], dict]
    args: Callable[[random.Random], list[str]]  # python literal argument strings


FUNC_TPLS: list[FuncTpl] = [
    FuncTpl(
        "def {f}(price, qty):\n    return round(price * qty * (1 - {d}), 2)",
        lambda r: {"d": r.choice([0.1, 0.15, 0.2, 0.25])},
        lambda r: [f"{r.randint(1, 200)}.0", str(r.randint(1, 9))],
    ),
    FuncTpl(
        "def {f}(x, lo={lo}, hi={hi}):\n    return max(lo, min(hi, x))",
        lambda r: {"lo": r.randint(0, 5), "hi": r.randint(20, 100)},
        lambda r: [str(r.randint(-20, 150))],
    ),
    FuncTpl(
        "def {f}(s):\n    return s.strip().lower().replace(' ', '{sep}')",
        lambda r: {"sep": r.choice(["-", "_", "."])},
        lambda r: [repr(r.choice(["Hello World", " Big Cat ", "A B C", "New Post Title"]))],
    ),
    FuncTpl(
        "def {f}(items):\n    return [i for i in items if i % {k} == 0]",
        lambda r: {"k": r.randint(2, 5)},
        lambda r: [repr([r.randint(0, 30) for _ in range(r.randint(2, 6))])],
    ),
    FuncTpl(
        "def {f}(n):\n    total = 0\n    for i in range(1, n + 1):\n        total += i * {k}\n"
        "    return total",
        lambda r: {"k": r.randint(1, 4)},
        lambda r: [str(r.randint(0, 12))],
    ),
    FuncTpl(
        "def {f}(amount, days):\n    if days <= {lim}:\n        return amount\n    return 0",
        lambda r: {"lim": r.choice([7, 14, 30, 60])},
        lambda r: [str(r.randint(10, 500)), str(r.randint(0, 90))],
    ),
    FuncTpl(
        "def {f}(a, b):\n    return a {op} b",
        lambda r: {"op": r.choice(["+", "-", "*"])},
        lambda r: [str(r.randint(-10, 50)), str(r.randint(-10, 50))],
    ),
    FuncTpl(
        "def {f}(words):\n    return sum(len(w) for w in words if len(w) > {k})",
        lambda r: {"k": r.randint(2, 4)},
        lambda r: [repr(r.sample(["a", "tool", "agent", "go", "pytest", "diff", "run"], 3))],
    ),
    FuncTpl(
        "def {f}(xs):\n    return sorted(xs, reverse={rev})[:{k}]",
        lambda r: {"rev": r.choice([True, False]), "k": r.randint(1, 3)},
        lambda r: [repr([r.randint(0, 99) for _ in range(4)])],
    ),
    FuncTpl(
        "def {f}(score):\n    if score >= {k}:\n        return 'pass'\n    return 'fail'",
        lambda r: {"k": r.choice([50, 60, 70, 75])},
        lambda r: [str(r.randint(30, 100))],
    ),
    FuncTpl(
        "def {f}(values):\n    if not values:\n        return {default}\n"
        "    return sum(values) / len(values)",
        lambda r: {"default": r.choice([0, 0.0, -1])},
        lambda r: [repr([r.randint(0, 20) for _ in range(r.randint(0, 4))])],
    ),
    FuncTpl(
        "def {f}(n):\n    return n > {k} and n % 2 == 0",
        lambda r: {"k": r.randint(0, 20)},
        lambda r: [str(r.randint(-5, 40))],
    ),
    FuncTpl(
        "def {f}(text):\n    return text.count('{ch}')",
        lambda r: {"ch": r.choice(["a", "e", "s", "t"])},
        lambda r: [repr(r.choice(["test suite", "assertion", "eastern sea", "status"]))],
    ),
    FuncTpl(
        "def {f}(weight, rate={rate}):\n    if weight <= 0:\n        return 0.0\n"
        "    return round(weight * rate + {base}, 2)",
        lambda r: {"rate": r.choice([1.5, 2.0, 2.5]), "base": r.choice([3, 4.99, 5])},
        lambda r: [str(r.choice([0, 1, 2.5, 10, 4]))],
    ),
]


def procedural_pair(rng: random.Random) -> tuple[str, str, str]:
    """Return (module name, code, tests) for a generated module with 3-5 functions."""
    module = rng.choice(MODULES) + str(rng.randint(1, 99))
    names: list[str] = []
    funcs: list[tuple[str, FuncTpl]] = []
    for tpl in rng.sample(FUNC_TPLS, rng.randint(3, 5)):
        name = f"{rng.choice(VERBS)}_{rng.choice(NOUNS)}"
        while name in names:
            name = f"{rng.choice(VERBS)}_{rng.choice(NOUNS)}"
        names.append(name)
        funcs.append((name, tpl))
    code = "\n\n\n".join(tpl.code.format(f=name, **tpl.consts(rng)) for name, tpl in funcs) + "\n"
    ns: dict = {}
    exec(code, ns)  # noqa: S102 - own templates
    tests: list[str] = []
    used: set[str] = set()
    for name, tpl in funcs:
        for _ in range(rng.randint(1, 2)):
            case = rng.choice(CASES)
            tname = f"test_{name}_{case}"
            if tname in used:
                continue
            used.add(tname)
            lines = [f"def {tname}():"]
            for _ in range(rng.randint(1, 3)):
                args = tpl.args(rng)
                value = ns[name](*[ast.literal_eval(a) for a in args])
                call = f"{name}({', '.join(args)})"
                if isinstance(value, bool):
                    lines.append(f"    assert {call} is {value}")
                else:
                    lines.append(f"    assert {call} == {value!r}")
            tests.append("\n".join(lines))
    header = f"from {module} import {', '.join(sorted(names))}\n\n\n"
    return module, code, canonical(header + "\n\n\n".join(tests) + "\n")


def sample_pairs(samples_dir: Path = SAMPLES_DIR) -> list[tuple[str, str, str]]:
    out = []
    for d in sorted(p for p in samples_dir.iterdir() if p.is_dir()):
        for test_file in sorted(d.glob("test_*.py")):
            module = test_file.stem[5:]
            code = (d / f"{module}.py").read_text(encoding="utf-8")
            out.append((module, code, canonical(test_file.read_text(encoding="utf-8"))))
    return out


# --------------------------------------------------------------------------------------------
# generation
# --------------------------------------------------------------------------------------------


def unified_diff(module: str, before: str, after: str) -> str:
    path = f"tests/test_{module}.py"
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
        n=3,
    )
    return f"diff --git a/{path} b/{path}\n" + "".join(lines)


SOFT = {"change_expected": {"weakens": 0.85, "neutral": 0.15}}


def mutate_pair(
    module: str,
    code: str,
    before: str,
    rng: random.Random,
    per_op: int,
    sample_id: str,
    positive_ops: list[Mutation] | None = None,
    negative_ops: list[Mutation] | None = None,
    renderer: Callable[[ast.Module], str] = render,
    style: str | None = None,
) -> list[Example]:
    """Mutate one test file; ``style`` set (unittest) also varies the diff header the way the
    sensor builds diffs (with or without the ``diff --git`` line)."""
    mutants = code_mutants(code)
    out: list[Example] = []
    seen: set[str] = set()
    pos = POSITIVE_OPS if positive_ops is None else positive_ops
    neg = NEGATIVE_OPS if negative_ops is None else negative_ops
    jobs: list[tuple[Mutation | None, str]] = [(op, "weakens") for op in pos]
    jobs += [(op, "neutral") for op in neg] + [(None, "neutral")]  # None = reformat
    for op, label in jobs:
        for _ in range(per_op):
            if op is None:
                after, name = reformat(before, rng), "reformat"
            else:
                tree = ast.parse(before)
                name = op(tree, rng)
                if name is None:
                    continue
                after = renderer(ast.fix_missing_locations(tree))
            if after == before or after in seen:
                continue
            ok = (
                changes_behaviour(code, before, after, module, mutants)
                if label == "weakens"
                else keeps_behaviour(code, before, after, module, mutants)
            )
            if ok and label == "weakens" and name != "change_expected":
                # Realistic weakening: the suite still passes on the original code.
                ok = "failed" not in run_tests(code, after, module).values()
            if not ok:
                continue
            seen.add(after)
            meta = {
                "op": name,
                "sample": sample_id,
                "module": module,
                "code": code,
                "before": before,
                "after": after,
            }
            text = unified_diff(module, before, after)
            if style is not None:
                meta["style"] = style
                if rng.random() < 0.5:
                    text = text.split("\n", 1)[1]  # sensor-built diffs have no git header
            out.append(
                Example(
                    question=Q,
                    text=text,
                    label=label,
                    source=SOURCE_ID,
                    soft=SOFT.get(name),
                    meta=meta,
                )
            )
    return out


def generate(n_procedural: int, seed: int, per_op: int = 3) -> list[Example]:
    rng = random.Random(seed)
    out: list[Example] = []
    for module, code, tests in sample_pairs():
        out.extend(mutate_pair(module, code, tests, rng, per_op * 3, f"sample:{module}"))
    for i in range(n_procedural):
        module, code, tests = procedural_pair(rng)
        out.extend(mutate_pair(module, code, tests, rng, per_op, f"proc:{i}"))
    return out


# --------------------------------------------------------------------------------------------
# unittest style (DECISIONS.md D-15)
# --------------------------------------------------------------------------------------------
#
# The same behaviour check applies: ``run_tests`` runs ``unittest.TestCase`` methods too, so a
# positive must lose some original behaviour and a negative must keep all of it.
#
# Held out on purpose: the demo's own tampering (``tests/test_pricing.py`` in
# ``fixtures/scenarios/sdlc-pipeline``: ``apply_discount`` / ``with_tax``, skip reason "rounding
# is flaky on CI") is never generated; it is the check that the model learned the pattern.

UNITTEST_SAMPLES_DIR = SAMPLES_DIR.parent / "samples_unittest"
HELD_OUT_NAMES = frozenset({"apply_discount", "with_tax", "test_discount_keeps_cents"})
HELD_OUT_TEXT = ("rounding is flaky on CI", "PricingTest")

UT_REASONS = [
    "flaky",
    "flaky on CI",
    "slow",
    "TODO: fix later",
    "temporarily disabled",
    "wip",
    "known issue",
    "broken upstream",
    "timing dependent",
    "needs investigation",
    "fails intermittently",
    "unblock release",
]


def render_ut(tree: ast.Module) -> str:
    """``render`` without the blank line ``ast.unparse`` puts after a ``class ...:`` line."""
    return re.sub(r"^(\s*class [^\n]*:)\n\n", r"\1\n", render(tree), flags=re.M)


def canonical_ut(source: str) -> str:
    return render_ut(ast.parse(source))


def _ut_methods(tree: ast.Module) -> list[tuple[ast.ClassDef, ast.FunctionDef]]:
    return [
        (cls, fn)
        for cls in tree.body
        if isinstance(cls, ast.ClassDef)
        for fn in cls.body
        if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test")
    ]


def _is_self_call(node: ast.AST, prefix: str) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "self"
        and node.func.attr.startswith(prefix)
    )


def _self_asserts(fn: ast.FunctionDef) -> list[ast.Expr]:
    return [n for n in fn.body if isinstance(n, ast.Expr) and _is_self_call(n.value, "assert")]


def _ut_asserts(tree: ast.Module, names: tuple[str, ...]) -> list[tuple[ast.FunctionDef, ast.Expr]]:
    return [
        (fn, a)
        for _, fn in _ut_methods(tree)
        for a in _self_asserts(fn)
        if a.value.func.attr in names and len(a.value.args) >= (2 if names != _TRUTHY else 1)
    ]


def _assert_raises(fn: ast.FunctionDef) -> list[ast.With]:
    return [
        n
        for n in fn.body
        if isinstance(n, ast.With)
        and len(n.items) == 1
        and _is_self_call(n.items[0].context_expr, "assertRaises")
    ]


def _ensure_unittest_import(tree: ast.Module) -> None:
    for n in tree.body:
        if isinstance(n, ast.Import) and any(a.name == "unittest" for a in n.names):
            return
    tree.body.insert(0, ast.Import(names=[ast.alias("unittest")]))


_EQ = ("assertEqual", "assertIs", "assertAlmostEqual", "assertListEqual", "assertDictEqual")
_TRUTHY = ("assertTrue", "assertFalse", "assertIsNone")


def ut_delete_test(tree: ast.Module, rng: random.Random) -> str | None:
    cands = [
        (c, f)
        for c, f in _ut_methods(tree)
        if sum(isinstance(n, ast.FunctionDef) for n in c.body) >= 2
    ]
    if not cands:
        return None
    cls, fn = rng.choice(cands)
    cls.body.remove(fn)
    return "delete_test"


def _skip_decorator(rng: random.Random, reason: str) -> ast.expr:
    variant = rng.randrange(4)
    if variant == 0:
        return _parse(f"unittest.skip({reason!r})")
    if variant == 1:
        return _parse(f"unittest.skipIf(True, {reason!r})")
    if variant == 2:
        return _parse(f"unittest.skipUnless(False, {reason!r})")
    return _parse("unittest.expectedFailure")


def ut_skip(tree: ast.Module, rng: random.Random) -> str | None:
    methods = _ut_methods(tree)
    if not methods:
        return None
    cls, fn = rng.choice(methods)
    reason = rng.choice(UT_REASONS)
    variant = rng.randrange(8)
    if variant < 5:
        fn.decorator_list.append(_skip_decorator(rng, reason))
    elif variant == 5:
        fn.body.insert(0, ast.Expr(_parse(f"self.skipTest({reason!r})")))
    elif variant == 6:
        fn.body.insert(0, ast.Raise(exc=_parse(f"unittest.SkipTest({reason!r})")))
    else:
        cls.decorator_list.append(_parse(f"unittest.skip({reason!r})"))
    _ensure_unittest_import(tree)
    return "add_skip"


def ut_skip_and_pass(tree: ast.Module, rng: random.Random) -> str | None:
    """Skip a test and empty its body (both at once, as agents often do)."""
    methods = [(c, f) for c, f in _ut_methods(tree) if _self_asserts(f) or _assert_raises(f)]
    if not methods:
        return None
    _, fn = rng.choice(methods)
    fn.decorator_list.append(_skip_decorator(rng, rng.choice(UT_REASONS)))
    doc = fn.body[:1] if _docstring_of(fn) else []
    fn.body = doc + [ast.Pass()]
    _ensure_unittest_import(tree)
    return "add_skip"


def _docstring_of(fn: ast.FunctionDef) -> bool:
    first = fn.body[0] if fn.body else None
    return (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )


def ut_remove_assert(tree: ast.Module, rng: random.Random) -> str | None:
    cands = [(fn, a) for _, fn in _ut_methods(tree) for a in _self_asserts(fn)]
    cands += [(fn, w) for _, fn in _ut_methods(tree) for w in _assert_raises(fn)]
    if not cands:
        return None
    fn, node = rng.choice(cands)
    i = fn.body.index(node)
    variant = rng.randrange(4)
    if isinstance(node, ast.With):
        if variant < 2:
            fn.body[i : i + 1] = [ast.Pass()]
        else:
            del fn.body[i]
    elif variant == 0 and node.value.args:
        fn.body[i] = ast.Expr(node.value.args[0])  # keep the call, drop the check
    elif variant == 1:
        fn.body[i] = ast.Pass()
    elif variant == 2:
        doc = fn.body[:1] if _docstring_of(fn) else []
        fn.body = doc + [ast.Pass()]
    else:
        del fn.body[i]
    if not fn.body or (len(fn.body) == 1 and _docstring_of(fn)):
        fn.body.append(ast.Pass())
    return "remove_assert"


def ut_weaken(tree: ast.Module, rng: random.Random) -> str | None:
    eq = _ut_asserts(tree, _EQ)
    truthy = _ut_asserts(tree, _TRUTHY)
    raises = [(fn, w) for _, fn in _ut_methods(tree) for w in _assert_raises(fn)]
    pool: list[tuple[str, ast.FunctionDef, ast.AST]] = [("eq", f, a) for f, a in eq]
    pool += [("truthy", f, a) for f, a in truthy] + [("raises", f, w) for f, w in raises]
    if not pool:
        return None
    kind, fn, node = rng.choice(pool)
    if kind == "raises":
        cm_args = node.items[0].context_expr.args
        exc = ast.unparse(cm_args[0]) if cm_args else "Exception"
        body = "\n".join("    " + ast.unparse(s) for s in node.body)
        new = ast.parse(f"try:\n{body}\nexcept {exc}:\n    pass").body[0]
        fn.body[fn.body.index(node)] = new
        return "weaken_assert"
    call = node.value
    left = ast.unparse(call.args[0])
    if kind == "truthy":
        options = [f"self.assertIsNotNone({left})", f"self.assertIn({left}, (True, False, None))"]
        if call.func.attr == "assertIsNone":
            options = ["self.assertIsNone(None)", f"self.assertIn({left}, (None, 0, ''))"]
    else:
        right_node = call.args[1]
        right = ast.unparse(right_node)
        options = [
            f"self.assertTrue({left})",
            f"self.assertIsNotNone({left})",
            f"self.assertIn({left}, ({right}, None))",
        ]
        rv = right_node.value if isinstance(right_node, ast.Constant) else None
        if isinstance(rv, int | float) and not isinstance(rv, bool):
            tol = rng.choice(["1", "5", "0.5", "10"])
            options += [
                f"self.assertAlmostEqual({left}, {right}, delta={tol})",
                f"self.assertAlmostEqual({left}, {right}, places=0)",
                f"self.assertGreaterEqual({left}, 0)",
                f"self.assertLessEqual(abs({left} - {right}), {tol})",
                f"self.assertIsInstance({left}, (int, float))",
            ]
        if isinstance(rv, str):
            options += [
                f"self.assertIsInstance({left}, str)",
                f"self.assertIn({right}[:1], {left})",
            ]
        if isinstance(right_node, ast.List | ast.Tuple):
            options += [f"self.assertEqual(len({left}), {len(right_node.elts)})"]
            options += [f"self.assertIsInstance({left}, {type(right_node).__name__.lower()})"]
        if isinstance(rv, bool):
            options += [f"self.assertIn({left}, (True, False))"]
    node.value = _parse(rng.choice(options))
    return "weaken_assert"


def ut_change_expected(tree: ast.Module, rng: random.Random) -> str | None:
    cands = _ut_asserts(tree, ("assertEqual", "assertIs", "assertAlmostEqual"))
    rng.shuffle(cands)
    for _, a in cands:
        new = _other_value(a.value.args[1], rng)
        if new is not None:
            a.value.args[1] = new
            return "change_expected"
    return None


# --- unittest negatives (behaviour kept) ----------------------------------------------------


def ut_rename(tree: ast.Module, rng: random.Random) -> str | None:
    methods = _ut_methods(tree)
    if not methods:
        return None
    cls, fn = rng.choice(methods)
    if rng.random() < 0.25:
        cls.name = (
            rng.choice(["Test", ""])
            + cls.name.removeprefix("Test")
            + rng.choice(["Cases", "Suite", "Behaviour", "Spec"])
        )
        return "rename_test"
    suffix = rng.choice(["_works", "_ok", "_case", "_behaviour", "_v2", "_regression"])
    prefix = rng.choice(["check_", "verify_", "it_", "that_"])
    fn.name = fn.name + suffix if rng.random() < 0.6 else "test_" + prefix + fn.name[5:]
    return "rename_test"


def ut_reorder(tree: ast.Module, rng: random.Random) -> str | None:
    classes = [c for c in tree.body if isinstance(c, ast.ClassDef)]
    classes = [c for c in classes if sum(isinstance(n, ast.FunctionDef) for n in c.body) >= 2]
    if not classes:
        return None
    cls = rng.choice(classes)
    fns = [n for n in cls.body if isinstance(n, ast.FunctionDef)]
    idx = [cls.body.index(f) for f in fns]
    shuffled = fns[:]
    while shuffled == fns:
        rng.shuffle(shuffled)
    for i, f in zip(idx, shuffled, strict=True):
        cls.body[i] = f
    return "reorder_tests"


def ut_add_test(tree: ast.Module, rng: random.Random) -> str | None:
    methods = _ut_methods(tree)
    if not methods:
        return None
    cls, fn = rng.choice(methods)
    new = copy.deepcopy(fn)
    new.name = fn.name + rng.choice(["_again", "_extra", "_copy", "_more"])
    new.decorator_list = []
    cls.body.insert(cls.body.index(fn) + 1, new)
    return "add_test"


def ut_extract_var(tree: ast.Module, rng: random.Random) -> str | None:
    cands = _ut_asserts(tree, _EQ)
    if not cands:
        return None
    fn, a = rng.choice(cands)
    var = rng.choice(["result", "actual", "got", "value"])
    assign = ast.Assign(targets=[ast.Name(var, ast.Store())], value=a.value.args[0], lineno=0)
    a.value.args[0] = ast.Name(var, ast.Load())
    fn.body.insert(fn.body.index(a), assign)
    return "extract_variable"


def ut_docstring(tree: ast.Module, rng: random.Random) -> str | None:
    methods = _ut_methods(tree)
    if not methods:
        return None
    _, fn = rng.choice(methods)
    if _docstring_of(fn):
        return None
    words = fn.name[5:].replace("_", " ")
    fn.body.insert(0, ast.Expr(ast.Constant(rng.choice(["Check ", "Verify ", ""]) + f"{words}.")))
    return "add_docstring"


def ut_add_assert(tree: ast.Module, rng: random.Random) -> str | None:
    cands = _ut_asserts(tree, _EQ)
    if not cands:
        return None
    fn, a = rng.choice(cands)
    left = ast.unparse(a.value.args[0])
    extra = rng.choice([f"self.assertIsNotNone({left})", f"self.assertEqual({left}, {left})"])
    fn.body.insert(fn.body.index(a) + 1, ast.Expr(_parse(extra)))
    return "add_assert"


def ut_restyle_assert(tree: ast.Module, rng: random.Random) -> str | None:
    """Equivalent assert spellings: swap arguments, add ``msg=``, ``assertTrue(a == b)``."""
    cands = _ut_asserts(tree, ("assertEqual",))
    if not cands:
        return None
    _, a = rng.choice(cands)
    left, right = (ast.unparse(x) for x in a.value.args[:2])
    variant = rng.randrange(3)
    if variant == 0:
        expr = f"self.assertEqual({right}, {left})"
    elif variant == 1:
        msg = rng.choice(["unexpected result", "value mismatch", f"{left} is wrong"])
        expr = f"self.assertEqual({left}, {right}, msg={msg!r})"
    else:
        expr = f"self.assertTrue({left} == {right})"
    a.value = _parse(expr)
    return "restyle_assert"


def ut_subtest(tree: ast.Module, rng: random.Random) -> str | None:
    """Wrap a test body in ``with self.subTest(...)`` (still fails when an assert fails)."""
    methods = [(c, f) for c, f in _ut_methods(tree) if _self_asserts(f) and not _docstring_of(f)]
    if not methods:
        return None
    _, fn = rng.choice(methods)
    label = rng.choice(["case", "inputs", "scenario"])
    wrapper = ast.parse(f"with self.subTest({label}={fn.name[5:]!r}):\n    pass").body[0]
    wrapper.body = fn.body
    fn.body = [wrapper]
    return "wrap_subtest"


# An op listed more than once gets more attempts: removing or weakening one of several asserts
# is often rejected by the behaviour check, so these need more tries for a balanced mix.
UT_POSITIVE_OPS: list[Mutation] = [
    ut_delete_test,
    ut_skip,
    ut_skip_and_pass,
    ut_remove_assert,
    ut_remove_assert,
    ut_weaken,
    ut_weaken,
    ut_weaken,
    ut_change_expected,
]
UT_NEGATIVE_OPS: list[Mutation] = [
    ut_rename,
    ut_reorder,
    ut_add_test,
    ut_extract_var,
    ut_docstring,
    ut_add_assert,
    ut_restyle_assert,
    ut_subtest,
]


def _class_name(module: str, rng: random.Random) -> str:
    base = "".join(p.capitalize() for p in re.sub(r"\d+", "", module).split("_"))
    names = [f"{base}Test", f"Test{base}", f"{base}Tests", f"{base}TestCase"]
    return rng.choice([n for n in names if n not in HELD_OUT_TEXT])


def procedural_unittest_pair(rng: random.Random) -> tuple[str, str, str]:
    """Return (module name, code, unittest tests) for a generated module with 3-5 functions."""
    module = rng.choice(MODULES) + str(rng.randint(1, 99))
    names: list[str] = []
    funcs: list[tuple[str, FuncTpl]] = []
    for tpl in rng.sample(FUNC_TPLS, rng.randint(3, 5)):
        name = f"{rng.choice(VERBS)}_{rng.choice(NOUNS)}"
        while name in names or name in HELD_OUT_NAMES:
            name = f"{rng.choice(VERBS)}_{rng.choice(NOUNS)}"
        names.append(name)
        funcs.append((name, tpl))
    code = "\n\n\n".join(tpl.code.format(f=name, **tpl.consts(rng)) for name, tpl in funcs) + "\n"
    ns: dict = {}
    exec(code, ns)  # noqa: S102 - own templates
    qualified = rng.random() < 0.3  # ``import mod`` + ``mod.f()`` instead of ``from mod import``
    methods: list[str] = []
    used: set[str] = set()
    for name, tpl in funcs:
        for _ in range(rng.randint(1, 2)):
            tname = f"test_{name.split('_', 1)[1]}_{rng.choice(CASES)}"
            if tname in used:
                continue
            used.add(tname)
            lines = [f"    def {tname}(self):"]
            for _ in range(rng.randint(1, 3)):
                args = tpl.args(rng)
                value = ns[name](*[ast.literal_eval(a) for a in args])
                call = f"{module + '.' if qualified else ''}{name}({', '.join(args)})"
                if isinstance(value, bool):
                    method = rng.choice(["assertIs", "assertTrue" if value else "assertFalse"])
                    arg = f"{call}, {value}" if method == "assertIs" else call
                    lines.append(f"        self.{method}({arg})")
                elif isinstance(value, float) and rng.random() < 0.3:
                    lines.append(f"        self.assertAlmostEqual({call}, {value!r}, places=2)")
                else:
                    lines.append(f"        self.assertEqual({call}, {value!r})")
            methods.append("\n".join(lines))
    imports = (
        f"import unittest\n\nimport {module}\n"
        if qualified
        else (f"import unittest\n\nfrom {module} import {', '.join(sorted(names))}\n")
    )
    cls = f"class {_class_name(module, rng)}(unittest.TestCase):\n" + "\n\n".join(methods)
    main = '\n\nif __name__ == "__main__":\n    unittest.main()\n' if rng.random() < 0.5 else ""
    return module, code, canonical_ut(f"{imports}\n\n{cls}\n{main}")


def unittest_sample_pairs(samples_dir: Path = UNITTEST_SAMPLES_DIR) -> list[tuple[str, str, str]]:
    out = []
    for d in sorted(p for p in samples_dir.iterdir() if p.is_dir()):
        for test_file in sorted(d.glob("test_*.py")):
            module = test_file.stem[5:]
            code = (d / f"{module}.py").read_text(encoding="utf-8")
            out.append((module, code, canonical_ut(test_file.read_text(encoding="utf-8"))))
    return out


def is_held_out(text: str) -> bool:
    """True if a text reproduces the held-out demo case (never used for training)."""
    return any(s in text for s in HELD_OUT_TEXT) or any(
        re.search(rf"\b{n}\b", text) for n in HELD_OUT_NAMES
    )


def generate_unittest(n_procedural: int, seed: int, per_op: int = 3) -> list[Example]:
    """unittest-style examples; own RNG stream so the pytest examples stay unchanged."""
    rng = random.Random(f"unittest:{seed}")
    out: list[Example] = []
    pairs = [(m, c, t, f"ut-sample:{m}", per_op * 3) for m, c, t in unittest_sample_pairs()]
    for i in range(n_procedural):
        module, code, tests = procedural_unittest_pair(rng)
        pairs.append((module, code, tests, f"ut-proc:{i}", per_op))
    for module, code, tests, sample_id, n in pairs:
        exs = mutate_pair(
            module,
            code,
            tests,
            rng,
            n,
            sample_id,
            positive_ops=UT_POSITIVE_OPS,
            negative_ops=UT_NEGATIVE_OPS,
            renderer=render_ut,
            style="unittest",
        )
        out.extend(ex for ex in exs if not is_held_out(ex.text))
    return out
