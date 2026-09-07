from pathlib import Path

target = Path("demo-output.txt")
target.write_text("SideEffectMap saw this file appear.\n", encoding="utf-8")
print(target)

