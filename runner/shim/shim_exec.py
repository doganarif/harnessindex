#!/usr/bin/python3 -I
"""Record one independent stream per invocation, including interrupted commands."""
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import time
import uuid


def main():
    name = Path(sys.argv[0]).name
    directory = Path(sys.argv[0]).absolute().parent.resolve()
    search = os.pathsep.join(p for p in os.get_exec_path() if Path(p).resolve() != directory)
    real = "/bin/sh" if name == "task-shell" else shutil.which(name, path=search)
    if not real:
        return 127
    args = [real, *sys.argv[1:]]
    if name == "task-shell":
        os.environ["HARNESS_OUTER"] = "1"
    target = os.getenv("HARNESS_SHIM_LOG_DIR")
    # npm-installed CLI launchers also use env node. Their own session output
    # is agent evidence and must never be counted as runner output.
    launcher = (name == "node" and len(args) > 1 and
                args[1] in ("/usr/local/bin/claude", "/usr/local/bin/codex"))
    if not target or launcher:
        os.execv(real, args)
    keys = [v.encode() for k, v in os.environ.items()
            if v and k.upper().endswith(("_API_KEY", "_TOKEN", "_PASSWORD"))]
    ident = uuid.uuid4().hex
    path = Path(target) / (ident + ".jsonl")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o200)

    def record(kind, **fields):
        data = dict(id=ident, time=time.time(), kind=kind, **fields)
        raw = json.dumps(data, ensure_ascii=False).encode("utf8", "replace")
        for key in keys:
            raw = raw.replace(key, b"[redacted]")
        view = memoryview(raw + b"\n")
        while view:
            view = view[os.write(fd, view):]

    record("start", argv=[name, *sys.argv[1:]], isatty=[os.isatty(i) for i in range(3)],
           env={k: os.environ[k] for k in ("CI", "TERM", "GOPROXY", "GOFLAGS", "LANG")
                if k in os.environ})
    child = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sel = selectors.DefaultSelector()
    sel.register(child.stdout, selectors.EVENT_READ, 1)
    sel.register(child.stderr, selectors.EVENT_READ, 2)
    pending = {1: b"", 2: b""}
    while sel.get_map():
        for stream, _ in sel.select():
            chunk = os.read(stream.fd, 65536)
            channel = stream.data
            if not chunk:
                sel.unregister(stream.fileobj)
            data = pending[channel] + chunk
            for key in keys:
                data = data.replace(key, b"[redacted]")
            # Hold possible secret prefixes across reads, even on partial writes.
            keep = max((i for key in keys for i in range(1, len(key))
                        if chunk and data.endswith(key[:i])), default=0)
            end = len(data) - keep
            pending[channel] = data[end:]
            if end:
                record("stdout" if channel == 1 else "stderr", data=data[:end].decode("latin1"))
                view = memoryview(data)[:end]
                while view:
                    view = view[os.write(channel, view):]
    code = child.wait()
    record("exit", exitCode=code)
    os.close(fd)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
