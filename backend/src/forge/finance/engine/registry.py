"""Registry of fs-1.1.0 results (spec §10): metadata for every id, plus the digest.

``FORMULA_SET_DIGEST`` is the SHA-256 of the canonical JSON serialisation of the registry
(sorted keys, compact separators, UTF-8): it changes whenever any definition changes.
``variant_keys`` lists the policy variants (spec §1.10) a result depends on, directly or
through the results it is computed from. ``introduced_in`` is the first formula set that
defines the id: ``fs-1.0.0`` was never released, so every id of fs-1.1.0 starts there.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from forge.finance.engine.model import Unit

CE = "conto_economico"
SPF = "stato_patrimoniale_finanziario"
SPU = "stato_patrimoniale_funzionale"
CF = "rendiconto_finanziario"
RED = "redditivita"
LIQ = "liquidita"
SOL = "solidita"
EFF = "efficienza"
VAL = "valore"

_CIN_VARIANTS = ("pfn", "c3")
_AVG_CIN = ("average", "pfn", "c3")
_VALUE_VARIANTS = ("average", "pfn", "c3", "wacc_weights", "cost_of_equity")

_ALWAYS = "Sempre calcolabile se gli input sono disponibili."
_PRIOR = "Richiede il bilancio dell'esercizio precedente."
_FIRST_RELEASE = "fs-1.1.0"


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    name_it: str
    category: str
    unit: Unit
    formula: str
    definition_it: str
    explanation_it: str
    validity: str
    variant_keys: tuple[str, ...] = ()
    introduced_in: str = _FIRST_RELEASE

    def as_dict(self) -> dict[str, object]:
        return {
            "metric_id": self.metric_id,
            "name_it": self.name_it,
            "category": self.category,
            "unit": self.unit.value,
            "formula": self.formula,
            "definition_it": self.definition_it,
            "explanation_it": self.explanation_it,
            "validity": self.validity,
            "variant_keys": list(self.variant_keys),
            "introduced_in": self.introduced_in,
        }


_defs: list[MetricDefinition] = []


def _m(  # noqa: PLR0917 - compact declarative table
    metric_id: str,
    name_it: str,
    category: str,
    unit: Unit,
    formula: str,
    definition_it: str,
    explanation_it: str,
    validity: str = _ALWAYS,
    variant_keys: tuple[str, ...] = (),
) -> None:
    _defs.append(
        MetricDefinition(
            metric_id,
            name_it,
            category,
            unit,
            formula,
            definition_it,
            explanation_it,
            validity,
            variant_keys,
        )
    )


EUR, RATIO, MULT, DAYS, MONTHS = Unit.EUR, Unit.RATIO, Unit.MULTIPLE, Unit.DAYS, Unit.MONTHS

# --- §4 Conto economico ---------------------------------------------------------------
_m(
    "REVENUE",
    "Ricavi delle vendite e delle prestazioni",
    CE,
    EUR,
    "CE.A.1",
    "Ricavi della gestione caratteristica (voce A.1 del conto economico).",
    "Misura il volume d'affari dell'esercizio.",
)
_m(
    "PRODUCTION_VALUE_OPERATING",
    "Valore della produzione operativa",
    CE,
    EUR,
    "CE.A.1 + CE.A.2 + CE.A.3 + CE.A.4",
    "Ricavi più variazioni delle rimanenze di prodotti e lavori in corso e incrementi di "
    "immobilizzazioni per lavori interni.",
    "Misura quanto l'azienda ha prodotto nell'esercizio, venduto o no.",
)
_m(
    "EXTERNAL_COSTS",
    "Costi esterni",
    CE,
    EUR,
    "CE.B.6 + CE.B.11 + CE.B.7 + CE.B.8",
    "Consumi di materie (acquisti rettificati dalla variazione delle rimanenze), servizi e "
    "godimento di beni di terzi.",
    "Indica quanto della produzione è acquistato all'esterno.",
)
_m(
    "VALUE_ADDED",
    "Valore aggiunto",
    CE,
    EUR,
    "PRODUCTION_VALUE_OPERATING + CE.A.5 - EXTERNAL_COSTS - CE.B.14",
    "Ricchezza creata dall'azienda prima di remunerare personale, capitale e Stato.",
    "Misura il contributo dell'azienda rispetto a quanto acquista dai fornitori.",
)
_m(
    "EBITDA",
    "Margine operativo lordo (EBITDA)",
    CE,
    EUR,
    "ebitda_reported: VALUE_ADDED - CE.B.9; ebitda_core: reported - CE.A.5 + CE.B.14; "
    "ebitda_adjusted: reported + somma rettifiche",
    "Risultato operativo prima di ammortamenti, svalutazioni e accantonamenti.",
    "Approssima la capacità della gestione operativa di generare risorse.",
    "La variante ebitda_adjusted richiede almeno una rettifica dichiarata.",
    ("ebitda",),
)
_m(
    "EBIT",
    "Risultato operativo (EBIT)",
    CE,
    EUR,
    "CE.AB",
    "Differenza tra valore e costi della produzione (A - B).",
    "Misura il risultato della gestione operativa, inclusi proventi e oneri diversi.",
)
_m(
    "INTEREST_EXPENSE",
    "Oneri finanziari",
    CE,
    EUR,
    "CE.C.17",
    "Interessi e altri oneri finanziari (voce C.17).",
    "Costo del debito sostenuto nell'esercizio.",
)
_m(
    "PRE_TAX_INCOME",
    "Risultato prima delle imposte",
    CE,
    EUR,
    "CE.PRE_TAX",
    "Risultato prima delle imposte sul reddito (A - B +/- C +/- D).",
    "Risultato complessivo prima del prelievo fiscale.",
)
_m(
    "NET_INCOME",
    "Utile (perdita) dell'esercizio",
    CE,
    EUR,
    "CE.21",
    "Risultato netto dell'esercizio (voce 21).",
    "Quanto resta agli azionisti dopo tutti i costi e le imposte.",
)
_m(
    "D_AND_A",
    "Ammortamenti e svalutazioni delle immobilizzazioni",
    CE,
    EUR,
    "CE.B.10 - CE.B.10.d",
    "Ammortamenti e svalutazioni delle immobilizzazioni, escluse le svalutazioni dei crediti.",
    "Costi che non comportano uscite di cassa nell'esercizio.",
)
_m(
    "NOPAT",
    "Risultato operativo al netto delle imposte (NOPAT)",
    CE,
    EUR,
    "EBIT * (1 - nopat_tax_rate)",
    "Risultato operativo dopo un'imposizione teorica all'aliquota dichiarata.",
    "Misura il reddito operativo disponibile per i finanziatori.",
    "Richiede nopat_tax_rate compreso tra 0 e 1.",
)

# --- §5 Stato patrimoniale, criterio finanziario ---------------------------------------
_m(
    "TOTAL_ASSETS",
    "Totale attivo",
    SPF,
    EUR,
    "SP.TOT_ATTIVO",
    "Totale dell'attivo dello stato patrimoniale.",
    "Dimensione complessiva degli impieghi.",
)
_m(
    "LIQ_IMMEDIATE",
    "Liquidità immediate",
    SPF,
    EUR,
    "SP.C.IV",
    "Disponibilità liquide (depositi, assegni, cassa).",
    "Risorse immediatamente spendibili.",
)
_m(
    "LIQ_DEFERRED",
    "Liquidità differite",
    SPF,
    EUR,
    "(SP.C.II - SP.C.II.OLTRE) + SP.C.III + SP.D",
    "Crediti esigibili entro l'esercizio successivo, attività finanziarie non immobilizzate "
    "e ratei e risconti attivi.",
    "Impieghi che si trasformano in liquidità entro dodici mesi.",
)
_m(
    "INVENTORIES",
    "Rimanenze",
    SPF,
    EUR,
    "SP.C.I",
    "Rimanenze di magazzino e lavori in corso.",
    "Capitale immobilizzato nel ciclo produttivo e commerciale.",
)
_m(
    "CURRENT_ASSETS",
    "Attivo corrente",
    SPF,
    EUR,
    "LIQ_IMMEDIATE + LIQ_DEFERRED + INVENTORIES",
    "Impieghi a breve termine.",
    "Risorse che tornano liquide entro dodici mesi.",
)
_m(
    "NET_FIXED_ASSETS",
    "Attivo immobilizzato",
    SPF,
    EUR,
    "SP.B + SP.C.II.OLTRE + SP.A",
    "Immobilizzazioni, crediti esigibili oltre l'esercizio successivo e crediti verso soci.",
    "Impieghi a lungo termine.",
)
_m(
    "CURRENT_LIABILITIES",
    "Passività correnti",
    SPF,
    EUR,
    "(SP.P.D - SP.P.D.OLTRE) + SP.P.E",
    "Debiti esigibili entro l'esercizio successivo e ratei e risconti passivi.",
    "Fonti da rimborsare entro dodici mesi.",
)
_m(
    "NONCURRENT_LIABILITIES",
    "Passività consolidate",
    SPF,
    EUR,
    "SP.P.D.OLTRE + SP.P.B + SP.P.C",
    "Debiti esigibili oltre l'esercizio successivo, fondi per rischi e oneri e TFR.",
    "Fonti di terzi a medio-lungo termine.",
)
_m(
    "EQUITY",
    "Patrimonio netto",
    SPF,
    EUR,
    "SP.P.A",
    "Patrimonio netto (al lordo dei crediti verso soci per versamenti dovuti), senza i "
    "finanziamenti soci (esposti in QUASI_EQUITY o inclusi in PFN secondo la variante).",
    "Mezzi propri investiti dai soci e utili non distribuiti.",
)
_m(
    "CCN",
    "Capitale circolante netto",
    SPF,
    EUR,
    "CURRENT_ASSETS - CURRENT_LIABILITIES",
    "Differenza tra attivo corrente e passività correnti.",
    "Se positivo, le attività a breve coprono le passività a breve.",
)

# --- §6 Stato patrimoniale, criterio funzionale ----------------------------------------
_m(
    "CASH",
    "Disponibilità liquide",
    SPU,
    EUR,
    "SP.C.IV",
    "Disponibilità liquide.",
    "Componente attiva della posizione finanziaria netta.",
)
_m(
    "CURRENT_FIN_ASSETS",
    "Attività finanziarie correnti",
    SPU,
    EUR,
    "C3 * SP.C.III",
    "Attività finanziarie non immobilizzate, considerate in PFN solo se prontamente liquidabili.",
    "Riduce la posizione finanziaria netta quando le attività sono liquidabili.",
    _ALWAYS,
    ("c3",),
)
_m(
    "FIN_DEBT",
    "Debiti finanziari",
    SPU,
    EUR,
    "SP.P.D.1 + SP.P.D.2 + SP.P.D.4 + SP.P.D.5 + SH * SP.P.D.3 + LS * lease_debt "
    "+ IG * intragroup_financial_debt",
    "Obbligazioni, debiti verso banche e altri finanziatori, più le componenti previste "
    "dalla variante PFN scelta.",
    "Debito oneroso dell'azienda.",
    "Le varianti con leasing o intragruppo richiedono il relativo importo, valido, per "
    "ciascun esercizio (lease_debt e intragroup_financial_debt per il corrente, "
    "prior_lease_debt e prior_intragroup_financial_debt per il precedente).",
    ("pfn",),
)
_m(
    "PFN",
    "Posizione finanziaria netta",
    SPU,
    EUR,
    "FIN_DEBT - CASH - CURRENT_FIN_ASSETS",
    "Debiti finanziari al netto della liquidità; positiva = indebitamento netto.",
    "Misura l'indebitamento finanziario netto secondo la prassi bancaria.",
    "Come FIN_DEBT.",
    _CIN_VARIANTS,
)
_m(
    "QUASI_EQUITY",
    "Finanziamenti soci assimilati al patrimonio",
    SPU,
    EUR,
    "(1 - SH) * SP.P.D.3",
    "Finanziamenti dei soci (voce D.3) non inclusi nella posizione finanziaria netta secondo "
    "la variante PFN scelta, esposti tra le fonti come mezzi assimilati al patrimonio netto.",
    "Con la variante di default i finanziamenti soci non sono debito finanziario: sono "
    "mostrati accanto al patrimonio netto e, insieme a PFN e patrimonio netto, coprono il "
    "capitale investito netto. Con la variante che li include in PFN vale zero.",
    "Nello schema abbreviato richiede il dettaglio dei debiti.",
    ("pfn",),
)
_m(
    "TRADE_RECEIVABLES",
    "Crediti commerciali",
    SPU,
    EUR,
    "SP.C.II.1",
    "Crediti verso clienti.",
    "Vendite non ancora incassate.",
    "Nello schema abbreviato richiede il dettaglio della voce.",
)
_m(
    "TRADE_PAYABLES",
    "Debiti commerciali",
    SPU,
    EUR,
    "SP.P.D.7",
    "Debiti verso fornitori.",
    "Acquisti non ancora pagati.",
    "Nello schema abbreviato richiede il dettaglio della voce.",
)
_m(
    "OPERATING_PAYABLES",
    "Debiti operativi",
    SPU,
    EUR,
    "SP.P.D.6 + ... + SP.P.D.14 (escluse D.1-D.5) - IG * intragroup_financial_debt",
    "Debiti di natura operativa: acconti, fornitori, titoli di credito, intragruppo, "
    "tributari, previdenziali e altri.",
    "Finanziamento spontaneo generato dalla gestione operativa.",
    "Nello schema abbreviato richiede il dettaglio dei debiti.",
    ("pfn",),
)
_m(
    "CCNO",
    "Capitale circolante netto operativo",
    SPU,
    EUR,
    "SP.C.I + SP.C.II + SP.D - OPERATING_PAYABLES - SP.P.E",
    "Rimanenze, crediti e ratei attivi al netto dei debiti operativi e dei ratei passivi.",
    "Capitale assorbito dal ciclo operativo.",
    "Nello schema abbreviato richiede il dettaglio dei debiti.",
    ("pfn",),
)
_m(
    "CIN",
    "Capitale investito netto",
    SPU,
    EUR,
    "SP.A + SP.B + CCNO + (1 - C3) * SP.C.III - SP.P.B - SP.P.C + LS * lease_debt",
    "Capitale investito nella gestione, al netto delle passività operative; coincide con "
    "patrimonio netto più finanziamenti soci assimilati (QUASI_EQUITY) più PFN.",
    "Misura le risorse che azionisti e finanziatori hanno messo a disposizione.",
    "Come FIN_DEBT e CCNO.",
    _CIN_VARIANTS,
)

# --- §7 Rendiconto finanziario ---------------------------------------------------------
_m(
    "CF_OPERATING",
    "Flusso di cassa della gestione operativa",
    CF,
    EUR,
    "CE.21 + D_AND_A + (CE.D.19 - CE.D.18) + delta(SP.P.B) + delta(SP.P.C) - delta(SP.C.I) "
    "- delta(SP.C.II) - delta(SP.D) + delta(D_NONFIN) + delta(SP.P.E)",
    "Flusso della gestione reddituale ricostruito con il metodo indiretto (OIC 10).",
    "Indica quanta cassa ha generato o assorbito la gestione operativa.",
    _PRIOR,
)
_m(
    "CF_INVESTING",
    "Flusso di cassa dell'attività di investimento",
    CF,
    EUR,
    "- delta(SP.B) - D_AND_A - (CE.D.19 - CE.D.18) - delta(SP.C.III)",
    "Investimenti netti in immobilizzazioni e attività finanziarie, ricostruiti dalle "
    "variazioni patrimoniali.",
    "Indica la cassa impiegata (o liberata) dagli investimenti.",
    _PRIOR,
)
_m(
    "CF_FINANCING",
    "Flusso di cassa dell'attività di finanziamento",
    CF,
    EUR,
    "delta(D_FIN) + (delta(SP.P.A) - CE.21) - delta(SP.A)",
    "Variazione dei debiti finanziari e movimenti di patrimonio netto diversi dal risultato.",
    "Indica la cassa ottenuta da (o restituita a) finanziatori e soci.",
    _PRIOR,
)
_m(
    "CF_NET_CHANGE",
    "Variazione netta delle disponibilità liquide",
    CF,
    EUR,
    "CF_OPERATING + CF_INVESTING + CF_FINANCING",
    "Somma dei flussi delle tre aree.",
    "Variazione della cassa spiegata dal rendiconto.",
    _PRIOR,
)
_m(
    "CF_CASH_RECONCILIATION_DIFF",
    "Differenza di quadratura della cassa",
    CF,
    EUR,
    "delta(SP.C.IV) - CF_NET_CHANGE",
    "Differenza tra la variazione delle disponibilità liquide in bilancio e quella "
    "spiegata dal rendiconto.",
    "Controllo di coerenza: con bilanci quadrati è pari a zero.",
    _PRIOR,
)

# --- §8.1 Redditività ------------------------------------------------------------------
_m(
    "ROE",
    "Redditività del capitale proprio (ROE)",
    RED,
    RATIO,
    "NET_INCOME_ann / avg(EQUITY)",
    "Utile netto rapportato al patrimonio netto medio.",
    "Rendimento per i soci del capitale investito.",
    "Patrimonio netto medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    ("average",),
)
_m(
    "ROI",
    "Redditività del capitale investito (ROI)",
    RED,
    RATIO,
    "EBIT_ann / avg(CIN)",
    "Risultato operativo rapportato al capitale investito netto medio.",
    "Rendimento operativo del capitale investito, indipendente dalle scelte di finanziamento.",
    "CIN medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    _AVG_CIN,
)
_m(
    "ROA",
    "Redditività dell'attivo (ROA)",
    RED,
    RATIO,
    "EBIT_ann / avg(TOTAL_ASSETS)",
    "Risultato operativo rapportato al totale attivo medio.",
    "Rendimento operativo di tutti gli impieghi.",
    "Totale attivo medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    ("average",),
)
_m(
    "ROIC",
    "Rendimento del capitale investito al netto delle imposte (ROIC)",
    RED,
    RATIO,
    "NOPAT_ann / avg(CIN)",
    "NOPAT rapportato al capitale investito netto medio.",
    "Rendimento operativo dopo le imposte, da confrontare con il costo del capitale.",
    "CIN medio positivo e nopat_tax_rate valido; flusso annualizzato se necessario.",
    _AVG_CIN,
)
_m(
    "ROS",
    "Redditività delle vendite (ROS)",
    RED,
    RATIO,
    "EBIT / REVENUE",
    "Risultato operativo per unità di ricavo.",
    "Quanto margine operativo resta per ogni euro venduto.",
    "Ricavi positivi.",
)
_m(
    "EBITDA_MARGIN",
    "EBITDA margin",
    RED,
    RATIO,
    "EBITDA / REVENUE",
    "EBITDA per unità di ricavo.",
    "Marginalità operativa lorda delle vendite.",
    "Ricavi positivi.",
    ("ebitda",),
)
_m(
    "EBIT_MARGIN",
    "EBIT margin",
    RED,
    RATIO,
    "EBIT / REVENUE",
    "Risultato operativo per unità di ricavo.",
    "Marginalità operativa netta delle vendite.",
    "Ricavi positivi.",
)
_m(
    "NET_MARGIN",
    "Margine netto",
    RED,
    RATIO,
    "NET_INCOME / REVENUE",
    "Utile netto per unità di ricavo.",
    "Quanto utile resta per ogni euro venduto.",
    "Ricavi positivi.",
)
_m(
    "ASSET_TURNOVER",
    "Rotazione del capitale investito netto",
    RED,
    MULT,
    "REVENUE_ann / avg(CIN)",
    "Ricavi rapportati al capitale investito netto medio (non al totale attivo).",
    "Quante volte il capitale investito si trasforma in ricavi nell'anno.",
    "CIN medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    _AVG_CIN,
)
_m(
    "CASH_CONVERSION",
    "Conversione dell'EBITDA in cassa",
    RED,
    RATIO,
    "CF_OPERATING / EBITDA",
    "Flusso operativo rapportato all'EBITDA.",
    "Quota del margine operativo lordo che si è tradotta in cassa.",
    "EBITDA positivo; richiede l'esercizio precedente.",
    ("ebitda",),
)

# --- §8.2 Liquidità --------------------------------------------------------------------
_m(
    "CURRENT_RATIO",
    "Indice di disponibilità (current ratio)",
    LIQ,
    MULT,
    "CURRENT_ASSETS / CURRENT_LIABILITIES",
    "Attivo corrente rapportato alle passività correnti.",
    "Capacità di far fronte agli impegni a breve con le attività a breve.",
    "Passività correnti positive.",
)
_m(
    "QUICK_RATIO",
    "Indice di liquidità (quick ratio)",
    LIQ,
    MULT,
    "(LIQ_IMMEDIATE + LIQ_DEFERRED) / CURRENT_LIABILITIES",
    "Liquidità immediate e differite rapportate alle passività correnti.",
    "Capacità di far fronte agli impegni a breve senza vendere il magazzino.",
    "Passività correnti positive.",
)
_m(
    "CASH_RATIO",
    "Indice di liquidità immediata (cash ratio)",
    LIQ,
    MULT,
    "LIQ_IMMEDIATE / CURRENT_LIABILITIES",
    "Disponibilità liquide rapportate alle passività correnti.",
    "Quota degli impegni a breve coperta dalla cassa disponibile.",
    "Passività correnti positive.",
)
_m(
    "DSO",
    "Giorni medi di incasso dai clienti (DSO)",
    LIQ,
    DAYS,
    "TRADE_RECEIVABLES / (REVENUE * (1 + vat_rate)) * DAYS_FACTOR",
    "Crediti verso clienti di fine esercizio rapportati ai ricavi IVA inclusa.",
    "Tempo medio di incasso delle vendite.",
    "Richiede vat_rate tra 0 e 1 e ricavi positivi; usa consistenze di fine esercizio.",
)
_m(
    "DPO",
    "Giorni medi di pagamento ai fornitori (DPO)",
    LIQ,
    DAYS,
    "TRADE_PAYABLES / ((CE.B.6 + CE.B.7 + CE.B.8) * (1 + vat_rate)) * DAYS_FACTOR",
    "Debiti verso fornitori di fine esercizio rapportati agli acquisti IVA inclusa.",
    "Tempo medio di pagamento dei fornitori.",
    "Richiede vat_rate tra 0 e 1 e acquisti positivi; usa consistenze di fine esercizio.",
)
_m(
    "DIO",
    "Giorni medi di giacenza delle rimanenze (DIO)",
    LIQ,
    DAYS,
    "INVENTORIES / (CE.B.6 + CE.B.11) * DAYS_FACTOR",
    "Rimanenze di fine esercizio rapportate ai consumi di materie.",
    "Tempo medio di permanenza del magazzino; indicativo con prodotti finiti rilevanti.",
    "Consumi positivi.",
)
_m(
    "CASH_CONVERSION_CYCLE",
    "Ciclo di conversione della cassa",
    LIQ,
    DAYS,
    "DSO + DIO - DPO",
    "Giorni che intercorrono tra il pagamento dei fornitori e l'incasso dai clienti.",
    "Durata del fabbisogno finanziario generato dal ciclo operativo.",
    "Richiede DSO, DIO e DPO.",
)
_m(
    "CASH_RUNWAY",
    "Autonomia di cassa",
    LIQ,
    MONTHS,
    "LIQ_IMMEDIATE / MONTHLY_BURN; MONTHLY_BURN = -(CF_OPERATING + CF_INVESTING) / "
    "(period_days * 12 / 365)",
    "Mesi di copertura della liquidità al ritmo di assorbimento di cassa storico.",
    "Per quanti mesi la cassa basta se il consumo resta quello del periodo.",
    "Definita solo se le disponibilità liquide sono positive e i flussi operativi e di "
    "investimento sono negativi; richiede l'esercizio precedente.",
    ("runway",),
)

# --- §8.3 Solidità ---------------------------------------------------------------------
_m(
    "LEVERAGE",
    "Leva finanziaria",
    SOL,
    MULT,
    "TOTAL_ASSETS / EQUITY",
    "Totale attivo rapportato al patrimonio netto.",
    "Quante volte gli impieghi superano i mezzi propri.",
    "Patrimonio netto positivo.",
)
_m(
    "DEBT_EQUITY",
    "Rapporto debiti finanziari / patrimonio netto",
    SOL,
    MULT,
    "FIN_DEBT / EQUITY",
    "Debiti finanziari rapportati al patrimonio netto.",
    "Peso del debito oneroso rispetto ai mezzi propri.",
    "Patrimonio netto positivo.",
    ("pfn",),
)
_m(
    "DEBT_ASSETS",
    "Rapporto debiti finanziari / totale attivo",
    SOL,
    RATIO,
    "FIN_DEBT / TOTAL_ASSETS",
    "Debiti finanziari rapportati al totale attivo.",
    "Quota degli impieghi finanziata con debito oneroso.",
    "Totale attivo positivo.",
    ("pfn",),
)
_m(
    "EQUITY_RATIO",
    "Indice di autonomia finanziaria",
    SOL,
    RATIO,
    "EQUITY / TOTAL_ASSETS",
    "Patrimonio netto rapportato al totale attivo.",
    "Quota degli impieghi finanziata con mezzi propri.",
    "Totale attivo positivo; avviso se il patrimonio netto è negativo.",
)
_m(
    "PFN_EBITDA",
    "PFN / EBITDA",
    SOL,
    MULT,
    "PFN / EBITDA_ann",
    "Posizione finanziaria netta rapportata all'EBITDA (annualizzato se l'esercizio non è "
    "di 12 mesi).",
    "Anni di margine operativo lordo necessari a ripagare il debito netto.",
    "EBITDA diverso da zero; con EBITDA negativo il valore non è interpretabile; EBITDA "
    "annualizzato se l'esercizio non è di 12 mesi.",
    ("pfn", "c3", "ebitda"),
)
_m(
    "PFN_EQUITY",
    "PFN / patrimonio netto",
    SOL,
    MULT,
    "PFN / EQUITY",
    "Posizione finanziaria netta rapportata al patrimonio netto.",
    "Indebitamento netto per euro di mezzi propri.",
    "Patrimonio netto positivo.",
    _CIN_VARIANTS,
)
_m(
    "ICR",
    "Copertura degli oneri finanziari (ICR)",
    SOL,
    MULT,
    "EBIT / INTEREST_EXPENSE",
    "Risultato operativo rapportato agli oneri finanziari.",
    "Quante volte il risultato operativo copre gli interessi.",
    "Oneri finanziari positivi.",
)
_m(
    "EBITDA_INTEREST_COVER",
    "Copertura degli oneri finanziari con l'EBITDA",
    SOL,
    MULT,
    "EBITDA / INTEREST_EXPENSE",
    "EBITDA rapportato agli oneri finanziari.",
    "Quante volte il margine operativo lordo copre gli interessi.",
    "Oneri finanziari positivi.",
    ("ebitda",),
)
_m(
    "FIXED_ASSET_COVERAGE",
    "Indice di copertura delle immobilizzazioni",
    SOL,
    MULT,
    "(EQUITY + NONCURRENT_LIABILITIES) / NET_FIXED_ASSETS",
    "Fonti permanenti rapportate all'attivo immobilizzato.",
    "Se superiore a 1, gli impieghi durevoli sono finanziati con fonti durevoli.",
    "Attivo immobilizzato positivo.",
)
_m(
    "DSCR",
    "Indice di copertura del servizio del debito (DSCR)",
    SOL,
    MULT,
    "dscr_historical: (CF_OPERATING + CF_INVESTING) / servizio del debito; "
    "dscr_bank_simplified: (EBITDA - CE.20 - delta(CCNO) - maintenance_capex) / servizio "
    "del debito; servizio del debito = quota capitale + interessi",
    "Flussi del periodo rapportati al servizio del debito del periodo.",
    "Un valore inferiore a 1 indica flussi del periodo insufficienti al servizio del debito "
    "del periodo; non è un giudizio di insolvenza.",
    "Richiede il servizio del debito; la variante previsionale non è disponibile in fs-1.1.0.",
    ("dscr", "ebitda", "pfn"),
)

# --- §8.4 Efficienza -------------------------------------------------------------------
_m(
    "WORKING_CAPITAL_TURNOVER",
    "Rotazione del capitale circolante operativo",
    EFF,
    MULT,
    "REVENUE_ann / avg(CCNO)",
    "Ricavi rapportati al capitale circolante netto operativo medio.",
    "Quante volte il circolante operativo si rinnova nell'anno.",
    "CCNO medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    ("average", "pfn"),
)
_m(
    "VALUE_ADDED_PER_PERSONNEL_COST",
    "Valore aggiunto per euro di costo del personale",
    EFF,
    MULT,
    "VALUE_ADDED / CE.B.9",
    "Valore aggiunto rapportato al costo del personale.",
    "Produttività del lavoro in termini di valore creato.",
    "Costo del personale positivo.",
)

# --- §8.5 Valore -----------------------------------------------------------------------
_m(
    "COST_OF_EQUITY",
    "Costo del capitale proprio",
    VAL,
    RATIO,
    "cost_of_equity (user_input) oppure risk_free + beta * market_risk_premium "
    "+ additional_premium (capm)",
    "Rendimento richiesto dai soci, dichiarato dall'utente o stimato con il CAPM dai "
    "parametri dichiarati.",
    "Parametro dell'utente: il motore non stima il costo del capitale.",
    "Richiede cost_of_equity o i parametri CAPM.",
    ("cost_of_equity",),
)
_m(
    "WACC",
    "Costo medio ponderato del capitale (WACC)",
    VAL,
    RATIO,
    "wE * COST_OF_EQUITY + wD * cost_of_debt * (1 - wacc_tax_rate); "
    "book: wD = FIN_DEBT / (FIN_DEBT + EQUITY); target: wD = target_debt_weight; wE = 1 - wD",
    "Media ponderata del costo del capitale proprio e del costo del debito al netto delle imposte.",
    "Rendimento minimo che il capitale investito deve produrre.",
    "Richiede cost_of_debt e wacc_tax_rate; con pesi contabili patrimonio netto positivo.",
    ("wacc_weights", "cost_of_equity", "pfn"),
)
_m(
    "ROIC_WACC_SPREAD",
    "Differenziale ROIC - WACC",
    VAL,
    RATIO,
    "ROIC - WACC",
    "Differenza tra rendimento del capitale investito e costo del capitale.",
    "Se positivo, la gestione crea valore rispetto al costo del capitale.",
    "Richiede ROIC e WACC; avviso di annualizzazione se il ROIC è annualizzato.",
    _VALUE_VARIANTS,
)
_m(
    "EVA",
    "Valore economico aggiunto (EVA)",
    VAL,
    EUR,
    "NOPAT_ann - WACC * avg(CIN)",
    "NOPAT al netto della remunerazione del capitale investito al WACC.",
    "Valore creato (o distrutto) nell'anno oltre il costo del capitale.",
    "CIN medio positivo; flusso annualizzato se l'esercizio non è di 12 mesi.",
    _VALUE_VARIANTS,
)
_m(
    "FCFF",
    "Flusso di cassa disponibile per l'impresa (FCFF)",
    VAL,
    EUR,
    "NOPAT - delta(CIN)",
    "NOPAT al netto dell'incremento del capitale investito netto.",
    "Cassa generata per tutti i finanziatori; include gli effetti di rivalutazioni.",
    _PRIOR,
    _CIN_VARIANTS,
)
_m(
    "FCFE",
    "Flusso di cassa disponibile per i soci (FCFE)",
    VAL,
    EUR,
    "FCFF - INTEREST_EXPENSE * (1 - nopat_tax_rate) + delta(FIN_DEBT)",
    "FCFF al netto degli interessi dopo le imposte e della variazione del debito finanziario.",
    "Cassa disponibile per i soci dopo il servizio del debito.",
    _PRIOR,
    _CIN_VARIANTS,
)

REGISTRY: Final = MappingProxyType({d.metric_id: d for d in _defs})
if len(REGISTRY) != len(_defs):  # pragma: no cover - guards against duplicate ids
    raise ValueError("duplicate metric id in registry")


def canonical_json() -> bytes:
    payload = {metric_id: d.as_dict() for metric_id, d in REGISTRY.items()}
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


FORMULA_SET_DIGEST: Final = hashlib.sha256(canonical_json()).hexdigest()
