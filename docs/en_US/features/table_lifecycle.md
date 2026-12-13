# CREATE TABLE / DROP TABLE suggestion plans

`suggest_create_table` and `suggest_drop_table` answer an ordered plan, not only a flat
statement list. Every step names the role it plays (`TableStepRole`), and the answer
carries the failure policy and any advisory beside it. The plan is a value: the same
answer comes back whether or not an account is reachable, because it is the backend's
decision, not something read from a server.

## Reading an answer

| Field | Meaning |
|---|---|
| `status` / `state` | `satisfied` + `absorbed` for CREATE, `satisfied` + `valued` for DROP; `refused` + `absent` when the request cannot be answered |
| `steps` / `step_roles` | The execution order. A step's `statement` is the rendered expression when the plan knows it, or `None` when the consumer materialises it |
| `inline` | The declaration fits one statement; with a plan, the stronger claim that the plan is exactly one `TABLE` step |
| `transactional_ddl` | Whether DDL joins the surrounding transaction |
| `failure_policy` | `ATOMIC`, `STOP_AND_REPORT` or `SINGLE_STATEMENT` |
| `advisories` | Non-blocking warnings; an advisory never turns a valued answer into a refusal |
| `alternatives` / `reason` | What else to try when an answer is refused |
| `property_reports` | One report per requested property: honoured, or refused with a reason |

The step vocabulary is closed: `generated_key_object`, `table`, `partition_child`,
`index`, `comment`, `constraint`, `dependent_constraint` and `sequence`. `statement=None`
means the role is planned but the statement belongs to the consumer -- the CREATE TABLE
statement itself is always the consumer's.

## What Snowflake answers

- **DDL autocommits.** `transactional_ddl` is `False`, so a multi-step chain is
  `STOP_AND_REPORT` with all three advisories (`non_transactional_chain`,
  `external_interference`, `no_success_guarantee`). The chain is still returned in full
  and is still executable; the advisory says only that it cannot be rolled back. A
  one-statement answer is `SINGLE_STATEMENT` and carries no advisory.
- **No partition child step.** Standard tables have no declarative partitioning, and
  `CLUSTER BY` clusters micro-partitions rather than creating addressable partitions. A
  requested `partition` property is reported refused with that reason, and the plan is
  unchanged.
- **No index step.** Standard tables have no secondary indexes; an index shape is
  reported refused when requested and never becomes a step.
- **Comments are inline.** The table comment travels on the table statement, so no
  `COMMENT` step is planned.
- **Generated key.** The stock answer is `IDENTITY`, which needs no object before the
  table. A sequence-backed answer that names its sequence adds one `generated_key_object`
  step *before* the table.
- **Foreign keys travel with the table.** `defers_foreign_keys` is `False`, so no
  trailing `CONSTRAINT` step is planned.

## DROP is the reverse

The order is: dependent constraints first, then the table, then sequences that outlive
it.

- An inbound foreign key becomes a `dependent_constraint` step, materialised as
  `ALTER TABLE ... DROP CONSTRAINT ...` because Snowflake supports dropping constraints.
- A sequence the caller reports as owned by the table is reported `kept`: Snowflake never
  drops a sequence together with its table. It needs its own `DROP SEQUENCE`.
- A sequence owned elsewhere is reported `external_owner` and gets an explicit
  `sequence` step after the table.

`sequence_dispositions` carries that answer per name; it is the engine's answer, never
the model's.

## A refusal

A request without an expression `Table` reference is refused rather than guessed at:

```python
from rhosocial.activerecord.backend.suggestion import CreateTableRequest, CreateTableProperty

answer = dialect.suggest_create_table(CreateTableRequest(requested=(CreateTableProperty.TABLE,)))
answer.status.value  # "refused"
answer.state.value   # "absent"
answer.property_reports[0].reason  # "CREATE TABLE needs an expression Table reference"
```

## Runnable walkthrough

`src/rhosocial/activerecord/backend/impl/snowflake/examples/partition_maintenance_regression.py`
prints every field above for one CREATE and one DROP, including the named-sequence
prelude, the sequence dispositions and the partition refusal. It needs no account:

```bash
python -m rhosocial.activerecord.backend.impl.snowflake.examples.partition_maintenance_regression
```

The CLI companion `partition_cli_regression.ps1` prints the equivalent `partition
plan/apply` commands; this backend's CLI does not register the shared `partition` group,
so the script annotates that rather than pretending to run it.
