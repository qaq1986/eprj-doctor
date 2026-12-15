# Test fixtures

`official-example/` is the public `eprj3-example` sample project from
<https://github.com/easyeda/easyeda-eprj3-format> (official EasyEDA
format reference repository). It is used here as a read-only happy-path
fixture. Every mutation in the tests is made on a temporary copy.

The five test cases in `tests/test_eprj_doctor.py` are:

1. `test_case1_official_example_is_clean` — known-good example → no findings.
2. `test_case2_duplicate_designator` — change R2 → R1 → EPRJ006.
3. `test_case3_deleted_wire_group` — tombstone a WIRE → EPRJ003.
4. `test_case4_corrupted_line` — append a broken log line → EPRJ001.
5. `test_case5_semantic_diff` — rename a designator and move a wire → diff reports it.

A sixth test validates the OpenAI-compatible `--explain` request against
a local mock HTTP server (no external network is used).
