# Command-Line Interface

This backend provides a standalone CLI, run via the `python -m` entry point:

```bash
python -m rhosocial.activerecord.backend.impl.snowflake --help
```

The commands fall into the same two families the other backends use:

- **Backend commands** — `info`, `query`, `introspect`, `status`;
- **Core inherited commands** — `named-expression`, `named-procedure`,
  `named-procedure-graph`, `named-migration`, `named-connection`.

> ⚠️ **Async is experimental.** `snowflake-connector-python` has no native async
> API, so `AsyncSnowflakeBackend` is a thread-pool wrapper. `--async` selects it;
> the synchronous backend remains the default.

## Common arguments

All connection-type subcommands share:

| Argument | Default | Description |
|------|------|------|
| `--account` | env `SNOWFLAKE_ACCOUNT` | Snowflake account identifier |
| `--host` | env `SNOWFLAKE_HOST` | Host override |
| `--port` | `443` (env `SNOWFLAKE_PORT`) | Port |
| `--database` | env `SNOWFLAKE_DATABASE` | Database name |
| `--schema` | `PUBLIC` (env `SNOWFLAKE_SCHEMA`) | Schema name |
| `--warehouse` | env `SNOWFLAKE_WAREHOUSE` | Virtual warehouse |
| `--role` | env `SNOWFLAKE_ROLE` | Role to assume |
| `--user`, `--password` | env | Credentials |
| `--authenticator` | — | Authentication method |
| `--async`, `--use-async` | — | Run through the async backend (`--use-async` is the historical spelling) |
| `--named-connection` | — | Named connection (qualified Python name), e.g. `myapp.connections.prod_db` |
| `--conn-param KEY=VALUE` | — | Override a field of `--named-connection`; repeatable |
| `-o, --output` | `table` | `table`/`json`/`csv`/`tsv` |
| `--rich-ascii` | — | ASCII borders for the rich table |

A named connection takes precedence over the explicit connection flags: it is a
complete configuration authored elsewhere, and `--conn-param` is how its fields
are changed. `--help` lists the environment variable each flag reads.

## info — environment information

`info` builds the dialect class and connects to nothing unless `--account`,
`--database` or `--named-connection` is given; with one, the account's version
is read and printed under `database.version`.

```bash
python -m rhosocial.activerecord.backend.impl.snowflake info
python -m rhosocial.activerecord.backend.impl.snowflake info -o json
python -m rhosocial.activerecord.backend.impl.snowflake info -v     # families
python -m rhosocial.activerecord.backend.impl.snowflake info -vv    # members
python -m rhosocial.activerecord.backend.impl.snowflake info --version 7.0.0 -vv
```

Specific arguments: `--version` (the dialect version whose answers are
reported; `8.0.0` by default), `-v`/`-vv` (verbosity), `-o table|json`.

For the capability report's provenance states and the `-vv` view, see
[Inspecting dialect support](../cli.md).

## query — execute SQL

`query` takes its SQL from the positional argument, `-f/--file`, or stdin, in
that order, and prints the result through the shared output providers.

```bash
$ python -m rhosocial.activerecord.backend.impl.snowflake query \
    --account myaccount --database mydb --warehouse mywh \
    "SELECT CURRENT_VERSION()"
```

Specific arguments: `-f FILE`, `--log-level`, `--rich-ascii`, `--async`.

The connector executes one statement per call, so a second statement in the
same invocation is refused (exit 1) rather than partially applied.

## introspect — database introspection

Reads what the connected account actually holds, one family per type:

```bash
python -m rhosocial.activerecord.backend.impl.snowflake introspect tables --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake introspect columns orders --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake introspect warehouses --account myaccount -o json
```

Twenty-five types are offered, and each is gated on the dialect's support
switch: a family this backend declines is refused (exit 2) instead of answered
with an empty list. `--limit` sets how many values `value-samples` lists;
`--include-system` widens the table listing. The full type table and NAME rules
are in [Database introspection](../introspection/README.md).

## status — server status

Reads the account's own status, in five views:

```bash
python -m rhosocial.activerecord.backend.impl.snowflake status all --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake status config --account myaccount
python -m rhosocial.activerecord.backend.impl.snowflake status performance --account myaccount
python -m rhosocial.activerecord.backend.impl.snowflake status storage --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake status databases --account myaccount
```

`config` is `SHOW PARAMETERS IN ACCOUNT`; `performance` is one row per
warehouse from `SHOW WAREHOUSES`; `storage` sums `ACTIVE_BYTES` over the current
database's `INFORMATION_SCHEMA.TABLE_STORAGE_METRICS`; `databases` is
`SHOW DATABASES`; `all` adds the session context functions, `SHOW USERS` and the
server version. `-o` chooses `table`, `json`, `csv` or `tsv` (csv/tsv fall back
to JSON for `all`), and `-v` widens the table columns.

The statements are reviewed against the vendor documentation and **have not
been run against a real account** — this repository has none. Two absences are
reported rather than guessed: Snowflake publishes no session-concurrency limit,
and storage is empty with a reason when the session has no current database.

## named-expression

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries.active_users --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries.active_users --account myaccount --database mydb \
  --param status=pending --dry-run
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries --list
```

Executes a named expression through the shared helper. `--describe` shows the
signature, `--dry-run` prints the rendered SQL, `--explain` runs the plan, and
`--force` allows a non-SELECT statement. `--dialect-version 7.0.0` probes a
different Snowflake version than the backend's own dialect.

## named-procedure

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure \
  myapp.procedures.monthly_report --account myaccount --database mydb \
  --param month=2026-03
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure \
  myapp.procedures --list
```

Runs a named procedure with `--param KEY=VALUE`, `--transaction auto|step|none`,
`--dry-run`, and the same `--async` switch as the other commands.

## named-procedure-graph

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure-graph \
  myapp.npg.monthly_report --account myaccount --database mydb \
  --params '{"month": "2026-04"}'
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure-graph \
  myapp.npg --list
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure-graph \
  myapp.npg.monthly_report --validate
```

Runs, lists or validates a procedure graph. `--describe` shows the wave
structure, `--waves` the decomposition, and `--dry-run` prints the plan.

## named-migration

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-migration \
  myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up
python -m rhosocial.activerecord.backend.impl.snowflake named-migration \
  myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction down
python -m rhosocial.activerecord.backend.impl.snowflake named-migration \
  myapp.migrations --list
```

Applies or rolls back a migration class through the shared migration helper,
with `--list`, `--describe`, `--dry-run`, `--all`, `--single-transaction`,
`--record-store` and `--param KEY=VALUE`. It connects, calls
`introspect_and_adapt()` on the way, and disconnects.

## named-connection

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --list myapp.connections
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --show myapp.connections.prod_db
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --describe myapp.connections.prod_db --param role=ANALYST
```

Discovers and describes connection definitions without opening one. Sensitive
fields are masked. These names are what `--named-connection` consumes, with
`--conn-param KEY=VALUE` overriding individual fields.

## Table lifecycle suggestions

The shared `partition` CLI group (`status`, `list`, `plan`, `apply`) is registered only by
backends that supply an adapter for it; this backend's CLI does not, so `partition` is not
one of the subcommands above. The CREATE / DROP TABLE plans are reached from Python:

```python
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import DropTableRequest

answer = dialect.suggest_drop_table(DropTableRequest(table=Table(dialect, "events")))
```

On backends with the group, the equivalent commands are `partition plan --table T --op
build` (CREATE-time partitioning), `partition apply --table T --op build --yes`,
`partition plan --table T --op table_drop` and `partition apply --table T --op table_drop
--yes`, plus `partition status` for the capability matrix. Their exit codes are 0 for a
valued answer, 1 for a refusal, 2 for no action, 3 for a structurally absent operation, 4
for a usage error and 5 for an execution failure.

The runnable walkthrough is
`src/rhosocial/activerecord/backend/impl/snowflake/examples/partition_maintenance_regression.py`;
`partition_cli_regression.ps1` prints the commands above with this backend's
structural-absence annotation and the documented exit codes. The plan fields are
documented in [CREATE TABLE / DROP TABLE suggestion plans](../features/table_lifecycle.md).

## See also

- **[Inspecting dialect support](../cli.md)** — the capability surface, `-vv`
  provenance and the difference between "the class can" and "the account does"
- **[Database introspection](../introspection/README.md)** — the catalogue
  questions `introspect` exposes
- **[Connection configuration](../installation/configuration.md)** — the fields
  behind the connection flags
