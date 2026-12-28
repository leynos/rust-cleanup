"""Run the command in a child process that does not read the host's state.

A sweep's result depends on how full the host's filesystem is, and on whether
every one of its processes can be inspected. A test that asserts the result of
a run gives the child both.
"""

# The normal entry point with a half-full disk and a certain empty snapshot.
# The files, streams, invocation lock and deletion remain real.
PROGRAM = (
    "import sys, rust_cleanup\n"
    "from rust_cleanup.active_build import ProcActiveBuildDetector\n"
    "sys.exit(rust_cleanup.main(usage_getter=lambda _: 50.0, "
    "active_build_detector=ProcActiveBuildDetector()))\n"
)
