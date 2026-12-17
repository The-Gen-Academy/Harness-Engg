"""Restore a missing coupon precondition in generated Playwright revisions."""

import ast


def _total_assertion(dollars: int) -> str:
    return f"assert total(checkout_page) == '${dollars}.00'"


# Every third seat is free. Each remaining seat is $100, or $80 with BUILD20.
_PAID = {n: n - n // 3 for n in range(1, 11)}
_AFTER_CLEAR = {_total_assertion(paid * 100): paid * 80 for paid in _PAID.values()}
_AFTER_CHANGE = {
    f"checkout_page.locator('#quantity').fill('{n}')": _total_assertion(paid * 80)
    for n, paid in _PAID.items()
}


def restore_coupon_setup(source: str) -> str:
    """Insert missing setup only for a straight-line, discounted quantity check.

    A test must first clear the coupon and assert a valid undiscounted total.
    Keep every assertion and check the cleared state before activating BUILD20.
    Leave unfamiliar test shapes alone for the independent evaluator.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source

    lines = source.splitlines(keepends=True)
    insertions = []
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        statements = [ast.unparse(stmt) for stmt in fn.body]
        for i in range(len(statements) - 4):
            clear, initial, fill, commit, check = statements[i:i + 5]
            if clear == "checkout_page.locator('#reset-demo').click()":
                if initial != _total_assertion(100):
                    continue
            elif clear != "checkout_page.locator('#remove-coupon').click()":
                continue
            if initial not in _AFTER_CLEAR or check != _AFTER_CHANGE.get(fill):
                continue
            if commit not in (
                "checkout_page.locator('#quantity').press('Tab')",
                "checkout_page.locator('#quantity').blur()",
            ):
                continue
            stmt = fn.body[i + 2]
            if lines[stmt.lineno - 1][:stmt.col_offset].strip():
                continue
            insertions.append((stmt.lineno - 1, _AFTER_CLEAR[initial]))

    for index, discounted in reversed(insertions):
        indent = lines[index][:len(lines[index]) - len(lines[index].lstrip())]
        setup = (
            '# Harness setup: verify coupon removal before activating it for the next check.',
            'assert checkout_page.locator("#remove-coupon").is_hidden()',
            'assert checkout_page.locator("#coupon").input_value() == ""',
            'checkout_page.locator("#coupon").fill("BUILD20")',
            'checkout_page.locator("#apply-coupon").click()',
            _total_assertion(discounted),
        )
        lines[index:index] = [indent + line + "\n" for line in setup]
    return "".join(lines)
