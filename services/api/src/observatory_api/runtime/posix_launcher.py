"""POSIX pre-exec launcher, run by the *platform's own* trusted interpreter.

``preexec_fn`` is unsafe in the threaded API server, so limits are applied in
this tiny process instead, which then ``execv``s the target interpreter.
Fails closed: if a requested restriction cannot be applied, it exits 126
without starting the target.

Usage: python -I posix_launcher.py '<json limits>' -- <target argv...>
"""

import json
import os
import resource
import sys

EXIT_ISOLATION_FAILED = 126


def main() -> None:
    limits = json.loads(sys.argv[1])
    if sys.argv[2] != "--":
        sys.exit(EXIT_ISOLATION_FAILED)
    target = sys.argv[3:]
    try:
        if limits.get("block_network"):
            os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)
        cpu = limits.get("cpu_seconds")
        if cpu:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"isolation setup failed: {exc}\n")
        sys.exit(EXIT_ISOLATION_FAILED)
    os.execv(target[0], target)


if __name__ == "__main__":
    main()
