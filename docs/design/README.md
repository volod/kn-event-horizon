# Design

The [product specification](spec.md) is the living source of truth for product behavior. It includes
the capability registry, the evaluation contract for each capability, explicit boundaries, and the
process for adding capabilities discovered during implementation.

Domain detail lives in the [space](domains/space.md), [GDELT](domains/gdelt.md),
[microelectronics](domains/microelectronics.md), [AI and robotics](domains/roboai.md), and
[distributed edge](domains/distedge.md) design pages. The
[space portfolio data structures](domains/space-portfolio.md) and the
[mission engineering vocabulary](domains/space-engineering.md) extend the space page, and
[current space technology](domains/space-technology.md) separates structure from current facts. The
seed proposals that those pages reference are described in
[domains/README.md](../../domains/README.md). The
[technology topics to follow](domains/topic-watches.md) map recurring questions to the tags, sources
and watch lists of these domains.

Counterpart-system detail lives in the [InvenTree exchange](integrations/inventree.md) and
[book-ocr](integrations/book-ocr.md) design pages. The
[human verification design](human-verification.md) defines the planned shared optional timestamp,
reviewer, content-version and replay model across application data. The
[identifier design](identifiers.md) applies the kn-ontology identifier specification to KN's keys,
storage, lake files, journals and migration.

The [topic investigation method](topic-investigations.md) connects catalog entries to focused
investigations, starting with [SATCOM](domains/space.md#satcom-investigations). The
[constraint discovery method](constraint-discovery.md) tracks mechanisms, opportunity gaps
and scored forecasts across domains. The [object dossier method](object-dossiers.md) renders
the same facts for every watched object of an entity class.

The registry identifies specification owners. The [forward plan](../impl/plan.md) orders
delivery groups, their audits and downstream consumers.
`make lint-spec-plan` checks their agreement.

Current behavior is indexed by [current implementation](../impl/current.md).
