# Prototype intake expectations — unvalidated

`expected.json` is the archive member `tests/expected.json` of the
[original prototype archive](../../../docs/prototype/K-CVA-Prototype.zip), kept
byte for byte under #180; [PORT_MANIFEST.json](../../../docs/prototype/PORT_MANIFEST.json)
records its SHA-256. Its values are **unvalidated**: the prototype's expected
results for the [intake cases](../../fixtures/prototype/README.md), as written by
its Decimal reference `tests/derivations/prototype_reference.py`, whose
independence is not certified ([porting record](../../../docs/prototype/PORTING.md)).
No numerical correctness is claimed for them.

The file is never regenerated or repaired: the `prototype-layout` gate
(`tools/check_prototype.py`) fails if its bytes differ from the archive's.
Running the reference script rewrites it; restore it with `git checkout`.
