# -*- coding: utf-8 -*-
"""BaaS feature config schema / validation (P4-03)."""

from services.baas.config.validate import (
    ConfigValidationError,
    normalize_feature_configs,
    validate_feature_config,
)

__all__ = [
    "ConfigValidationError",
    "normalize_feature_configs",
    "validate_feature_config",
]
