"""The matrices here are small: more threads only make NumPy slower."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
