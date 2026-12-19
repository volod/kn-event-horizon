# Design

The [product specification](spec.md) is the living source of truth for product behavior. It includes
the capability registry, the evaluation contract for each capability, explicit boundaries, and the
process for adding capabilities discovered during implementation.

Domain detail lives in the [space](domains/space.md), [GDELT](domains/gdelt.md),
[microelectronics](domains/microelectronics.md), [AI and robotics](domains/roboai.md), and
[distributed edge](domains/distedge.md) design pages. The seed proposals that those pages
reference are described in [domains/README.md](../../domains/README.md). Counterpart-system detail
lives in the [InvenTree exchange](integrations/inventree.md) and
[book-ocr](integrations/book-ocr.md) design pages.
The [human verification design](human-verification.md) defines the planned shared optional
timestamp, reviewer, content-version and replay model across application data.

The [topic mission method](topic-missions.md) connects catalog entries to focused investigations,
starting with [SATCOM](domains/space.md#satcom-investigations).

The registry identifies specification owners. The [forward plan](../impl/plan.md) orders
delivery groups, their audits and downstream consumers.
`make lint-spec-plan` checks their agreement.

Current behavior is indexed by [current implementation](../impl/current.md).
