# Security review indipendente: correzioni dei rilievi della review M3 di chiusura

- **Data:** 2026-12-08
- **Revisore:** agente distinto dall'autore delle correzioni (CLAUDE.md §4bis), checklist SECURITY §10
- **Oggetto:** working tree con le correzioni di `docs/security-reviews/M3-closing-2026-12-08.md`:
  - migrazione `0009_job_lease.py`;
  - `worker.py` (`serve` con attesa crescente);
  - tetto delle organizzazioni in `api/routes/tenants.py`;
  - campi degli eventi `security.parser_failure`;
  - audit `document.reopen`, `status` e `review_token`;
  - frontend: pagina delle analisi, palette, shell, evidenza dopo `review_changed`;
  - CI con worker ed E2E-01b.
- **Metodo:** lettura del diff e dei file di confronto. Il revisore non ha eseguito test né modificato file.

## Rilievi

Nessun rilievo critico, alto o medio.

| ID | Severità | Dove | Problema | Esito |
|---|---|---|---|---|
| S-01 | Bassa | `worker.py` | L'esponente dell'attesa crescente non ha tetto: dopo circa 17 ore di DB irraggiungibile `2**1024` va in overflow e il worker termina. | **Corretto**: `2 ** min(failures, 6)`; test con 2 000 errori consecutivi. |
| S-02 | Bassa | `0009`, `queue.py`, `documents.py`, `db.py` | Il lease non ha fencing: la chiusura del job non verifica `locked_by`, le transazioni del worker non hanno `lock_timeout` e non c'è heartbeat. Un job appeso può bloccare più worker. Le invarianti del documento restano preservate: lock sulla riga ed elaborazione solo da `uploaded`. | **Registrato** in TD-12, con piano: prima di più worker. |
| S-03 | Bassa | `0009`, `worker.py` | La fine per `LeaseExpired` non produce un evento di sicurezza attribuibile, ed è il segnale di un file che fa terminare il worker. | **Registrato** in TD-12, con piano: allarme sui job `LeaseExpired`. |
| S-04 | Info | `tenants.py` | Il tetto conta solo le membership `owner` attive e vale per identità IdP: più account lo aggirano, e una futura sospensione libererebbe posti. Oggi non è aggirabile via API. Con richieste concorrenti la serializzazione è corretta. | **Registrato** in TD-04. |
| S-05 | Info | `tenants.py`, `audit/service.py` | Collisione teorica delle chiavi dell'advisory lock a 64 bit. | Nessuna azione. |
| S-06 | Info | `M3_PROPOSAL.md`, `CHANGELOG.md` | L'ID D-M3-4 era già usato; la decisione pendente non era in `RIPRESA.md`. | **Corretto**: D-M3-5, registrata in `RIPRESA.md`. |
| S-07 | Info | `ingestion/review.py` | Un `source_ref` del parser con chiave `document_id` sovrascriverebbe l'id del server. Oggi non è sfruttabile. | **Corretto**: le chiavi del server sono applicate per ultime. |
| S-08 | Info | `documents/[documentId]/page.tsx` | L'insieme delle correzioni viste non si azzerava: anche le correzioni successive dell'utente risultavano «nuove». | **Corretto**: azzerato dopo una correzione propria e dopo la conferma. |
| S-09 | Info | `worker.py` | SIGTERM durante un'attesa di 60 s: l'arresto può tardare fino a 60 s. | **Registrato** in TD-12. |

## Verifiche con esito positivo

**`forge_claim_job` (0009).**
- `SECURITY DEFINER` con `search_path` fissato.
- Proprietario `forge_definer`.
- `EXECUTE` solo a `forge_worker`.
- Il downgrade ripristina la funzione con gli stessi grant.
- Funzione VOLATILE: la seconda istruzione vede i job già chiusi dalla prima.
- `SKIP LOCKED` sul candidato.
- Entrambi gli UPDATE sono filtrati sui tipi serviti.

**Log.** Solo campi di `ALLOWED_EXTRA`; dell'eccezione si registrano il tipo e lo stack, mai il messaggio.

**Audit, nessun dato C4.**
- `document.reopen` contiene `{entity_id, code, status}`.
- `review_token` è il SHA-256 calcolato dal server, validato `^[0-9a-f]{64}$`.

**Frontend.**
- Nessun sink XSS e nessun open redirect: link solo verso percorsi relativi.
- I testi derivati dai file sono resi come testo.
- Nessun calcolo finanziario: arrotondamento su stringhe con BigInt; il confronto di date ISO serve solo al menu.
- `localStorage` contiene solo il tema.

**CI.**
- `permissions: contents: read`.
- Password effimere.
- Storage in `RUNNER_TEMP`.
- Fixture sintetica già nel repository.

## Stato dei rilievi della review M3 di chiusura

| Rilievo | Stato |
|---|---|
| F-01 | **Mitigato**: tetto di 10 organizzazioni per utente. Il resto è in TD-04. |
| F-02 | **Risolto**. Residui S-02 e S-03 in TD-12. |
| F-03, F-04 | **Registrati** in TD-13, bloccanti per i dati reali. |
| F-05 | **Risolto**, con test. |
| F-06 | **Risolto** (a, b, c), con test. |
| F-07 | **Registrato**: `M3_PROPOSAL` §6 e D-M3-5. |
| F-08 | **Registrato** in TD-04. |
| F-09 | (a) **Registrato** come prerequisito della beta. (b) **Risolto**. |

## Checklist SECURITY §10

| Voce | Esito |
|---|---|
| `tenant_id` dal contesto autenticato | ok |
| RLS e isolamento | non applicabile (nessuna tabella nuova) |
| Authz | ok |
| Nessun dato C4 in log ed errori | ok |
| Input e limiti | ok (S-04 registrato) |
| Segreti | ok |
| LLM, tool AI, motore | non applicabile |
| Contenuti dei documenti come dati | ok |
| Nuove dipendenze | nessuna |
| Audit | ok (S-03 registrato) |

## Verdetto

**Approvabile con correzioni.** S-01 e S-06, richiesti prima del commit, sono corretti. **M3 si può chiudere.**

Restano bloccanti per i dati reali o per un deployment con più clienti, come registrato: D-M3-3, TD-13, TD-04, TD-09, TD-11, TD-12 e la CSP.
