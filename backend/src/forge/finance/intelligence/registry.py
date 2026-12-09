"""Registry digest of rs-1.0.0 (RULES §16.1).

``RULE_SET_DIGEST`` is the SHA-256 of the canonical JSON (sorted keys, compact separators,
UTF-8) of the registry. In M2b.1 the registry holds what this increment implements: reason
codes with kind and message, the ``ref`` token formats, the tables of classes (§5.2),
directions (§11) and ``METHOD_PARAMS`` (§5.4), the declared inputs (§4.6), the compatible
formula sets (§3.3), the tolerance (§2.8) and the result families and components (§16.6).
M2b.2 adds rules, templates, names (A.1), the illustrative policy, the formatting rules and
the banned terms: the digest changes then (``rs-1.0.0`` is not released yet).
"""

from __future__ import annotations

import hashlib
from typing import Final

from forge.finance.intelligence import RULE_SET
from forge.finance.intelligence._arith import TOLERANCE_FACTOR
from forge.finance.intelligence.output import COMPONENTS, FAMILIES, canonical_json
from forge.finance.intelligence.reasons import REASON_SPECS, TOKEN_FORMATS
from forge.finance.intelligence.tables import (
    BRIDGE_INPUTS,
    COMPATIBLE_FORMULA_SETS,
    DIRECTIONS,
    DUPONT3_INPUTS,
    DUPONT5_INPUTS,
    FLOW_METRICS,
    METHOD_PARAMS,
    ROI2_INPUTS,
    STOCK_METRICS,
    VOLMARGIN_INPUTS,
)


def registry_payload() -> dict[str, object]:
    return {
        "rule_set": RULE_SET,
        "compatible_formula_sets": dict(COMPATIBLE_FORMULA_SETS),
        "reason_codes": [
            {"code": s.code.value, "kind": s.kind.value, "message": s.message} for s in REASON_SPECS
        ],
        "ref_tokens": list(TOKEN_FORMATS),
        "metric_classes": {
            "flow": list(FLOW_METRICS),
            "stock": list(STOCK_METRICS),
            "normalized": "all other ids of the formula set",
        },
        "directions": {metric: d.value for metric, d in DIRECTIONS.items()},
        "method_params": sorted(METHOD_PARAMS),
        "declared_inputs": {
            "DELTA_*:M TREND.*:M CMP.*:M": ["M"],
            "DUPONT3.* SHAPLEY.DUPONT3.*": list(DUPONT3_INPUTS),
            "DUPONT5.* SHAPLEY.DUPONT5.*": list(DUPONT5_INPUTS),
            "ROI2.* SHAPLEY.ROI2.*": list(ROI2_INPUTS),
            "BRIDGE:* BRIDGE.RESIDUAL": list(BRIDGE_INPUTS),
            "VOLMARGIN.*": list(VOLMARGIN_INPUTS),
        },
        "tolerance_factor": str(TOLERANCE_FACTOR),
        "result_families": list(FAMILIES),
        "result_components": {k: list(v) for k, v in COMPONENTS.items()},
    }


RULE_SET_DIGEST: Final = hashlib.sha256(canonical_json(registry_payload())).hexdigest()
