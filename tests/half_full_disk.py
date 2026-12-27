"""Run the command in a child process that takes the disk to be half full.

A run that sweeps for real reports how full the host's filesystem is, unless
the child is given the usage.
"""

# A program for ``python -P -c``: the console script's own call, after the
# sweep's usage query is replaced.
PROGRAM = (
    "import sys, rust_cleanup\n"
    "from rust_cleanup import sweep\n"
    "sweep.usage_percent = lambda _: 50.0\n"
    "sys.exit(rust_cleanup.main())\n"
)
