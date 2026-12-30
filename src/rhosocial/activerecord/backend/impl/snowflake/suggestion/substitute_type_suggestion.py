# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/substitute_type_suggestion.py
"""Snowflake's answer to ``suggest_substitute_types``.

The mapping says, for each core concept this server genuinely cannot spell,
which class it stores instead. It lives in the suggestion package with the
other three type answers; the dialect composes it by inheriting this mixin.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.expression.types import (
    BlobType,
    DecimalType,
    JsonType,
    VarCharType,
)
from rhosocial.activerecord.backend.suggestion.definitions import (
    SubstituteTypeEntry,
    SubstituteTypeRequest,
    SubstituteTypeSuggestion,
    substitute_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_SUBSTITUTE_TYPE_REQUEST = SubstituteTypeRequest()


class SnowflakeSubstituteTypeSuggestionMixin:
    """The concept -> substitute-class mapping for this server."""

    def suggest_substitute_types(
        self, request: SubstituteTypeRequest = _DEFAULT_SUBSTITUTE_TYPE_REQUEST
    ) -> SubstituteTypeSuggestion:
        """Core types Snowflake stores some other way.

        Snowflake's numeric, string, binary, boolean, date/time and
        semi-structured concepts all have formatters of their own, so what is
        listed here is only what the dialect **genuinely has no type for** — and
        for each one, what it stores instead.  Silence would leave a caller who
        asks for one of these told "unsupported" and nothing more.

        ``array``
            Snowflake has an ``ARRAY`` type, but not core's array *container*.
            A bare Snowflake ``ARRAY`` column is the semi-structured form: its
            elements are ``VARIANT`` and their type is declared nowhere
            (``ARRAY`` reports back as ``ARRAY``, not ``ARRAY(NUMBER)``).  The
            structured form does declare an element type, and it is a different
            thing.  The suggestion is therefore Snowflake's own array.

        ``binary`` / ``varbinary``
            Snowflake has **one** byte-string type.  ``VARBINARY`` is documented
            as synonymous with ``BINARY``, so there is no fixed-length versus
            variable-length pair to preserve and no declared maximum that is
            part of the type's identity — a ``BINARY(16)`` maximum is enforced
            by the column, not by a distinct type.  The substitute is the byte
            storage this backend does have.

        ``interval``
            Snowflake has no ``INTERVAL`` type.  A time span is a ``NUMBER`` of
            units, and the unit is an argument to the function that computes the
            difference (``DATEDIFF``'s ``date_or_time_part``) rather than a
            property of a column, so the field list core's ``IntervalType``
            carries has nowhere to live.  The substitute is the exact numeric
            the value actually is.

        ``jsonb``
            Snowflake has one semi-structured type.  ``VARIANT`` serves both JSON
            documents and the binary-JSON case without a second storage, so the
            distinction has nothing to be stored in.

        ``uuid``
            **Depends on the server version.**  Snowflake added a native
            ``UUID`` data type in server release 10.2 (Jan 26-30, 2026) — "This
            release adds support for the UUID data type. The UUID data type
            stores universally unique identifiers (UUIDs)."
            https://docs.snowflake.com/en/release-notes/2026/10_2 — so from
            10.2 on, the substitute is :class:`SnowflakeUuidType`, which formats
            the real ``UUID``.  The concept stays *substituted* rather than
            formatted on both sides of that line, because the core ``uuid`` name
            itself is not a Snowflake word on either side of it; what changes is
            which storage the substitution names.

            Below 10.2 the substitute is unchanged from what this backend has
            always suggested: ``VARCHAR``, because a UUID there is a
            36-character string and ``TO_VARCHAR``/``TRY_TO_UUID`` are functions
            rather than a column type.  Note that the *value* looks identical on
            both sides — the reference page says "Snowflake drivers treat UUID
            values as text strings" and shows a ``UUID`` column selecting as
            ``f353ca91-4fc5-49f2-9b9e-304f83d11914`` — so the substitution was
            never visibly wrong at the application boundary; the storage
            underneath it was ("A UUID is a 128-bit binary value").
            https://docs.snowflake.com/en/sql-reference/data-types-uuid

        ``xml``
            Snowflake has no XML type either.  The manual is explicit that
            ``PARSE_XML`` returns an ``OBJECT`` — "the returned value is OBJECT.
            The OBJECT contains an internal representation of the XML" — so an
            XML document is stored as a structured ``OBJECT``, not as the text
            it was parsed from.  (Core's ``XmlType`` docstring table records
            ``TEXT``/``VARIANT`` for this backend; that disagrees with the
            Snowflake manual, and the manual wins.)

        ``enum``
            Snowflake has no enum type, so a model declaring one would be told
            the type is unsupported with no route forward.  The value is stored
            as VARCHAR and constrained outside the type, so VARCHAR is what the
            meaning becomes here.
        """
        from ..expression.types.types import (
            SnowflakeArrayType,
            SnowflakeObjectType,
            SnowflakeUuidType,
        )

        classes = {
            "array": SnowflakeArrayType,
            "binary": BlobType,
            "varbinary": BlobType,
            "interval": DecimalType,
            "jsonb": JsonType,
            "uuid": (
                SnowflakeUuidType if self.supports_data_type_snowflake_uuid() else VarCharType
            ),
            "xml": SnowflakeObjectType,
            "enum": VarCharType,
        }
        mapping = {
            concept: SubstituteTypeEntry.for_concept(concept, substitute)
            for concept, substitute in classes.items()
        }
        reports = type_property_reports(request.requested, request.requested)
        return substitute_type_answer(mapping, request, reports)


__all__ = ["SnowflakeSubstituteTypeSuggestionMixin"]
