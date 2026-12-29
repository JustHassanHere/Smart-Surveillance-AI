"""Standalone AI evaluation for contract 3.0."""
from .data import load_dataset
from .evaluator import evaluate, match_events
from .experiments import sweep
from .fake import fake_pipeline

__all__ = ["evaluate", "fake_pipeline", "load_dataset", "match_events", "sweep"]
