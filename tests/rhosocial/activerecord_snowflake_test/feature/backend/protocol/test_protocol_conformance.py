# tests/rhosocial/activerecord_snowflake_test/feature/backend/protocol/test_protocol_conformance.py
"""Protocol conformance tests for Snowflake backend.

Per the project's testing rules, every backend must include 5 mandatory
protocol conformance test classes.
"""
import inspect

import pytest

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.protocols import (
    SnowflakeTimeTravelSupport,
    SnowflakeVariantSupport,
    SnowflakeArraySupport,
    SnowflakeCloneSupport,
    SnowflakeStageSupport,
)
from rhosocial.activerecord.backend.impl.snowflake.mixins import (
    SnowflakeTimeTravelMixin,
    SnowflakeVariantMixin,
    SnowflakeArrayMixin,
    SnowflakeCloneMixin,
    SnowflakeStageMixin,
)
from rhosocial.activerecord.backend.dialect import protocols as dialect_protocols
from rhosocial.activerecord.backend.dialect.protocols import (
    AdvancedGroupingSupport,
    AlterDatabaseSupport,
    AlterSequenceSupport,
    AlterTableModifierSupport,
    AlterTableSupport,
    AlterTypeSupport,
    ArraySupport as GenericArraySupport,
    AutoIncrementColumnSupport,
    CollationSupport,
    ColumnAttributeSupport,
    CommentSupport,
    ConstraintSupport,
    CreateDatabaseSupport,
    CreateIndexSupport,
    CreateSchemaSupport,
    CreateSequenceSupport,
    CreateTableAsSupport,
    CreateTableCloneSupport,
    CreateTableLikeSupport,
    CreateTableSupport,
    CreateTableUsingTemplateSupport,
    CreateTypeSupport,
    CreateViewSupport,
    CTESupport,
    DataTypeSupport,
    DatabaseAssignedColumnSupport,
    TimestampSupport,
    DqlOrderSupport,
    DropDatabaseSupport,
    DropIndexSupport,
    DropSchemaSupport,
    DropSequenceSupport,
    DropTableSupport,
    DropTypeSupport,
    DropViewSupport,
    ExplainSupport,
    FilterClauseSupport,
    FulltextIndexSupport,
    GeneratedColumnSupport,
    IdentityColumnSupport,
    ILIKESupport,
    IndexObjectSupport,
    JSONSupport,
    JoinSupport,
    LateralJoinSupport,
    LockingSupport,
    MaterializedViewObjectSupport,
    MaterializedViewSupport,
    MergeSupport,
    NamespaceSupport,
    OrderedSetAggregationSupport,
    PartitionSupport,
    QualifyClauseSupport,
    ReturningDeleteSupport,
    ReturningInsertSupport,
    ReturningOptionsSupport,
    ReturningSupport,
    PartitionSelectionSupport,
    PartitionSelectionOptionsSupport,
    PartitionSelectionSelectSupport,
    PartitionSelectionInsertSupport,
    PartitionSelectionUpdateSupport,
    PartitionSelectionDeleteSupport,
    PartitionSelectionMergeSupport,
    ReturningUpdateSupport,
    SequenceObjectSupport,
    SetOperationSupport,
    TableObjectSupport,
    TransactionControlSupport,
    TruncateSupport,
    TypeObjectSupport,
    UpsertSupport,
    ViewObjectSupport,
    WildcardSupport,
    WindowFunctionSupport,
)
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.suggestion.protocols import (
    ColumnTypeSuggestionSupport,
)


# Core's introspection surface is four families, each asking a different
# question. This backend answers two of them and refuses the other two, so the
# families are classified by their answers rather than by a structural
# ``isinstance``: core's family mixin supplies every family's members, which
# makes all four protocols match a dialect even when no probe answers True.
#
# ``answered`` is the classification. It is not a capability switch -- no
# implementation is flipped here; an answered family is one this dialect reads
# from a real catalogue, and an absent family is a negative with an explicit
# refusal (every probe False, every formatter raising UnsupportedFeatureError).
INTROSPECTION_FAMILIES = [
    {
        "name": "structure",
        "protocol": dialect_protocols.StructureIntrospectionSupport,
        "answered": True,
    },
    {
        "name": "operational-stats",
        "protocol": dialect_protocols.OperationalStatsIntrospectionSupport,
        "answered": False,
        # The gate validator's refusal: core refuses the family as a whole, so
        # this is the text every absent-family formatter reports.
        "feature": "operational stats introspection",
    },
    {
        "name": "data-profile",
        "protocol": dialect_protocols.DataProfileIntrospectionSupport,
        "answered": True,
    },
    {
        "name": "ddl-extraction",
        "protocol": dialect_protocols.DdlExtractionIntrospectionSupport,
        "answered": False,
        "feature": "DDL extraction",
    },
]

INTROSPECTION_ANSWERED = [f for f in INTROSPECTION_FAMILIES if f["answered"]]
INTROSPECTION_REFUSED = [f for f in INTROSPECTION_FAMILIES if not f["answered"]]

#: Every protocol of a refused family, for the "nothing is both" partition
#: check. These stay out of ``SNOWFLAKE_PROTOCOLS`` on purpose.
INTROSPECTION_REFUSED_PROTOCOLS = [
    family["protocol"]
    for family in INTROSPECTION_REFUSED
]


# All protocols that SnowflakeDialect should implement
SNOWFLAKE_PROTOCOLS = [
    # Generic protocols
    AdvancedGroupingSupport,
    # The identity protocol and the parameterless AUTO_INCREMENT protocol are
    # separate mechanisms. Snowflake implements both interfaces: the
    # parameterised IDENTITY clause renders, while the bare AUTO_INCREMENT
    # marker is refused by its probe (Snowflake's keyword is AUTOINCREMENT,
    # one word, and it is parameterised). A protocol's presence records that
    # the dialect can answer the question, not that every answer is "yes".
    AutoIncrementColumnSupport,
    IdentityColumnSupport,
    DatabaseAssignedColumnSupport,
    CollationSupport,
    CTESupport,
    ColumnAttributeSupport,
    # Column classes: which operations a value carries, where DataTypeSupport
    # answers how it is stored. SnowflakeColumnTypeMixin supplies the table.
    ColumnTypeSuggestionSupport,
    # The function catalogue is a suggestion (a value), not a support switch.
    # This backend publishes no catalogue, so the decision point is a
    # structural skip rather than an empty supported set.
    CommentSupport,
    DataTypeSupport,
    ExplainSupport,
    FilterClauseSupport,
    GeneratedColumnSupport,
    ILIKESupport,
    # Introspection is four families; the two this dialect answers are
    # positives. The other two are classified negatives with an explicit
    # refusal in ``TestIntrospectionFamilyClassification`` -- a structural
    # isinstance cannot tell them apart, because core's family mixin supplies
    # the refusing formatters. Core deleted the async twins of these families:
    # they divided nothing, so there is one protocol per family.
    dialect_protocols.StructureIntrospectionSupport,
    dialect_protocols.DataProfileIntrospectionSupport,
    # The container umbrella composes the four families; a container answers no
    # single capability question, so it carries no gate of its own.
    dialect_protocols.IntrospectionContainerSupport,
    JSONSupport,
    JoinSupport,
    LateralJoinSupport,
    MergeSupport,
    OrderedSetAggregationSupport,
    QualifyClauseSupport,
    # RETURNING is split by statement domain plus a shared options container;
    # the aggregate is the compatibility composition of all four.
    ReturningOptionsSupport,
    ReturningInsertSupport,
    ReturningUpdateSupport,
    ReturningDeleteSupport,
    ReturningSupport,
    PartitionSelectionSupport,
    PartitionSelectionOptionsSupport,
    PartitionSelectionSelectSupport,
    PartitionSelectionInsertSupport,
    PartitionSelectionUpdateSupport,
    PartitionSelectionDeleteSupport,
    PartitionSelectionMergeSupport,
    SetOperationSupport,
    dialect_protocols.NamedArgumentSupport,
    dialect_protocols.OperatorPredicateSupport,
    TransactionControlSupport,
    TruncateSupport,
    UpsertSupport,
    WildcardSupport,
    WindowFunctionSupport,
    GenericArraySupport,
    ConstraintSupport,
    # Named-object protocols: Snowflake renders each of these kinds, and the
    # database above the schema is the catalog namespace -- ``db.schema.table``
    # is the ordinary spelling, so both namespace levels are rendered.
    TableObjectSupport,
    ViewObjectSupport,
    MaterializedViewObjectSupport,
    IndexObjectSupport,
    SequenceObjectSupport,
    TypeObjectSupport,
    NamespaceSupport,
    # Generic protocols Snowflake also satisfies (previously omitted from this list).
    AlterTableModifierSupport,
    LockingSupport,
    PartitionSupport,
    # The parent-partition maintenance surface is answered in full by core's
    # default-negative mixin (inherited through SnowflakePartitionMixin): every
    # direct maintenance statement is absent on Snowflake, which is an answer,
    # not a gap. Subpartition maintenance stays unimplemented below.
    dialect_protocols.PartitionMaintenanceSupport,
    # One protocol per DDL statement expression Snowflake actually renders.
    AlterDatabaseSupport,
    AlterSequenceSupport,
    AlterTableSupport,
    AlterTypeSupport,
    CreateDatabaseSupport,
    CreateIndexSupport,
    CreateSchemaSupport,
    CreateSequenceSupport,
    CreateTableAsSupport,
    CreateTableCloneSupport,
    CreateTableLikeSupport,
    CreateTableSupport,
    CreateTableUsingTemplateSupport,
    CreateTypeSupport,
    CreateViewSupport,
    TimestampSupport,
    DqlOrderSupport,
    DropDatabaseSupport,
    DropIndexSupport,
    DropSchemaSupport,
    DropSequenceSupport,
    DropTableSupport,
    DropTypeSupport,
    DropViewSupport,
    FulltextIndexSupport,
    MaterializedViewSupport,
    # Generic protocols Snowflake also satisfies. These are the capability
    # interfaces whose methods the dialect already supplies through its mixins;
    # leaving them unlisted made the partition test report them as unclassified.
    dialect_protocols.DDLColumnSupport,
    dialect_protocols.DMLSupport,
    dialect_protocols.DQLSupport,
    dialect_protocols.DatabaseNameSupport,
    dialect_protocols.DateTimeSupport,
    dialect_protocols.ExpressionSupport,
    dialect_protocols.FunctionCallSupport,
    dialect_protocols.LpadSupport,
    dialect_protocols.PredicateSupport,
    dialect_protocols.RelationSourceSupport,
    dialect_protocols.RepeatSupport,
    dialect_protocols.RpadSupport,
    dialect_protocols.SchemaNameSupport,
    dialect_protocols.TrimSupport,
    # Snowflake-specific protocols
    SnowflakeTimeTravelSupport,
    SnowflakeVariantSupport,
    SnowflakeArraySupport,
    SnowflakeCloneSupport,
    SnowflakeStageSupport,
]

# Snowflake-specific protocol-mixin pairs
PROTOCOL_MIXIN_PAIRS = [
    (SnowflakeTimeTravelSupport, SnowflakeTimeTravelMixin),
    (SnowflakeVariantSupport, SnowflakeVariantMixin),
    (SnowflakeArraySupport, SnowflakeArrayMixin),
    (SnowflakeCloneSupport, SnowflakeCloneMixin),
    (SnowflakeStageSupport, SnowflakeStageMixin),
]


def get_all_protocol_methods(proto: type) -> set:
    """Extract all methods from a protocol (including inherited)."""
    methods = set()
    for cls in proto.__mro__:
        if cls is object:
            continue
        for name in dir(cls):
            if name.startswith('_'):
                continue
            if callable(getattr(cls, name, None)):
                methods.add(name)
    return methods


def get_own_protocol_methods(proto: type) -> set:
    """Extract only methods declared by the protocol itself (not inherited)."""
    methods = set()
    own_dict = getattr(proto, '__dict__', {})
    for name in own_dict:
        if name.startswith('_'):
            continue
        methods.add(name)
    # Also check annotations for protocol method declarations. Read the class's
    # *own* dict: on some interpreters (notably 3.11) ``getattr`` falls back to
    # a base protocol's ``__annotations__``, so an inherited attribute such as
    # NamespaceSupport.separator would be misread as every named-object
    # protocol's own member and make the overlap check fail for a shared base.
    annotations = proto.__dict__.get('__annotations__', {})
    for name in annotations:
        if name.startswith('_'):
            continue
        methods.add(name)
    return methods


def family_probes(protocol: type) -> list:
    """A family protocol's own capability probes, by declaration name."""
    return sorted(
        name for name in get_own_protocol_methods(protocol)
        if name.startswith("supports_")
    )


def family_formatters(protocol: type) -> list:
    """A family protocol's own query formatters, by declaration name."""
    return sorted(
        name for name in get_own_protocol_methods(protocol)
        if name.startswith("format_")
    )


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


class TestSnowflakeDialectProtocolConformance:
    """Verify Dialect instance satisfies all declared Protocol isinstance checks."""

    @pytest.mark.parametrize("protocol", SNOWFLAKE_PROTOCOLS)
    def test_implements_protocol(self, dialect, protocol):
        assert isinstance(dialect, protocol), (
            f"SnowflakeDialect does not implement {protocol.__name__}"
        )


# Generic protocols SnowflakeDialect intentionally does NOT implement.
#
# Listing them makes the omission a deliberate, tested contract: if Snowflake
# ever satisfies one by accident, the negative test fails and forces a conscious
# decision (move to SNOWFLAKE_PROTOCOLS or revert).
SNOWFLAKE_NOT_IMPLEMENTED = [
    # Snowflake has no INSERT OR IGNORE/REPLACE spelling; the core node
    # refuses the modifier instead of rendering a plain INSERT.
    dialect_protocols.InsertOrClauseSupport,
    # UUID value expressions (generation / nil-max constants / cast) are not
    # implemented yet on this dialect. Listed here so the omission is a
    # recorded decision rather than a gap; move it to the implemented list
    # when the mixin lands.
    dialect_protocols.UUIDSupport,
    # Snowflake's partition mixin inherits core's default-negative maintenance
    # surface, so PartitionMaintenanceSupport is a positive (see above). There is
    # no subpartitioning, so that maintenance protocol is still not implemented.
    dialect_protocols.SubpartitionMaintenanceSupport,
    # --- Intentional non-support ---
    # Snowflake has no SQL/PGQ property-graph tables.
    dialect_protocols.GraphTableSupport,
    # Core's generic PivotSupport now also names ``format_pivot`` /
    # ``format_pivot_value`` / ``format_unpivot`` against the core Pivot and
    # Unpivot expressions. Snowflake spells PIVOT through its own
    # SnowflakePivotExpression / SnowflakePivotSupport, so the dialect does not
    # declare those generic methods and does not satisfy this protocol.
    dialect_protocols.PivotSupport,
    # Snowflake has no Cypher/property-graph query support.
    dialect_protocols.GraphSupport,
    # No property-graph objects to name, for the same reason as GraphSupport.
    dialect_protocols.PropertyGraphNameSupport,
    # Snowflake has no triggers, so it neither names one nor creates one.
    dialect_protocols.TriggerObjectSupport,
    dialect_protocols.CreateTriggerSupport,
    dialect_protocols.DropTriggerSupport,
    # Snowflake exposes routine DDL through SnowflakeRoutineSupport (SQL,
    # JavaScript, Java, Python and Scala bodies) rather than the generic
    # SQL/PSM statement shape. The Snowflake routine expressions carry a bare
    # name and their formatters spell the clause themselves, so the dialect
    # names no ``Function`` object either.
    dialect_protocols.RoutineObjectSupport,
    dialect_protocols.CreateRoutineSupport,
    dialect_protocols.DropRoutineSupport,
    # Snowflake has no FOREIGN TABLE and no SYNONYM.
    dialect_protocols.ForeignTableObjectSupport,
    dialect_protocols.SynonymObjectSupport,
    # Snowflake has no DOMAIN.
    dialect_protocols.CreateDomainSupport,
    dialect_protocols.AlterDomainSupport,
    dialect_protocols.DropDomainSupport,
    # Snowflake time travel uses AT(TIMESTAMP => ...) / AT(OFFSET => ...) /
    # BEFORE(...) rather than the SQL-standard FOR SYSTEM_TIME AS OF rendered
    # by TemporalTableSupport; it is exposed via SnowflakeTimeTravelSupport.
    dialect_protocols.TemporalTableSupport,
    # Snowflake has no SQL/XML support.
    dialect_protocols.SQLXMLSupport,
    dialect_protocols.SQLXMLParsingSupport,
    dialect_protocols.SQLXMLSerializationSupport,
    dialect_protocols.SQLXMLConstructionSupport,
    dialect_protocols.SQLXMLAggregationSupport,
    dialect_protocols.SQLXMLQueryingSupport,
    # Snowflake DDL is auto-commit: a CREATE/ALTER/DROP commits the current
    # transaction before running, so DDL cannot be rolled back with the
    # transaction that issued it. The dialect therefore answers no
    # ``supports_transactional_ddl`` at all rather than claiming a mode the
    # engine does not have.
    dialect_protocols.TransactionalDDLSupport,
]


def get_all_generic_protocols() -> dict:
    """Discover every generic dialect protocol defined in protocols.py."""
    from typing import Protocol

    discovered = {}
    for name, obj in inspect.getmembers(dialect_protocols, inspect.isclass):
        if Protocol in getattr(obj, "__mro__", []) and name.endswith("Support"):
            discovered[name] = obj
    return discovered


class TestSnowflakeDialectNegativeProtocolConformance:
    """Assert SnowflakeDialect does not implement intentionally-unsupported protocols."""

    @pytest.fixture
    def dialect(self):
        return SnowflakeDialect(version=(8, 0, 0))

    @pytest.mark.parametrize("protocol", SNOWFLAKE_NOT_IMPLEMENTED)
    def test_does_not_implement_protocol(self, dialect, protocol):
        """SnowflakeDialect must NOT implement any protocol in SNOWFLAKE_NOT_IMPLEMENTED."""
        assert not isinstance(dialect, protocol), (
            f"SnowflakeDialect unexpectedly implements {protocol.__name__}. "
            f"If intentional, move it from SNOWFLAKE_NOT_IMPLEMENTED to SNOWFLAKE_PROTOCOLS "
            f"(and implement the behaviour fully)."
        )

    def test_positive_and_negative_lists_partition_all_protocols(self):
        """Every generic protocol must be classified for Snowflake."""
        all_protos = set(get_all_generic_protocols().values())
        positive = {p for p in SNOWFLAKE_PROTOCOLS if p in all_protos}
        # A refused introspection family is a negative too: core's family mixin
        # makes the protocol match structurally, but the dialect answers none of
        # its probes, so "not implemented" is the honest classification.
        negative = set(SNOWFLAKE_NOT_IMPLEMENTED) | set(INTROSPECTION_REFUSED_PROTOCOLS)

        overlap = {p.__name__ for p in positive & negative}
        assert not overlap, f"Protocols in BOTH lists: {sorted(overlap)}"

        unclassified = all_protos - positive - negative
        unclassified_names = sorted(p.__name__ for p in unclassified)
        assert not unclassified, (
            f"Generic protocols not classified for Snowflake: {unclassified_names}. "
            f"Add each to SNOWFLAKE_PROTOCOLS or SNOWFLAKE_NOT_IMPLEMENTED."
        )


class TestIntrospectionFamilyClassification:
    """Classify each introspection family by what this dialect answers.

    ``isinstance`` is deliberately not the classifier here. Core's family mixin
    supplies every family's members -- the formatter that refuses included --
    so all four protocols match the dialect even though this engine answers no
    probe of two of them. A family is positive when the dialect reads it from a
    real catalogue; an absent family is a negative whose refusal is explicit:
    every probe False, every formatter raising ``UnsupportedFeatureError`` by
    name, and no method of the family implemented by this backend.
    """

    def test_the_families_partition_into_answered_and_refused(self):
        names = [family["name"] for family in INTROSPECTION_FAMILIES]
        assert names == [
            "structure",
            "operational-stats",
            "data-profile",
            "ddl-extraction",
        ]
        assert [f["name"] for f in INTROSPECTION_ANSWERED] == [
            "structure",
            "data-profile",
        ]
        assert [f["name"] for f in INTROSPECTION_REFUSED] == [
            "operational-stats",
            "ddl-extraction",
        ]

    @pytest.mark.parametrize("family", INTROSPECTION_ANSWERED, ids=lambda f: f["name"])
    def test_an_answered_family_is_in_the_positive_list(self, dialect, family):
        assert family["protocol"] in SNOWFLAKE_PROTOCOLS
        assert isinstance(dialect, family["protocol"])

    @pytest.mark.parametrize("family", INTROSPECTION_ANSWERED, ids=lambda f: f["name"])
    def test_an_answered_family_answers_at_least_one_probe(self, dialect, family):
        probes = family_probes(family["protocol"])
        assert probes, f"{family['name']} declares no probe"
        assert any(getattr(dialect, probe)() for probe in probes), (
            f"{family['name']} is classified as answered but answers no probe"
        )

    @pytest.mark.parametrize("family", INTROSPECTION_REFUSED, ids=lambda f: f["name"])
    def test_an_absent_family_stays_out_of_the_positive_list(self, family):
        assert family["protocol"] not in SNOWFLAKE_PROTOCOLS
        assert family["protocol"] not in SNOWFLAKE_NOT_IMPLEMENTED

    @pytest.mark.parametrize("family", INTROSPECTION_REFUSED, ids=lambda f: f["name"])
    def test_an_absent_family_answers_every_probe_false(self, dialect, family):
        probes = family_probes(family["protocol"])
        assert probes, f"{family['name']} declares no probe"
        answered = [probe for probe in probes if getattr(dialect, probe)() is not False]
        assert not answered, (
            f"{family['name']} is classified as absent but answers {answered}"
        )

    @pytest.mark.parametrize("family", INTROSPECTION_REFUSED, ids=lambda f: f["name"])
    def test_an_absent_family_refuses_each_formatter_with_the_family_name(self, dialect, family):
        formatters = family_formatters(family["protocol"])
        assert formatters, f"{family['name']} declares no formatter"
        for name in formatters:
            with pytest.raises(UnsupportedFeatureError) as caught:
                getattr(dialect, name)(None)
            assert dialect.name in str(caught.value)
            # Core's family gate refuses the family before the formatter's own
            # method-name refusal is reached, so the message names the family
            # rather than the individual formatter.
            assert family["feature"] in str(caught.value)

    @pytest.mark.parametrize("family", INTROSPECTION_REFUSED, ids=lambda f: f["name"])
    def test_an_absent_family_is_not_declared_by_this_backend(self, dialect, family):
        own = "rhosocial.activerecord.backend.impl.snowflake"
        for name in get_own_protocol_methods(family["protocol"]):
            winner = next(k for k in type(dialect).__mro__ if name in k.__dict__)
            assert not winner.__module__.startswith(own), (
                f"{family['name']} is classified absent, but "
                f"{winner.__module__}.{winner.__name__}.{name} implements it"
            )


class TestProtocolNonOverlap:
    """Verify no method name overlap between the protocols Snowflake claims support."""

    #: Composed aggregates that declare no members of their own. They are part
    #: of the positive vocabulary, but add no interface surface of their own,
    #: so they are exempt from the "declares something" check and contribute
    #: nothing to the overlap comparison.
    MEMBERLESS_AGGREGATES = {
        "ReturningSupport",
        "PartitionSelectionSupport",
    }

    def test_no_overlap_between_snowflake_protocols(self):
        # Own members only: every named-object protocol inherits
        # NamespaceSupport by design, and a shared base is not a collision.
        method_map = {proto.__name__: get_own_protocol_methods(proto) for proto in SNOWFLAKE_PROTOCOLS}

        for name, members in method_map.items():
            if name in self.MEMBERLESS_AGGREGATES:
                continue
            assert len(members) > 0, f"Protocol {name} has no members defined"

        excluded_overlaps = {
            # Snowflake's ARRAY protocol restates the generic ARRAY capability.
            ("ArraySupport", "SnowflakeArraySupport"),
            ("SnowflakeArraySupport", "ArraySupport"),
        }

        from itertools import combinations

        violations = []
        for (name_a, members_a), (name_b, members_b) in combinations(method_map.items(), 2):
            if (name_a, name_b) in excluded_overlaps:
                continue
            overlap = members_a & members_b
            if overlap:
                violations.append(f"{name_a} ∩ {name_b} = {overlap}")

        assert not violations, (
            "The following protocols have overlapping interfaces, need to merge or rename:\n"
            + "\n".join(f"  • {v}" for v in violations)
        )


class TestProtocolMethodSignatureConformance:
    """Verify Dialect method signatures match Protocol definitions."""

    @pytest.mark.parametrize("protocol", SNOWFLAKE_PROTOCOLS)
    def test_protocol_methods_exist_on_dialect(self, dialect, protocol):
        proto_methods = get_all_protocol_methods(protocol)
        for method_name in proto_methods:
            assert hasattr(dialect, method_name), (
                f"SnowflakeDialect missing method '{method_name}' from {protocol.__name__}"
            )


class TestProtocolMixinForwardCoverage:
    """Verify protocol-declared methods exist in their implementation."""

    @pytest.mark.parametrize("protocol,impl", PROTOCOL_MIXIN_PAIRS)
    def test_protocol_declared_methods_are_implemented(self, protocol, impl):
        proto_methods = get_own_protocol_methods(protocol)
        impl_methods = {name for name in dir(impl) if not name.startswith('_')}
        missing = proto_methods - impl_methods
        assert not missing, (
            f"{impl.__name__} missing methods from {protocol.__name__}: {missing}"
        )


class TestProtocolMixinReverseCoverage:
    """Verify implementation methods are declared in their protocol."""

    @pytest.mark.parametrize("protocol,impl", PROTOCOL_MIXIN_PAIRS)
    def test_impl_public_methods_are_declared_in_protocol(self, protocol, impl):
        proto_methods = get_all_protocol_methods(protocol)
        impl_own_methods = {
            name for name in dir(impl)
            if name.startswith(('format_', 'supports_', 'get_'))
            and name in impl.__dict__
        }
        undeclared = impl_own_methods - proto_methods
        assert not undeclared, (
            f"{impl.__name__} has undeclared methods in {protocol.__name__}: {undeclared}"
        )


class TestTheBackendOwnAnswersAreTheEffectiveOnes:
    """A backend mixin's method must resolve to a backend class.

    The other checks in this file are about the *declaration*: the mixin
    declares the method, and the protocol declares it too. This one is
    about the *resolution*. A core class that wins the MRO makes the
    backend's implementation dead code, and the answer a caller gets is
    core's rather than the backend's -- so the backend never says what it
    means about itself, and nothing else in the suite notices: the
    declaration is there either way.

    A protocol class is a declaration rather than an implementation (its
    body is ``...``), so a core class may legitimately precede it; only
    the mixins are held to this.
    """

    def test_no_backend_method_is_shadowed_by_a_core_class(self):
        mro = type(SnowflakeDialect(version=(8, 0, 0))).__mro__
        own = "rhosocial.activerecord.backend.impl.snowflake"
        shadowed = []
        for klass in mro:
            if not klass.__module__.startswith(own):
                continue
            if not klass.__name__.endswith("Mixin"):
                continue
            for name in vars(klass):
                if not name.startswith(("format_", "supports_", "get_")):
                    continue
                if not callable(vars(klass)[name]):
                    continue
                winner = next((k for k in mro if name in k.__dict__), None)
                if winner is None or winner.__module__.startswith(own):
                    continue
                shadowed.append(f"{klass.__name__}.{name} -> {winner.__name__}")
        assert not shadowed, (
            "a core class wins these backend methods, so the backend's "
            f"implementation is dead code: {shadowed}"
        )


def test_the_generated_value_mechanism_is_gone(dialect):
    """The old generated-value route was removed, not kept as a shim.

    The generated-key suggestion is the one answer this backend publishes; a
    leftover ``suggest_generated_value`` would be a second mechanism returning
    a value no production path chooses.
    """
    assert not hasattr(SnowflakeDialect, "suggest_generated_value")
    assert not hasattr(SnowflakeDialect, "SnowflakeGeneratedValueSuggestionMixin")
