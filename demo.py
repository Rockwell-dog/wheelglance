"""Show a release regression using two temporary wheel-shaped fixtures."""
from tempfile import TemporaryDirectory
from test_wheelglance import fixture
from wheelglance import main

if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        old = fixture(folder, "1.0", files=["toy/__init__.py", "toy/py.typed"],
                      entry="[console_scripts]\ntoy=toy:run")
        new = fixture(folder, "1.1", requires="Requires-Dist: rich>=13", python=">=3.11")
        result = main([str(old), str(new)])
        if result != 1:
            raise SystemExit("Expected the release gate to flag removals")
        print("Demo passed. The release gate caught both removals.")
