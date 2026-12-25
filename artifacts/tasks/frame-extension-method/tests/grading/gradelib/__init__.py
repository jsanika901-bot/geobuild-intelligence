"""Shared grading library for the field_eng graders.

One implementation of the parts every task grader needs, so a task grader
supplies only what is genuinely task-specific: its constraint families, its
objective and bound, and its register map.

  scoring    the tiered-constraint / gated-objective score and O calibration
  register   constraint-register matching and the B8 forfeit rule; B11 precision;
             the one `value_from` resolver the graders share
  artifacts  degenerate-safe parsers for the deliverable formats
  runner     grader entrypoint: isolation, limits, always-a-score exits
"""

from .artifacts import Parsed, as_float, is_placeholder, parse_json, parse_markdown, parse_table, row_complete
from .register import (VALUE_FROM, Distractor, MapEntry, entry_value, norm_key,
                       resolve_value_from, score_register)
from .runner import (DEV_SPLIT, ERR_EXEC, ERR_NO_SUBMISSION, ERR_TIMEOUT, HELDOUT_SPLIT,
                     OK, SPLITS, active_split, graded_items, main, write_metrics)
from .scoring import HARD, SOFT, Family, ItemResult, aggregate, calibrate

__all__ = [
    "Parsed", "as_float", "is_placeholder", "parse_json", "parse_markdown", "parse_table",
    "row_complete", "VALUE_FROM", "Distractor", "MapEntry", "entry_value", "norm_key",
    "resolve_value_from", "score_register", "DEV_SPLIT", "ERR_EXEC",
    "ERR_NO_SUBMISSION", "ERR_TIMEOUT", "HELDOUT_SPLIT", "OK", "SPLITS",
    "active_split", "graded_items", "main", "write_metrics", "HARD", "SOFT", "Family",
    "ItemResult", "aggregate", "calibrate",
]
