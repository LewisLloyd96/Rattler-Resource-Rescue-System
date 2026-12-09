"""Run every final-project acceptance test (test_part*.py) and print a summary.

  python "Sprint Cycles/Final Project/Testing/run_final_tests.py"
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import final_common  # noqa: E402

for path in sorted(HERE.glob('test_part*.py')):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(f'\n== {module.TITLE} ==')
    module.run()

passed = sum(final_common.results)
print(f'\n{passed}/{len(final_common.results)} checks passed')
sys.exit(0 if passed == len(final_common.results) else 1)
