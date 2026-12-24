# EXPLAIN and plan output

Snowflake's grammar is:

```sql
EXPLAIN [ USING { TABULAR | JSON | TEXT } ] <statement>
```

**`TABULAR` is the default.** A bare `EXPLAIN` returns the structured plan, and
so does `USING TABULAR` — the two are interchangeable. `USING TEXT` and
`USING JSON` each return a single `content` column instead. TEXT is *not* the
default, so a TEXT request always carries its `USING TEXT` clause; the dialect
renders that spelling rather than a bare `EXPLAIN` the server would answer with
a tabular plan.

The dialect advertises `supports_explain()` and `supports_explain_plan()` (both
`True`), and the backend now implements what they claim: `SnowflakeBackend`
satisfies `SyncExplainBackendProtocol` and `AsyncSnowflakeBackend` satisfies
`AsyncExplainBackendProtocol`.

## The two result shapes

### TABULAR — the default

One row per plan step, with ten documented columns:

| Column | Meaning |
|--------|---------|
| `step` | Plan step number. |
| `id` | The step's identifier in the plan. |
| `parentOperators` | Identifiers of the steps that consume this step's output. |
| `operation` | The operator (`TableScan`, `Filter`, `Join`, …). |
| `objects` | The database object the step touches, when it touches one. |
| `alias` | The alias the statement used for that object. |
| `expressions` | The expressions the step evaluates. |
| `partitionsTotal` | Micro-partitions the object holds. |
| `partitionsAssigned` | Micro-partitions the step had to read. |
| `bytesAssigned` | Bytes those partitions hold. |

### TEXT and JSON — one `content` cell

Both formats answer with a single `content` column: the plan as text for
`USING TEXT`, and the plan as a JSON document for `USING JSON`. The document is
kept verbatim.

## The typed result

`SnowflakeExplainResult` extends core's `BaseExplainResult` and carries typed
rows, so you never read a driver dictionary by hand:

```python
from rhosocial.activerecord.backend.expression.statements import (
    ExplainFormat,
    ExplainOptions,
)

# A bare EXPLAIN is the default TABULAR plan.
result = backend.explain(query)
result.is_tabular                     # True
result.format                         # SnowflakeExplainFormat.TABULAR
row = result.rows[0]
row.operation, row.partitions_total, row.partitions_assigned, row.bytes_assigned

# TEXT and JSON return one content cell.
text = backend.explain(query, ExplainOptions(format=ExplainFormat.TEXT))
text.format                           # SnowflakeExplainFormat.TEXT
text.content                          # the text plan
```

The types live in `rhosocial.activerecord.backend.impl.snowflake.explain`:

- `SnowflakeExplainResult` — `rows`, `format`, `is_tabular`, `content`, plus
  the `raw_rows` / `sql` / `duration` every explain result keeps;
- `SnowflakeExplainRow` — the ten TABULAR columns and `content`, all optional
  because a row carries one shape or the other;
- `SnowflakeExplainFormat` — `TABULAR` / `TEXT` / `JSON`, read back from the
  statement that ran.

The async backend offers the same call with the same name; `explain()` awaits
its own `fetch_all()`. Neither track delegates to the other.

Column spellings the parser accepts
: The documented spelling (`parentOperators`, `partitionsAssigned`,
  `bytesAssigned`), the lower-cased spelling this backend's result pipeline
  produces (`parentoperators`, `partitionsassigned`), and the model's own field
  names (`parent_operators`, …). Any other column is refused: an unknown key
  means the column map is stale, not that the value is optional. A row whose
  shape contradicts the format the statement named is refused too — a
  `content` row in a TABULAR result, or plan columns in a TEXT/JSON result.

## Why index usage does not apply

Snowflake has **no secondary indexes, no B-tree, no covering index and no
second lookup into a row store** to fetch the remaining columns. Table data
lives in columnar micro-partitions that the optimizer prunes by metadata, and
`CLUSTER BY` can co-locate values within them. There is no index catalogue to
read either: introspection reports primary-key and unique constraints as
`IndexInfo` with `IndexType.UNKNOWN`, which is the accurate answer for an object
that exists as a constraint, not as an index.

So no `analyze_index_usage()` is implemented on the result, and neither are
`is_full_scan`, `is_index_used` or `is_covering_index`. Every `IndexUsage`
member would be a fabricated verdict rather than a reading of the plan. Asking
for one is a capability error, not a Snowflake feature you can turn on.

## Pruning facts are exposed as fields

What the plan does say about physical access is a fact, not a verdict. Every
TABULAR scan row carries `partitions_total`, `partitions_assigned` and
`bytes_assigned` as plain fields:

```python
for row in result.rows:
    if row.operation == "TableScan":
        print(row.objects, row.partitions_assigned, "/", row.partitions_total)
```

No aggregate is computed: a join plan repeats the counters a scan row shares
with the plan steps above it, so summing them would count the same work more
than once. Read the scan rows.

## Capabilities and refusals

| Probe | Answer | Why |
|-------|--------|-----|
| `supports_explain` / `supports_explain_plan` | `True` | `EXPLAIN` exists and returns rows. |
| `supports_explain_format_text` / `…json` | `True` | `USING TEXT` / `USING JSON` are in the grammar. |
| `supports_explain_analyze` | `False` | No `EXPLAIN ANALYZE`; EXPLAIN never executes the statement. |
| `supports_explain_verbose`, `…costs`, `…buffers`, `…timing`, `…settings`, `…wal` | `False` | No such tails in the grammar. |
| `supports_explain_format_xml` / `…yaml` / `…tree` / `…traditional` | `False` | No such formats. |

Refusals are named rather than dropped: asking for an option or format
Snowflake does not have raises `UnsupportedFeatureError` with the requested
spelling in the message. The default TABULAR shape has no `supports_*` probe of
its own, because core's `ExplainFormat` vocabulary has no member for it — a
caller asking for nothing gets it.

## From the CLI

The shared `explain` command renders the dialect's SQL and executes it:

```powershell
# The default TABULAR plan.
rhosocial-activerecord-snowflake explain --account myaccount "SELECT * FROM users"

# The single content cell, as text.
rhosocial-activerecord-snowflake explain --plan-format text "SELECT * FROM users"

# Show the SQL without contacting the account.
rhosocial-activerecord-snowflake explain --dry-run "SELECT * FROM users"
```

`--dry-run` prints `EXPLAIN …` for the default and `EXPLAIN USING TEXT …` /
`EXPLAIN USING JSON …` when a plan format is named.

## Testing this surface

The parser is covered offline: documented and pipeline-spelled TABULAR rows,
TEXT and JSON content rows, empty plans, mismatched shapes and unknown columns.
The protocol conformance — `isinstance(backend, SyncExplainBackendProtocol)` /
`AsyncExplainBackendProtocol` — is offline as well, with `fetch_all()` replaced
on the instance. The live path (one real `EXPLAIN` against an account) must be
covered by CI: the local fakesnow (DuckDB) emulator cannot parse `EXPLAIN` at all.

## Next steps

- [Capability boundaries & fail-fast](../introduction/capability_boundaries.md)
- [Database introspection](../introspection/README.md)
