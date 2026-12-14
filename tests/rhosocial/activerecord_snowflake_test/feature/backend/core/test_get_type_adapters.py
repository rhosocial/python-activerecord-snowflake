# tests/rhosocial/activerecord_snowflake_test/feature/backend/core/test_get_type_adapters.py
"""DB-free tests for the Snowflake backends' type adapter inventory.

No Snowflake account is contacted: the inventory is built from the adapter
registry both backends fill in ``__init__``, so bare, unconnected instances are
enough to exercise it.
"""

from typing import Tuple

import pytest

from rhosocial.activerecord.backend.adapters import IPAddress
from rhosocial.activerecord.backend.impl.snowflake.adapters import (
    SnowflakeArrayAdapter,
    SnowflakeIPAddressAdapter,
    SnowflakeVariantAdapter,
)
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)
from rhosocial.activerecord.backend.impl.snowflake.backend.backend import (
    SnowflakeBackend,
)
from rhosocial.activerecord.backend.type_adapter import (
    SQLTypeAdapter,
    TypeAdapterCatalogProtocol,
)


def _class_key(adapter: SQLTypeAdapter) -> Tuple[str, str]:
    """Identify an adapter by class, not by instance."""
    adapter_cls = type(adapter)
    return (adapter_cls.__module__, adapter_cls.__qualname__)


@pytest.fixture(
    params=[SnowflakeBackend, AsyncSnowflakeBackend],
    ids=["sync", "async"],
)
def backend(request):
    """An unconnected backend of the requested flavour."""
    return request.param(account="demo", user="demo", password="demo", database="demo")


def test_backend_implements_the_catalog_protocol(backend):
    assert isinstance(backend, TypeAdapterCatalogProtocol)


def test_inventory_is_a_non_empty_list_of_adapters(backend):
    adapters = backend.get_type_adapters()

    assert isinstance(adapters, list)
    assert adapters, "Snowflake registers adapters, so the inventory is not empty"
    assert all(isinstance(adapter, SQLTypeAdapter) for adapter in adapters)


def test_inventory_is_unique_by_adapter_class(backend):
    keys = [_class_key(adapter) for adapter in backend.get_type_adapters()]

    assert len(keys) == len(set(keys)), "an adapter class must appear only once"
    assert keys == sorted(keys), "the inventory is sorted by (module, qualname)"


def test_inventory_order_is_deterministic_and_fresh(backend):
    first = backend.get_type_adapters()
    second = backend.get_type_adapters()

    assert first is not second, "every call must return a new list"
    assert [_class_key(adapter) for adapter in second] == [
        _class_key(adapter) for adapter in first
    ]

    first.append(object())  # must not leak into the backend's state
    assert [_class_key(adapter) for adapter in backend.get_type_adapters()] == [
        _class_key(adapter) for adapter in second
    ]


def test_inventory_includes_the_snowflake_specific_adapters(backend):
    adapters = backend.get_type_adapters()

    assert any(isinstance(adapter, SnowflakeVariantAdapter) for adapter in adapters)
    assert any(isinstance(adapter, SnowflakeArrayAdapter) for adapter in adapters)


def test_default_adapter_suggestions_is_unchanged(backend):
    assert callable(backend.suggest_data_adapters)
    assert backend.suggest_data_adapters().table
    assert backend.suggest_specific_data_adapters().table == {}


def test_suggest_data_adapters_maps_ipaddress_to_text(backend):
    entry = backend.suggest_data_adapters().table.get(IPAddress)

    assert entry is not None
    adapter, target_type = entry.value
    assert target_type is str
    assert isinstance(adapter, SnowflakeIPAddressAdapter)

    address = IPAddress.parse("2001:db8::1")
    encoded = adapter.to_database(address, str)
    assert encoded == "2001:db8::1"
    assert adapter.from_database(encoded, IPAddress) == address
