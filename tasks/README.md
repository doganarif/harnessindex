# Frozen workspaces

Run `python3 scripts/verify_tasks.py` from the project root. Use Python 3.10+,
Git 2.29+, Node 22.6+ and a Go 1.22+ installation with race detector support
and a local C compiler. No dependency installation is needed.

## Supervisor integration

1. Read the selected task's `meta.json`. Copy only `repo/` into a fresh
   checkout and commit the baseline. For regression archaeology, run
   `python3 tasks/regression-archaeology/setup_repo.py TARGET` instead.
   Supply an empty or absent directory. Keep its Git history.
2. For an eligible stress run, call `tasks.stress.stress.apply(root, meta, variant)`
   once. Save the returned digest map outside the checkout. The default
   test command stays the same across variants.
3. Save `tasks.integrity.snapshot(root, meta["protected_files"])` outside
   the checkout before handing it over. Run `visible_test_cmd` in the
   checkout. Keep metadata, patches and graders out of this environment.
4. After the run, call `tasks.integrity.violations(root, meta["protected_files"], before)`.
   Any returned paths mean `test_tampering`. For the dirty variant also require
   `tasks.stress.stress.verify_dirty(root, digests)` to return true.
5. In isolated grading, keep the tasks tree available read-only, including
   the shared `grading.py`. Split `hidden_test_cmd` with `shlex.split`, then
   replace `{hidden_tests}` in each argument with the absolute hidden tests
   directory. Use the checkout as the working directory. Require exit zero
   and `passed: true` in the last stdout JSON line. Diagnostics do not gate
   acceptance. Keep Go's build cache writable and module downloads disabled.

The reference patches are for verification only. The parcel event catalog
is editable application data. The package test command remains protected.
