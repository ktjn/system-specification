"""Plant one defect at a time; each must be caught as expected: by a compiler diagnostic code, or by a failing `test`."""
import shutil, tempfile
from pathlib import Path

from run_tests import blood

INV, CONC = "inventory.blood", "concurrency_tests.blood"
DEFECTS = [  # caught by, name, file, old, new
    ("unhandled_failure", "undeclared failure", INV, "    if qty == 0", "    if qty > 1000 { fail std.Malformed { at: 0 } }\n    if qty == 0"),
    ("non_exhaustive_match", "unmapped failure mode", INV, "ProductNotFound, InsufficientInventory }", "ProductNotFound, InsufficientInventory, Blocked }"),
    ("service_wiring", "undeclared dependency", INV, "    if qty == 0", "    let _ = std.sys.Clock.now()\n    if qty == 0"),
    ("worker_violation", "unlocked sharing", CONC, "shared.with { mut v => (try v.reserve(\"k${i % 200}\", \"a\", 1)) is .Ok(_) }", "(try inv.reserve(\"k${i % 200}\", \"a\", 1)) is .Ok(_)"),
    ("test", "last unit refused", INV, "qty > stock", "qty >= stock"),
    ("test", "zero quantity accepted", INV, "    if qty == 0 { fail .InvalidQuantity }\n", ""),
    ("test", "stock check missing", INV, "    if qty > stock { fail .InsufficientInventory }\n", ""),
    ("test", "stock not decremented", INV, "    inv.stock.insert(product.clone(), take(stock, qty))\n", ""),
    ("test", "wrong decrement", INV, "    stock - qty\n", "    stock - 1\n"),
    ("test", "repeated key reserves again", INV, "    if inv.reservations.lookup(key) is .Some(existing) { return existing }\n", ""),
    ("test", "reservation not recorded", INV, "    inv.reservations.insert(key.clone(), made.clone())\n", ""),
    ("test", "wrong failure mode", INV, "fail .ProductNotFound", "fail .InsufficientInventory"),
    ("test", "wrong product returned", INV, "product: product.clone(), qty }", "product: \"other\", qty }"),
    ("test", "wrong status code", INV, "=> 404", "=> 409"),
]


def caught_by(ws):
    report = blood("check", cwd=ws)[1]
    if not report["ok"]: return "+".join(sorted({d.split(" rejected ")[1].split(":")[0] for d in report["diagnostics"]}))
    report = blood("test", cwd=ws)[1]
    assert not report["refused"], report["refusals"]
    return "test" if report["failed"] else "survived"


def main():
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        shutil.copytree(".", ws, ignore=shutil.ignore_patterns("__pycache__"))
        assert caught_by(ws) == "survived", "the unmodified code must pass"
        for expected, name, file, old, new in DEFECTS:
            text = (ws / file).read_text()
            assert text.count(old) == 1, f"{name}: text must occur once"
            (ws / file).write_text(text.replace(old, new))
            caught = caught_by(ws)
            (ws / file).write_text(text)
            wrong += caught != expected
            print(f"{caught:22} {name}" + ("" if caught == expected else f"  (expected {expected})"))
    if wrong: raise SystemExit(f"{wrong} defects not caught as expected")


if __name__ == "__main__": main()
