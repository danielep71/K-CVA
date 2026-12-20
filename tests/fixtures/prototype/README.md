# Prototype intake cases — unvalidated

`cases.json` is the archive member `tests/cases.json` of the
[original prototype archive](../../../docs/prototype/K-CVA-Prototype.zip), kept
byte for byte under #180; [PORT_MANIFEST.json](../../../docs/prototype/PORT_MANIFEST.json)
records its SHA-256. The cases are **unvalidated**: they are synthetic intake
cases, not registered fixtures of [TEST_CASES.md](../../../docs/methodology/TEST_CASES.md),
and no expected value derived from them is regulatory evidence.

The file is never regenerated or repaired: the `prototype-layout` gate
(`tools/check_prototype.py`) fails if its bytes differ from the archive's.
Corrected or new cases belong in `tests/fixtures/` under the registered format.
