# Capability boundaries & fail-fast

This backend declares what Snowflake can do through `supports_*` capability
probes on the dialect. A probe answering `True` means a formatter will render a
native Snowflake clause; a probe answering `False` means the request is
**refused with `UnsupportedFeatureError` rather than silently emulated**.

> 💡 *AI prompt: "What happens when I call a formatter for a feature whose `supports_*` probe is False? Why is refusal better than emulation here?"*

## Answered true

Among the features this backend explicitly answers `True` are:

- CTEs, including recursive CTEs (but not `MATERIALIZED` hints — see below);
- window functions, `QUALIFY`, `LATERAL` joins, `GROUPING SETS` / `ROLLUP` /
  `CUBE`, advanced aggregation;
- `MERGE` and upsert (see [MERGE & upsert](../features/merge.md));
- views (`CREATE OR REPLACE`, `IF [NOT] EXISTS`);
- constraints, sequences, identity columns, `INSERT OVERWRITE`;
- introspection and JSON operations via `VARIANT` / `GET_PATH`
  (see [VARIANT & ARRAY](../features/semi_structured.md)).

## Answered false — refused, not faked

A `False` probe is a decision, not an omission. Representative examples:

| Probe | Why it is `False` here |
|-------|------------------------|
| `supports_materialized_cte()` | Snowflake's `WITH` grammar has no `MATERIALIZED` / `NOT MATERIALIZED` hint — materialisation is the optimizer's choice. |
| `supports_auto_increment_column()` | Core's two-word `AUTO_INCREMENT` marker has no Snowflake spelling; use the parameterised `IDENTITY(seed, step)` column property instead. |
| `supports_identity_generation_always()` | Snowflake's `IDENTITY` permits manual values (effectively `BY DEFAULT`); there is no `GENERATED ALWAYS` form. |
| `supports_sequence_minvalue()` / `maxvalue()` / `cycle()` / `cache()` | Snowflake's own `SEQUENCES` view reports these as "Not applicable". |
| `supports_alter_sequence_start()` | `ALTER SEQUENCE` cannot change the initial value after creation. |
| `supports_drop_table_cascade()` | No standard `CASCADE` on `DROP TABLE`. |
| `supports_alter_column_properties()` | No independent `ALTER COLUMN SET DEFAULT` clause. |
| `supports_alter_table_index_actions()` | No traditional indexes to create/drop. |
| `format_json_arrow_expression()` (ARROW mode) | Snowflake has no `->` / `->>` operators; use `JSONPathMode.FUNCTION` / `GET_PATH`. |

The pattern is consistent: when an engine has no spelling for a clause, emitting
it anyway would produce a syntax error — or worse, a statement that succeeds
with different semantics. Refusing with a suggestion is the useful outcome.

## Probes are not grants, and `False` is not an empty answer

Two distinctions matter when reading a probe:

1. **`False` vs. an empty result.** A `False` says the question cannot be asked
   of this engine. An empty list says it was asked and nothing was found. An
   operator reading "no unused indexes" for an engine that keeps no such
   counter would be reading a report nobody produced.
2. **Capability vs. privilege.** Probes describe the server, not this account's
   grants. A `True` introspection probe means the server can answer; if the
   connected role may not read the view, the engine's error arrives at
   execution. See [Database introspection](../introspection/README.md).

Most probes are constants on the dialect. The `RETURNING` probes are constants
too, and they answer `False`: Snowflake has no DML-level `RETURNING`, whatever
the connector version, and `LAST_QUERY_ID`/`RESULT_SCAN` reports only an INSERT's
row count rather than the inserted row. All introspection probes are constants,
so no introspection family is gated on a server version. What gates an
introspection answer is a privilege or an account limit, not a version floor.

## Write read-back

Snowflake can declare an `IDENTITY` column, but it has no DML-level `RETURNING`;
`LAST_QUERY_ID()` plus `RESULT_SCAN` exposes only the inserted row count, not the
row. The dialect's `suggest_dml_returning` therefore answers with a follow-up
read for INSERT and UPDATE, and with nothing for DELETE:

- **INSERT** reads *after* the write and yields `FOLLOW_UP` when the caller
  holds a key the read can name: a caller-supplied key (`PRIMARY_KEY`) or, failing
  that, a natural key (`NATURAL_KEY`). An INSERT whose only key is
  database-generated answers `NONE`: the row is writable, but its identity
  cannot be recovered.
- **UPDATE** always answers `FOLLOW_UP`, reading *after* the write by the
  caller-supplied key (`PRIMARY_KEY`) when there is one, otherwise by the write
  predicate (`WRITE_PREDICATE`).
- **DELETE** always answers `NONE`: the only possible read is *before* the
  write, and Snowflake's `SELECT` takes no row lock while READ COMMITTED offers
  no stronger isolation, so another transaction can change the row between the
  read and the delete. The answer instead names caller-side alternatives.

Every follow-up carries a `FollowUpReadPlan` recipe (timing, key source, lock)
and joins the same explicit transaction as the write, because Snowflake sees its
own writes only inside that transaction. `FOLLOW_UP` already means "in the
write's transaction", so the plan has no separate consistency field. The plan is
a recipe, not SQL: the dialect states what to read, when, and by which key, and
ActiveRecord builds the read.

Bulk writes get no per-row backfill either; the follow-up scope stays `SINGLE`.
A `bulk_create` that needs every key must supply caller keys or fall back to
per-row writes. See the core
[DML write-back](https://github.com/rhosocial/python-activerecord/blob/main/docs/en_US/backend/dml_returning.md)
chapter for the full decision flow.

## Partition lifecycle: refused with a vocabulary

Snowflake's `partition_capability()` is `AUTOMATIC`: the engine micro-partitions
every standard table, with no user-addressable partition names, ids or
boundaries, and `CLUSTER BY` controls *clustering* — which micro-partitions hold
which values — not partitioning. `supports_table_partitioning()` is therefore
`False`, and each of the eight partition-lifecycle suggestions (`build`, `add`,
`drop`, `split`, `merge`, `retention`, `table_alter`, `table_drop`) answers the
explicit unsupported state: `operations=False` with an engine-managed `reason`,
never `None`, and never an invented DDL chain. The `AUTOMATIC` capability is not
a DDL spelling — no verb has an addressable object, so a capability value never
turns a refusal into a suggested action.

The refusal speaks core's closed vocabularies, so it reads the same way on every
backend:

- the request's `strategy` is a `PartitionStrategy` member (`RANGE`, `HASH`,
  `LIST`, …) and `requested` names `PartitionProperty` members;
- `property_reports` covers exactly the requested properties — one report each,
  all refused, each with its reason;
- `alternatives` names `PartitionFallback` mechanisms, not SQL text: `CLUSTER_BY`
  for the build/alter verbs (clustering co-locates rows without being
  partitioning), `TABLE_DROP` for the whole-table verb.

See the core
[suggestion contract](https://github.com/rhosocial/python-activerecord/blob/main/docs/en_US/backend/suggestions.md)
for the full partition DDL vocabulary.

## The CLI gate

The command-line `introspect` surface derives its advertised types from the same
capability map the handler consults. On the synchronous path, a declined type is
refused with exit code 2 before the introspector is reached. The `--use-async`
path writes out its own branches and does **not** consult the gate — one more
reason to treat async as experimental rather than equivalent.

## Next steps

- [Three-part naming & identifiers](../features/naming.md)
- [Database introspection](../introspection/README.md)
