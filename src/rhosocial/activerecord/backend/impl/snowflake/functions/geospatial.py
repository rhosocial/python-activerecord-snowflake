# src/rhosocial/activerecord/backend/impl/snowflake/functions/geospatial.py
"""Snowflake geospatial (GEOGRAPHY/GEOMETRY) function factories."""

from typing import Union, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases import BaseExpression
from rhosocial.activerecord.backend.expression.column_types import Column
from rhosocial.activerecord.backend.expression.functions import FunctionCall
from rhosocial.activerecord.backend.expression.value_types import Parameter

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


def _to_expr(dialect: "SQLDialectBase", expr: Union[str, "BaseExpression"]):
    if isinstance(expr, BaseExpression):
        return expr
    return Column(dialect, expr)


def st_make_point(
    dialect: "SQLDialectBase",
    longitude: Union[float, str, "BaseExpression"],
    latitude: Union[float, str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_MAKEPOINT function call.

    Creates a GEOGRAPHY point from longitude and latitude.
    """
    lon = (_to_expr(dialect, longitude) if isinstance(longitude, BaseExpression)
           else Parameter(dialect, longitude))
    lat = (_to_expr(dialect, latitude) if isinstance(latitude, BaseExpression)
           else Parameter(dialect, latitude))
    return FunctionCall(dialect, "ST_MAKEPOINT", lon, lat)


def st_distance(
    dialect: "SQLDialectBase",
    geo1: Union[str, "BaseExpression"],
    geo2: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_DISTANCE function call.

    Returns the distance between two GEOGRAPHY or GEOMETRY objects in meters.
    """
    return FunctionCall(
        dialect, "ST_DISTANCE", _to_expr(dialect, geo1), _to_expr(dialect, geo2)
    )


def st_within(
    dialect: "SQLDialectBase",
    geo1: Union[str, "BaseExpression"],
    geo2: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_WITHIN function call.

    Returns True if geo1 is completely within geo2.
    """
    return FunctionCall(
        dialect, "ST_WITHIN", _to_expr(dialect, geo1), _to_expr(dialect, geo2)
    )


def st_contains(
    dialect: "SQLDialectBase",
    geo1: Union[str, "BaseExpression"],
    geo2: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_CONTAINS function call.

    Returns True if geo1 completely contains geo2.
    """
    return FunctionCall(
        dialect, "ST_CONTAINS", _to_expr(dialect, geo1), _to_expr(dialect, geo2)
    )


def st_intersects(
    dialect: "SQLDialectBase",
    geo1: Union[str, "BaseExpression"],
    geo2: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_INTERSECTS function call.

    Returns True if geo1 and geo2 intersect.
    """
    return FunctionCall(
        dialect, "ST_INTERSECTS", _to_expr(dialect, geo1), _to_expr(dialect, geo2)
    )


def st_as_text(
    dialect: "SQLDialectBase",
    geo: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_ASTEXT function call.

    Returns the WKT (Well-Known Text) representation of a geometry.
    """
    return FunctionCall(dialect, "ST_ASTEXT", _to_expr(dialect, geo))


def st_as_geojson(
    dialect: "SQLDialectBase",
    geo: Union[str, "BaseExpression"],
) -> "FunctionCall":
    """Create ST_ASGEOJSON function call.

    Returns the GeoJSON representation of a geometry.
    """
    return FunctionCall(dialect, "ST_ASGEOJSON", _to_expr(dialect, geo))