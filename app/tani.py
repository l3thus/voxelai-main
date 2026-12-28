"""Kısa Python işlevleri için sınırlı, yan etkisiz aritmetik tanısı."""
import ast
import operator

import dosya
import egitim


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}


def checked(value):
    if type(value) is not int or value.bit_length() > 48:
        raise ValueError
    return value


def number(expr, values, depth=0):
    if depth > 12:
        raise ValueError
    if isinstance(expr, ast.Name):
        return values[expr.id]
    if isinstance(expr, ast.Constant):
        return checked(expr.value)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub):
        return -number(expr.operand, values, depth + 1)
    if isinstance(expr, ast.BinOp) and type(expr.op) in OPS:
        left = number(expr.left, values, depth + 1)
        right = number(expr.right, values, depth + 1)
        return checked(OPS[type(expr.op)](left, right))
    raise ValueError


def helper(root, module, name):
    imports = [(n.module, a.name) for n in module.body if isinstance(n, ast.ImportFrom)
               and not n.level and n.module and n.module.isidentifier()
               for a in n.names if (a.asname or a.name) == name]
    if len(imports) != 1:
        raise ValueError
    path, symbol = imports[0]
    data = dosya.raw(dosya.safe_path(root, path + ".py"))
    if not data or len(data) > 16000:
        raise ValueError
    text = dosya.decode(data)
    if egitim.SENSITIVE.search(text) or "<|" in text:
        raise ValueError
    tree = ast.parse(text)
    matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == symbol]
    if len(matches) != 1 or len(list(ast.walk(matches[0]))) > 96:
        raise ValueError
    return matches[0]


def bindings(fn, inputs, resolve=None):
    args = fn.args
    if (fn.decorator_list or args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs
            or len(args.args) != len(inputs) or not 1 <= len(fn.body) <= 8
            or not isinstance(fn.body[-1], ast.Return)):
        raise ValueError
    values = {p.arg: v for p, v in zip(args.args, inputs)}
    for stmt in fn.body[:-1]:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)):
            raise ValueError
        val = stmt.value
        if (resolve and isinstance(val, ast.Call) and isinstance(val.func, ast.Name)
                and val.func.id not in values and not val.keywords and len(val.args) <= 6):
            nested = resolve(val.func.id)
            bound = bindings(nested, [number(a, values) for a in val.args])
            result = number(nested.body[-1].value, bound)
        else:
            result = number(val, values)
        values[stmt.targets[0].id] = result
    return values


def suggest(root, tests, failed, module, fn):
    """Yalnızca tek işleç değişimi tüm görünür örnekleri açıklıyorsa öner."""
    if not isinstance(fn, ast.FunctionDef) or len(list(ast.walk(fn))) > 128:
        return ""
    if failed not in tests.body or not isinstance(failed.test, ast.Compare):
        return ""
    call = failed.test.left
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return ""
    cache = {}

    def resolve(name):
        if name not in cache:
            if cache:
                raise ValueError
            cache[name] = helper(root, module, name)
        return cache[name]

    try:
        examples = {}
        for stmt in tests.body:
            if not isinstance(stmt, ast.Assert) or not isinstance(stmt.test, ast.Compare):
                continue
            cmp = stmt.test
            c = cmp.left
            if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == call.func.id):
                continue
            if (len(cmp.ops) != 1 or not isinstance(cmp.ops[0], ast.Eq)
                    or c.keywords or len(c.args) > 6 or len(examples) >= 16):
                return ""
            inputs = tuple(number(a, {}) for a in c.args)
            expected = number(cmp.comparators[0], {})
            if inputs in examples and examples[inputs][1] != expected:
                return ""
            if inputs not in examples:
                examples[inputs] = bindings(fn, inputs, resolve), expected
        if len(examples) < 2:
            return ""
        expr = fn.body[-1].value
        rows = list(examples.values())
        if all(number(expr, env) == expected for env, expected in rows):
            return ""
        hits = set()
        for node in ast.walk(expr):
            if not isinstance(node, ast.BinOp) or type(node.op) not in OPS:
                continue
            old = node.op
            for op in OPS:
                if op is type(old):
                    continue
                try:
                    node.op = op()
                    if all(number(expr, env) == expected for env, expected in rows):
                        hits.add(ast.unparse(expr))
                except (ArithmeticError, ValueError):
                    continue
                finally:
                    node.op = old
        if len(hits) == 1:
            line = hits.pop()
            if len(line) <= 200:
                return (f"\n{len(rows)} farklı girdiye uyan tek işleç düzeltmesi (statik öneri): "
                        f"return {line}\nDosyayı incele ve gerçek testle doğrula.")
    except (ValueError, ArithmeticError, KeyError, SyntaxError, OSError, RecursionError):
        pass
    return ""
