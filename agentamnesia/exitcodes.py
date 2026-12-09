"""Process exit codes shared by `audit` and `watch`.

audit: 0 ok | 1 probe status differs from the expected table | 4 preflight failed
       | 5 a probe errored | 6 bad usage
watch: 0 ok | 1 probe status changed | 2 newer SDK on PyPI (probes match)
       | 3 no usable baseline | 4 preflight failed (including: openminion not installed)
       | 5 watch could not complete | 6 bad usage (--simulate-change id unknown, or
       known but without a result row)
"""
EXIT_OK = 0
EXIT_DEVIATION = 1   # audit: differs from expected table; watch: probe status changed
EXIT_NEW_SDK = 2     # watch only
EXIT_NO_BASELINE = 3  # watch only
EXIT_PREFLIGHT = 4   # environment cannot run probes, no probe ran
EXIT_PROBE_ERROR = 5  # audit: a probe errored; watch: it could not complete
EXIT_USAGE = 6       # audit: bad usage; watch: --simulate-change id unknown or without a result row
