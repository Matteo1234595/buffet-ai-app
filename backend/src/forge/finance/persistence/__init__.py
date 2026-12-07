"""Persistence of confirmed statements and engine analyses (M3.1).

Sits above ``forge.platform`` and ``forge.finance.engine`` and below ``forge.api``. Every
function runs inside a tenant transaction, so RLS applies to every statement.
"""
