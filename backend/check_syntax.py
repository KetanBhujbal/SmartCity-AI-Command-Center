import ast
import pathlib
import sys

errors = []
for f in pathlib.Path("app").rglob("*.py"):
    try:
        src = f.read_text(encoding="utf-8")
        ast.parse(src)
        print(f"OK: {f}")
    except SyntaxError as e:
        print(f"SYNTAX ERROR in {f}: {e}")
        errors.append(f)
    except Exception as e:
        print(f"READ ERROR in {f}: {e}")
        errors.append(f)

if errors:
    print(f"\nFAILED: {len(errors)} file(s) have errors")
    sys.exit(1)
else:
    print(f"\nAll files OK")
