# src/rhosocial/activerecord/backend/impl/snowflake/mixins/data_type_suggestions.py
"""Compatibility home for Snowflake's suggested data types.

The two answers moved into the suggestion namespace:
:mod:`..suggestion.data_type_suggestion` owns ``suggest_data_types`` and
:mod:`..suggestion.specific_data_type_suggestion` owns ``suggest_specific_data_types``.
This module keeps the two things a caller may still import by this path -- the
table constant, with its per-entry evidence, and the aggregate mixin the dialect
uses as a base -- and declares **no method** of its own. Every method reachable
through the aggregate has its ``__module__`` in one of those two modules.

Each call returns a **fresh dict** whose values are this module's read-only
templates; the derivation binds a dialect on a copy of the single entry it uses.
"""
from __future__ import annotations

import datetime
import decimal
import enum
import uuid
from typing import Any, Dict, Optional

from rhosocial.activerecord.backend.adapters import (
    AwareDatetime,
    BitString,
    Geometry,
    IPAddress,
    MacAddress,
    Multirange,
    Range,
    Vector,
)
from rhosocial.activerecord.backend.expression.types import (
    BlobType,
    BooleanType,
    DateType,
    DecimalType,
    DoubleType,
    IntegerType,
    TextType,
    TimeType,
    TimestampTzType,
    VarCharType,
)
from ..expression.types.types import (
    SnowflakeArrayType,
    SnowflakeGeometryType,
    SnowflakeTimestampNtzType,
    SnowflakeVariantType,
)
from ..suggestion.data_type_suggestion import SnowflakeDataTypeSuggestionMixin
from ..suggestion.specific_data_type_suggestion import (
    SnowflakeSpecificDataTypeSuggestionMixin,
)

#: Snowflake's suggested declaration per framework-modelled Python type.
SNOWFLAKE_DATA_TYPE_SUGGESTIONS: Dict[Any, Optional[Any]] = {
    bool: BooleanType(),
    int: IntegerType(),
    float: DoubleType(),
    # A bare DecimalType renders NUMBER(38, 0), which truncates every fraction
    # a Python Decimal may carry. Suggest a scale so an inferred column keeps
    # the value the writer supplied, as the other backends' default does.
    decimal.Decimal: DecimalType(precision=38, scale=9),
    # TEXT and VARCHAR are the same storage here; the concept stays TEXT and
    # renders at Snowflake's own default width.
    str: TextType(),
    bytes: BlobType(),
    bytearray: BlobType(),
    datetime.date: DateType(),
    datetime.time: TimeType(),
    # An instant: the offset travels with the value, so the TZ spelling is the
    # one that keeps the instant across sessions. Millisecond precision matches
    # the framework default and renders through format_data_type_timestamptz.
    AwareDatetime: TimestampTzType(precision=3),
    # Millisecond precision is what the framework's datetime carries; Snowflake
    # accepts 0-9 fractional-second digits.
    datetime.datetime: SnowflakeTimestampNtzType(precision=3),
    # No INTERVAL type: the value's text form is the carrier.
    datetime.timedelta: TextType(),
    # No UUID type before server 10.2; the native one is version-gated, so the
    # 36-character form is the suggestion that renders everywhere.
    uuid.UUID: VarCharType(length=36),
    # One semi-structured type serves every document format.
    dict: SnowflakeVariantType(),
    # Native ARRAY, with the element type declared by the column rather than
    # by the annotation.
    list: SnowflakeArrayType(),
    tuple: SnowflakeArrayType(),
    set: SnowflakeArrayType(),
    frozenset: SnowflakeArrayType(),
    enum.Enum: VarCharType(length=255),
    # -- Complex families ------------------------------------------------
    # GEOMETRY untyped: the column decides the shape (and GEOGRAPHY vs
    # GEOMETRY decides the datum).
    Geometry: SnowflakeGeometryType(),
    # A dimension is column policy; the adapter's text form round-trips.
    Vector: TextType(),
    # BIT(n) needs a width the annotation does not carry; digits as text.
    BitString: TextType(),
    # The element type is column policy; the adapter writes the literal text.
    Range: TextType(),
    Multirange: TextType(),
    # The ISO textual spelling (aa:bb:cc:dd:ee:ff) is 17 characters wide.
    MacAddress: VarCharType(length=17),
    # Canonical IPv4/IPv6 text is at most 45 characters (39 for IPv6 plus the
    # IPv4-mapped prefix); Snowflake has no native IP type.
    IPAddress: VarCharType(length=45),
}


class SnowflakeDataTypeSuggestionsMixin(
    SnowflakeDataTypeSuggestionMixin,
    SnowflakeSpecificDataTypeSuggestionMixin,
):
    """Compatibility aggregate: both data-type answers behind the old name."""


__all__ = [
    "SNOWFLAKE_DATA_TYPE_SUGGESTIONS",
    "SnowflakeDataTypeSuggestionsMixin",
]
