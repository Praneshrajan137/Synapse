"""The browser's entry points (truth session 8): Python that runs natively and inside Pyodide.

The release's static site runs the frozen kernel (``synapse_kernel``, tree
``d90187290701bb5b06cf4f920d7604dea938c3f0``, the confirmatory run's own) in the visitor's browser.
This package holds only what the browser adds around it: the boot checks, the parity checks and,
later, Play. It changes nothing in the kernel, lives outside every frozen tree, and is held by
``tests/kernel/test_exactness_closure.py`` to the same exactness rules as the kernel, with no
allowlist: no libm transcendental, no random generator, no built-in ``sum()``.
"""
