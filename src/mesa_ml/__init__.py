"""Surrogate-based optimisation of reactive distillation for methyl salicylate."""

__version__ = "0.1.0"

from .doe import DesignSpace, sample
from .economics import Economics
from .mock_backend import MockBackend

__all__ = ["DesignSpace", "sample", "Economics", "MockBackend", "__version__"]
