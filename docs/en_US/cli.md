# Command Line: Inspecting Dialect Support

The Snowflake backend ships a CLI for answering, without writing code, what this
dialect answers and where it differs from the shared vocabulary — and, once
connected, what the account's own catalogue actually holds.

```bash
python -m rhosocial.activerecord.backend.impl.snowflake --help
```

Subcommands: `info`, `query`, `introspect`, `status`, `named-expression`,
`named-procedure`, `named-procedure-graph`, `named-migration`,
`named-connection`.

## `info`: no database needed

`info` builds the dialect class and connects to nothing:

```bash
python -m rhosocial.activerecord.backend.impl.snowflake info
python -m rhosocial.activerecord.backend.impl.snowflake info -v
python -m rhosocial.activerecord.backend.impl.snowflake info -vv
python -m rhosocial.activerecord.backend.impl.snowflake info -o json
python -m rhosocial.activerecord.backend.impl.snowflake info --version 7.0.0 -vv
```

This is the entry point for "what does the framework believe this engine can
do". It answers the **capability surface**, not "what the account currently has".

The Snowflake driver is not needed for it. `info` imports the backend only when
`--account` or `--database` is given, so the matrix prints on a machine where
`snowflake-connector-python` is absent; and offline it uses the class's version,
`8.0.0` unless `--version` says otherwise.

### Reading the output

The command ends with a section like this:

```text
Capability Groups (support degree):
  85 groups (41 generic, 44 specific); 930 members: 442 reuse, 217 override, 271 proprietary; 488 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    cte                                   4 members  (4 reuse)  yes=1 no=1
    ddl_column                           69 members  (69 reuse)  yes=0 no=0
    constraint                           15 members  (15 reuse)  yes=2 no=1
    ...
  This backend's own vocabulary (specific layer)
    capabilities                         71 members  (62 override, 9 proprietary)  yes=38 no=30
    data_type                            76 members  (76 proprietary)  yes=36 no=2
    show                                  2 members  (2 proprietary)  yes=1 no=0
    ...
```

The four provenance counts are **whose implementation is in force**, not switch
values:

| Word | Means |
|------|-------|
| `reuse` | generic's implementation is in force |
| `override` | this backend replaced generic's |
| `proprietary` | vocabulary generic never declared — this engine's own |
| `absent` | nothing declares it |

In this backend `absent` is always 0, so the `(…)` list only ever prints the
three nonzero labels. The same domain name can appear in both layers, and that
is deliberate: `constraint` reads `15 members (15 reuse)` in the generic layer
and `70 members (20 override, 50 proprietary)` in the specific one, because this
backend's replacements live in its own `snowflake:constraint` rather than
rewriting generic's group in place. The 488 differences therefore all belong to
`snowflake:` groups; no `generic:` group is rewritten member by member.

Switches get their own tally, `yes=… no=…`, and it counts **switches only** —
which is why a group made entirely of formatters (`ddl_column`, 69 members)
reads `yes=0 no=0` rather than having those members counted as answers. An
`unresolved=…` entry means that probe raised — usually an insufficient server
version or a missing compile-time extension — and **not** a refusal. Nothing
raised at the versions measured here (`8.0.0` and `7.0.0` both report
`unresolved=0`), so the entry is absent from the excerpts rather than zero.

**A worked example: `snowflake:data_type`.** This group holds 76 members, all
`proprietary`, and it is the largest single domain in the surface — the
type gates and the type formatters were moved into one domain, so both
halves sit side by side. `-vv` confirms the split: 38 `format_data_type_*`
formatters and 38 `supports_data_type_*` switches, of which 36 answer yes and
exactly 2 answer no (`supports_data_type_snowflake_user_defined` and
`supports_data_type_snowflake_uuid`). The generic layer keeps its own single
`data_type` member (`format_data_type`, `reuse`), so reading the two groups
together tells you how much of the type vocabulary this engine owns outright.

`-v` appends the difference list: which `<backend>:` groups are its own
vocabulary entirely, expanded member by member — and, where a `generic:` group
has been rewritten in place, which of its members changed. In this backend no
`generic:` group is rewritten, so the list contains `snowflake:` groups only:

```text
  snowflake:show (2)
      format_show_statement
      supports_show
```

### `-vv`: the diagnostic view

`-vv` adds a line per member with the **answer, the provenance, and the class
whose declaration is in force**:

```text
    show                                  2 members  (2 proprietary)  yes=1 no=0
        format_show_statement                    -            proprietary <- SnowflakeShowMixin
        supports_show                            True         proprietary <- SnowflakeShowMixin
    dialect                               2 members  (2 proprietary)  yes=1 no=0
        format_dynamic_identifier_expression     -            proprietary <- SnowflakeDialect
        supports_dynamic_identifier              True         proprietary <- SnowflakeDialect
```

The column after `<-` is the one worth reading:

- provider is a **domain mixin** → normal; the answer belongs to the domain it
  is about (`SnowflakeShowMixin`, `SnowflakeTypeSupportMixin`).
- provider is the **dialect class itself** → the answer was written in the
  composition skeleton, which is not a capability domain; that is what the
  `dialect` group records, and it is the shape to watch for.
- a switch shows `unresolved(…)` → it depends on the server, and must not be
  read as a refusal.

### `-o json`

The same structure appears under the `capability_surface` key, among the
command's other sections (`database`, `server`, `features`, `capabilities`,
`suggestions`, and the `protocols` compatibility alias):

```json
"capability_surface": {
  "target": "snowflake",
  "dialect_class": "SnowflakeDialect",
  "groups": {
    "generic:cte": {
      "layer": "generic", "members": 4, "reuse": 4, "override": 0,
      "proprietary": 0, "absent": 0,
      "switches": { "yes": 1, "no": 1, "unresolved": 0 }
    },
    "snowflake:data_type": {
      "layer": "specific", "members": 76, "reuse": 0, "override": 0,
      "proprietary": 76, "absent": 0,
      "switches": { "yes": 36, "no": 2, "unresolved": 0 }
    }
  },
  "totals": {
    "groups": 85, "generic_groups": 41, "specific_groups": 44,
    "members": 930, "reuse": 442, "override": 217, "proprietary": 271,
    "differences": 488
  }
}
```

(The `generic_groups`, `specific_groups` and `differences` keys sit between
`groups` and `totals` and are elided here; the group objects are printed one key
per line, not collapsed as above.)

A group's `members` is a **number** at the default verbosity. The per-member
detail is not carried unless asked for — it repeats a fully-qualified class name
per member and dominates the payload — and arrives only at `-vv`, as
`member_detail` beside the counts. The measured difference is large: the summary
payload here is 58,569 characters; the same command at `-vv` is 414,435.

## `rich` is optional

With it installed the same command renders a table with coloured progress bars;
without it, JSON. Both are correct outcomes rather than a degradation:

```bash
pip install rich          # if you want the table
```

`info`'s table rendering exists only in the rich provider, so a bare `info` on a
machine without `rich` prints JSON — the same document `-o json` would produce.
When calling the CLI from a script, do not depend on the format — ask with
`-o json`.

## After connecting: `query`, `introspect`, `status` and the named-* commands

`info` reports what the **dialect class** answers. To learn what **this account**
holds, use `query`, `introspect`, `status`, or one of the named-* commands;
`named-connection` inspects the connection definitions themselves.

### `query`: one SQL statement

```bash
python -m rhosocial.activerecord.backend.impl.snowflake query \
  --account myaccount --database mydb "SELECT * FROM users"
python -m rhosocial.activerecord.backend.impl.snowflake query \
  --account myaccount --database mydb -f query.sql
python -m rhosocial.activerecord.backend.impl.snowflake query \
  --named-connection myapp.connections.prod_db "SELECT 1"
```

The connector executes one statement per call, so a second statement in the
same invocation is refused (`exit 1`) rather than partially applied. `-o`
chooses `table`, `json`, `csv` or `tsv`; `--log-level` sets the logging level;
`--async` (or the legacy `--use-async`) runs the asynchronous backend.

### `introspect`: the catalogue question

```bash
python -m rhosocial.activerecord.backend.impl.snowflake introspect tables -o json
python -m rhosocial.activerecord.backend.impl.snowflake introspect columns orders -o json
python -m rhosocial.activerecord.backend.impl.snowflake introspect databases -o json
python -m rhosocial.activerecord.backend.impl.snowflake introspect warehouses -o json
```

This reads the catalogue: which tables, columns, views, databases, schemas,
warehouses, stages, pipes, tasks and streams really exist. It is a different
question from the capability surface — the surface says "which statements can I
render", introspection says "what the account actually holds".

Twenty-five types are offered, and on the synchronous path every one of them is
gated on the same switch the library consults, so asking a family this dialect
declines is refused (exit 2) instead of answered with an empty list. The full
list is in [Database introspection](introspection/README.md).

### `status`: the account's operational reading

```bash
python -m rhosocial.activerecord.backend.impl.snowflake status all --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake status config --account myaccount
python -m rhosocial.activerecord.backend.impl.snowflake status performance --account myaccount
python -m rhosocial.activerecord.backend.impl.snowflake status storage --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake status databases --account myaccount
python -m rhosocial.activerecord.backend.impl.snowflake status all --account myaccount -o json
```

`status` asks the server rather than the catalogue. `config` is
`SHOW PARAMETERS IN ACCOUNT` (key, value, default, level, description, type);
`performance` is one row per warehouse from `SHOW WAREHOUSES`, with the state
as the value and size, cluster range and auto-suspend in the extra fields;
`storage` sums `ACTIVE_BYTES` over the current database's
`INFORMATION_SCHEMA.TABLE_STORAGE_METRICS`; `databases` is `SHOW DATABASES`;
and `all` adds the session context (`CURRENT_USER()`, `CURRENT_ROLE()`,
`CURRENT_DATABASE()`, `CURRENT_SCHEMA()`, `CURRENT_WAREHOUSE()`,
`CURRENT_VERSION()`), `SHOW USERS` and the server version string. `-o` chooses
`table`, `json`, `csv` or `tsv`; `all` is a nested document, so csv/tsv fall
back to JSON.

Two answers are deliberately empty rather than guessed. Connection limits:
Snowflake does not publish a session-concurrency limit, so `connections` holds
no counts and says why in `extra`. Storage without a current database: the
metrics view is database-level, so `storage` reports no total and puts the
reason in `extra` rather than printing a zero.

Every status statement is reviewed against Snowflake's documentation and **none
has been run against a real account** — this repository has none. Verify the
first run against your account before relying on the shapes.

### `named-migration`

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-migration \
  myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up
```

Applies or rolls back a named migration class through the shared migration
helper, with `--list`, `--describe`, `--dry-run`, `--all`,
`--single-transaction`, `--param KEY=VALUE` and `--async` (the legacy
`--use-async` spelling is still accepted) available. It connects, calls
`introspect_and_adapt()` on the way, and disconnects.

### `named-expression`

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries.active_users --account myaccount --database mydb
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries.active_users --account myaccount --database mydb \
  --param status=pending --dry-run
python -m rhosocial.activerecord.backend.impl.snowflake named-expression \
  myapp.queries --list
```

Executes a named expression (a callable returning an executable expression)
through the shared helper. `--describe` shows the signature, `--dry-run` prints
the rendered SQL, `--explain` runs the plan, and `--force` allows a non-SELECT
statement. `--dialect-version 7.0.0` probes a different Snowflake version than
the backend's own dialect; leave it out to use the backend dialect.

### `named-procedure`

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure \
  myapp.procedures.monthly_report --account myaccount --database mydb \
  --param month=2026-03
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure \
  myapp.procedures.monthly_report --describe
python -m rhosocial.activerecord.backend.impl.snowflake named-procedure \
  myapp.procedures --list
```

Runs a named procedure through the shared procedure runner, with
`--param KEY=VALUE`, `--transaction auto|step|none`, `--dry-run` and the same
`--async` / `--use-async` switch as the other commands.

### `named-procedure-graph`

```bash
python -m rhosocial.activerecord.backend.impl.snowflake \
  named-procedure-graph myapp.npg.monthly_report \
  --account myaccount --database mydb --params '{"month": "2026-04"}'
python -m rhosocial.activerecord.backend.impl.snowflake \
  named-procedure-graph myapp.npg --list
python -m rhosocial.activerecord.backend.impl.snowflake \
  named-procedure-graph myapp.npg.monthly_report --validate
```

Drives the shared procedure-graph helper: the graph named by the positional
argument is executed, `--list` enumerates the graphs a module declares, and
`--validate` checks the graph without running it. `--describe` shows the wave
structure, `--waves` shows the decomposition, and `--dry-run` prints the plan.

### `named-connection`

```bash
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --list myapp.connections
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --show myapp.connections.prod_db
python -m rhosocial.activerecord.backend.impl.snowflake named-connection \
  --describe myapp.connections.prod_db --param role=ANALYST
```

Discovers and describes named connections. `--list` enumerates a module;
`--show` prints a connection's signature and non-sensitive configuration;
`--describe` resolves it to the fields that would be used. Sensitive fields are
masked in the output. These connections can then be named by any command with
`--named-connection`, with `--conn-param KEY=VALUE` overriding individual
parameters.

### The version decides which answers are in force

`supports_*()` on this dialect reads a version fixed when the dialect is
constructed — `8.0.0` by default, or what `--version` names. Version-gated
answers such as `supports_data_type_snowflake_uuid` change with it. Not every
probe is version-gated, though: the three RETURNING probes
(`supports_returning_insert`, `supports_returning_update`,
`supports_returning_delete`) answer `False` at **every** version, because
Snowflake has no DML `RETURNING` and the connector version does not add one. The
`snowflake:capabilities` tally is therefore `yes=38 no=30` at both `7.0.0` and
`8.0.0`.

So the general order "connect, adapt, then ask" is the right instinct, but here
the adapt step does not discover anything: `introspect_and_adapt()` is a
documented no-op in this backend, both sync and async. Connecting reads the
account's version string (`SELECT CURRENT_VERSION()`) onto the backend and lets
`info` print it under `database.version`, while the matrix beside it was computed
for the version the dialect was built with. When the two disagree, the matrix is
the constructed version's answer.

The practical order here is therefore **choose the version, connect, then ask**:

```bash
# The answer for a named server version, without a connection
python -m rhosocial.activerecord.backend.impl.snowflake info --version 7.0.0 -vv

# What the account itself holds
python -m rhosocial.activerecord.backend.impl.snowflake introspect warehouses --account myaccount -o json
```

Version-gated features are the place this matters: passing the account's version
to the backend is what makes `supports_*()` reflect that server rather than the
class default.

## The same implementation, from code

The CLI and your code use one kernel:

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect

surface = describe_dialect(SnowflakeDialect())                               # summary
detailed = describe_dialect(SnowflakeDialect(), include_member_detail=True)  # diagnostic
```

`describe_dialect` needs only the dialect class, never a connection — the same
reason `info` works offline. `include_member_detail=True` is what `-vv` turns on;
leave it off for a summary, and pass `describe_dialect(..., target="snowflake")`
only if you want a group prefix other than the module-derived default.

## See also

- **[Capability boundaries & fail-fast](introduction/capability_boundaries.md)** —
  the probes this backend answers, and why `False` is a refusal rather than an
  empty answer
- **[Database introspection](introspection/README.md)** — the catalogue
  questions `introspect` exposes
- **[CLI usage](cli/README.md)** — connection flags and the other subcommands
- **[The Generic and Specific Layers](https://github.com/Rhosocial/python-activerecord/blob/main/docs/en_US/backend/capability-surface.md)** —
  groups, provenance states and composition strategies
