# Exchange ledger contract

The readable source is `ledger.odcs.json`. `kn.interchange.ledger.document.render()` writes it, and
the registered copy is
[`resources/interchange/1.0.0.json`](../../../src/kn/contracts/resources/interchange/1.0.0.json).
`make contract-compile` refreshes its reviewed SQLAlchemy, DDL, dbt and engine artifacts under
[`generated/contracts/kn.core.interchange/`](../../../generated/contracts/kn.core.interchange/).
The storage contract keeps the development baseline at `1.0.0`.

This contract projects bindings, ownership, comparison versions, plans, approvals, conflicts and
receipts in schema `interchange`. It is not the wire contract `kn.interchange`. See the
[exchange ledger](../../../docs/impl/current/data-interchange.md#exchange-ledger).
