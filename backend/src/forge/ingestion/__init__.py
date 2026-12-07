"""Document ingestion (M3): upload, storage, safe parsing and extraction.

Sits above ``forge.finance.persistence`` and ``forge.platform`` and below ``forge.api``.
Parsers use the standard library only (M3_PROPOSAL §8), behind explicit limits.
"""
