# tests/rhosocial/activerecord_snowflake_test/feature/backend/protocol/test_introspection_family_split.py
"""Guard this backend against core's four-family introspection split.

Core split the single ``IntrospectionSupport`` protocol into four families and
deleted ``supports_partition_info``. This module pins the consequences that
belong to this repository, independently of the conformance matrix:

* the legacy names are gone from the constructed dialect, core's exports and
  this repository's own source and docs;
* each family class imports from its own new core module, and the old modules
  are gone;
* the partition question resolves to the surviving metadata probe, answered
  here by the Snowflake partition mixin.
"""

import importlib
import re
from pathlib import Path

import pytest

from rhosocial.activerecord.backend.dialect import protocols as dialect_protocols
from rhosocial.activerecord.backend.dialect.protocols.introspect import (
    data_profile,
    ddl_extraction,
    operational_stats,
    structure,
)
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.protocols import (
    SnowflakePartitionSupport,
)

#: Repository root: protocol/ -> backend/ -> feature/ -> test package/ ->
#: rhosocial/ -> tests/ -> root.
REPO_ROOT = Path(__file__).resolve().parents[6]

#: The legacy surface, matched as whole names so the new family names -- which
#: contain "IntrospectionSupport" as a suffix -- do not trip the scan.
LEGACY_PATTERN = re.compile(
    r"\bIntrospectionSupport\b" r"|\bAsyncIntrospectionSupport\b" r"|\bsupports_partition_info\b"
)

#: The one document that describes ``item_exists``, and the corrected
#: statements pinned verbatim. The old text claimed ``item_exists`` refused
#: kinds it simply does not query; the code answers ``False`` for those without
#: a query and keeps an empty refusal branch.
ITEM_EXISTS_DOC = REPO_ROOT / "docs" / "en_US" / "introspection" / "README.md"

PINNED_ITEM_EXISTS_STATEMENTS = (
    "`item_exists` follows core's three-case rule, classifying every `ItemKind`"
    " rather than refusing the kinds it does not query.",
    "answer `False` **without issuing a query**",
    "kinds Snowflake lacks answer `False` with no query; no kind is refused today",
)

#: The retired claims, kept so a later edit cannot restore the old behaviour
#: description in another document.
RETIRED_ITEM_EXISTS_CLAIMS = (
    "`item_exists` refuses `TYPE`",
    "other kinds refuse",
)

#: (module, protocol name) for the four families. Core deleted the async twin
#: of each family -- they divided nothing -- so one protocol names a family.
FAMILY_MODULES = [
    (structure, "StructureIntrospectionSupport"),
    (operational_stats, "OperationalStatsIntrospectionSupport"),
    (data_profile, "DataProfileIntrospectionSupport"),
    (ddl_extraction, "DdlExtractionIntrospectionSupport"),
]


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


class TestLegacyNamesAreGone:
    def test_supports_partition_info_is_absent_from_a_constructed_dialect(self, dialect):
        assert not hasattr(dialect, "supports_partition_info")

    def test_supports_partition_info_is_absent_from_every_dialect_base(self):
        for klass in SnowflakeDialect.__mro__:
            assert "supports_partition_info" not in vars(klass), (
                f"{klass.__module__}.{klass.__name__} still declares supports_partition_info"
            )

    @pytest.mark.parametrize("legacy", ["IntrospectionSupport", "AsyncIntrospectionSupport"])
    def test_the_single_protocol_names_are_not_exported(self, legacy):
        assert not hasattr(dialect_protocols, legacy)

    def test_no_source_or_doc_file_names_the_legacy_surface(self):
        offenders = []
        for relative in ("src", "docs"):
            for path in (REPO_ROOT / relative).rglob("*"):
                if path.is_dir() or "__pycache__" in path.parts:
                    continue
                if path.suffix not in {".py", ".md", ".rst", ".txt"}:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                if LEGACY_PATTERN.search(text):
                    offenders.append(str(path.relative_to(REPO_ROOT)))
        assert not offenders, f"legacy introspection names are still referenced: {offenders}"


class TestFamiliesImportFromTheirOwnModules:
    @pytest.mark.parametrize("module,protocol_name", FAMILY_MODULES)
    def test_each_family_class_comes_from_its_new_module(self, module, protocol_name):
        protocol = getattr(module, protocol_name)
        assert protocol.__module__ == module.__name__
        assert getattr(dialect_protocols, protocol_name) is protocol

    def test_no_async_twin_survives(self):
        """The async twins were deleted from core; none is re-exported here."""
        twins = [
            name
            for name in dir(dialect_protocols)
            if name.startswith("Async") and name.endswith("IntrospectionSupport")
        ]
        assert not twins, twins

    def test_the_family_modules_are_the_new_introspect_modules(self):
        expected = {
            structure: ".introspect.structure",
            operational_stats: ".introspect.operational_stats",
            data_profile: ".introspect.data_profile",
            ddl_extraction: ".introspect.ddl_extraction",
        }
        for module, suffix in expected.items():
            assert module.__name__.endswith(suffix), module.__name__

    @pytest.mark.parametrize("legacy", ["introspection", "async_introspection"])
    def test_the_old_single_protocol_module_is_gone(self, legacy):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(
                "rhosocial.activerecord.backend.dialect.protocols.introspect." + legacy
            )


class TestPartitionQuestionResolvesToTheMetadataProbe:
    def test_the_metadata_probe_is_the_surviving_partition_switch(self, dialect):
        assert dialect.supports_partition_metadata_introspection() is False

    def test_core_declares_the_metadata_probe_on_its_partition_protocol(self):
        own = vars(dialect_protocols.PartitionSupport)
        assert "supports_partition_metadata_introspection" in own
        assert "supports_partition_info" not in own

    def test_the_dialect_satisfies_the_partition_protocol(self, dialect):
        assert isinstance(dialect, dialect_protocols.PartitionSupport)

    def test_this_backend_answers_the_metadata_probe_itself(self, dialect):
        winner = next(
            klass
            for klass in type(dialect).__mro__
            if "supports_partition_metadata_introspection" in vars(klass)
        )
        assert winner.__module__.endswith("snowflake.mixins.partition")
        assert winner.__name__ == "SnowflakePartitionMixin"

    def test_the_snowflake_partition_protocol_names_no_legacy_switch(self):
        own = vars(SnowflakePartitionSupport)
        assert "supports_external_table_partitioning" in own
        assert "supports_partition_info" not in own


class TestItemExistsDocsMatchTheCode:
    """Pin the corrected ``item_exists`` documentation.

    Chosen mechanism: **pin the corrected sentences verbatim**, rather than
    forbidding an ``item_exists`` + ``refuse`` co-occurrence on one line. The
    document's paragraphs are single long lines, and the honest corrected text
    does mention refusal (the third, intentionally empty branch) and lists the
    kinds Snowflake lacks on the same line, so a co-occurrence rule would need
    an allow-list of exactly the sentences it is meant to protect. Pinning the
    statements -- plus asserting the retired claims are gone -- tests the claim
    itself and names what is missing when it fails.
    """

    def test_the_corrected_classification_is_pinned(self):
        text = ITEM_EXISTS_DOC.read_text(encoding="utf-8")
        missing = [s for s in PINNED_ITEM_EXISTS_STATEMENTS if s not in text]
        assert not missing, f"item_exists doc statement(s) missing: {missing}"

    def test_no_document_claims_item_exists_refuses_kinds(self):
        offenders = []
        for path in (REPO_ROOT / "docs").rglob("*.md"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for claim in RETIRED_ITEM_EXISTS_CLAIMS:
                if claim in text:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}: {claim!r}")
        assert not offenders, f"docs still claim item_exists refuses kinds: {offenders}"

