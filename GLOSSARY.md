# Indoor Plant Care

A grower records care for independently watered pots.

## Language

**Pot**:
A unit watered independently. Several plants can share a pot. Two pots can share a name.

**Care event**:
One action on one **Pot** at the time it happened. A single event can affect several care dates.

**Care operation**:
One submission of care, with one **Care event** for each affected **Pot**.

**Undo**:
Reversal of a **Care operation**. Its events cease to count toward care history. The operation remains traceable and no **Recovery window** begins.

**Batch action**:
One submission affecting several pots. Each **Pot** retains its own **Care event**.

**Product**:
A registered fertilizer or supplement. See [selection and backdating](docs/PRD.md#v01-decisions-after-review).

**Product role**:
The purpose of a **Product** in care, either primary fertilizer or supplement.

**Physical form**:
The material form of a **Product**, such as liquid, soluble powder or granules. A liquid and a powder can share a **Product role**. The same brand and name in another form is another **Product**, not a **Formulation version**.
_Avoid_: Slow-release (how nutrients are released, not a form)

**Formulation version**:
A particular composition of a **Product** encountered by the grower. Another bottle of the same formula belongs to the same version.

**Watering day**:
A local calendar day on which a **Pot** received water in its growing medium. Multiple applications count as one day for interval estimates.

**Feed**:
An application of primary fertilizer. A feed delivered in water also counts as watering.
_Avoid_: Using feed for every dissolved product

**Supplement**:
A **Product** used separately from primary fertilizer. Applying silica in water to the medium counts as watering and supplement use, leaving the last **Feed** unchanged.
_Avoid_: Additive (legacy product category)

**Label extraction**:
A transcription of what can be read from a product label, including uncertain values and omitted directions.

**Label draft**:
An unsaved interpretation of a **Label extraction** for the grower to review before registering a **Product**.

**Draft problem**:
A missing or invalid detail that prevents a **Label draft** from being ready for confirmation.

**Label direction**:
A manufacturer's instruction for a specific application of a **Formulation version**, including dilution and frequency when known.

**Label dose**:
A manufacturer's recommendation for a given use and water volume.

**Personal dose**:
One of several named, reusable doses for a **Formulation version**, independent of label directions.

**Actual dose**:
The amount used on a particular occasion, with units and dilution where applicable.

**Learning period**:
The period before four distinct watering days in the current cycle. The grower may independently mark a pot for observation.

**Growing medium**:
The cultivation method and mix used for a pot during a period of its history.

**Propagation batch**:
Cuttings managed together from one or more source pots.

**Default dose**:
The **Personal dose** chosen by the grower for preselection on a particular **Formulation version**.

**Effective care event**:
A **Care event** that still counts toward the history of a **Pot**, using its latest valid correction.

**Archived formulation**:
A **Formulation version** retired from daily selection but available for explicit historical entry.

**Recovery window**:
The 30 days following deletion during which the grower may restore a **Care event**.
