"""Service operations intelligence — when to visit a government office.

This package answers the question the knowledge base cannot: *when* should a
citizen go, how long will it take, and what will make the trip wasted.

Provenance is the central concern. No national dataset of Sri Lankan
government-office wait times exists, so the catalog seeds a transparent
synthetic prior from ``config/service_operations.yaml``. Citizen-reported
observations then move each estimate toward reality via
``estimator.blend_observations``. Every value carries a ``source`` of
``synthetic_prior``, ``community_observed``, or ``official`` and must be
labelled accordingly wherever it is shown.
"""

from __future__ import annotations

__all__ = ["advisor", "calendar", "catalog", "estimator"]
