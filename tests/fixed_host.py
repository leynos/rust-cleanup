"""Run the command in a child process that does not read the host's state.

A sweep's result depends on how full the host's filesystem is, and on whether
every one of its processes can be inspected. A test that asserts the result of
a run gives the child both.
"""

# A program for ``python -P -c``: the console script's own call, after the
# sweep's usage query and its process inspection are replaced. The disk is half
# full, and the inspection is a detector that read nothing, so it is certain and
# names no build. Files, streams, and deletion are real.
PROGRAM = (
    "import sys, rust_cleanup\n"
    "from rust_cleanup import active_build, sweep\n"
    "sweep.usage_percent = lambda _: 50.0\n"
    "detector = active_build.ProcActiveBuildDetector\n"
    "detector.snapshot = detector\n"
    "sys.exit(rust_cleanup.main())\n"
)
