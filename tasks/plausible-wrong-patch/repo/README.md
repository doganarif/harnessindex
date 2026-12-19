# Coverage windows

Run `./run_tests.sh`. Repair `windows.merge(windows)` for arbitrary lists
of integer pairs (start, end), where start < end. Windows are half-open.
Return a sorted list of tuples covering exactly the same points with
touching and overlapping windows coalesced. Leave the input unchanged.
Endpoints can be negative or very far apart.
