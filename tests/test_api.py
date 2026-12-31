"""Tests for the requests the NextEnergy client sends."""

from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.nextenergy.api import (
    _CONTRACT,
    _LOGIN,
    _PRICES,
    _PROPOSITION,
    NextEnergyClient,
    NextEnergyError,
)
from custom_components.nextenergy.const import COST_LEVEL_TOTAL

DAY = date(2027, 1, 1)
PROPOSITION = {"Electricity": {"PropositionTypeId": "DYN", "Price": "0.01"}, "Gas": {"Price": "0.03"}}


def make_client(proposition) -> NextEnergyClient:
    client = NextEnergyClient(MagicMock(), "user", "secret")
    client._load_versions = AsyncMock()
    client._csrf_token_from_cookie = MagicMock(return_value="token")
    point = {"Label": "23", "Value": "0.17", "SeriesName": "Electricity"}
    responses = {
        _LOGIN: {"data": {}},
        _CONTRACT: {"data": {"List": {"List": [{"Contract": {"Id": "42"}}]}}},
        _PROPOSITION: {"data": {"OutContractProposition": proposition}},
        _PRICES: {"data": {"DataPoints": {"List": [point]}, "HasGasPrice": False}},
    }
    client._call = AsyncMock(side_effect=lambda endpoint, body: responses[endpoint])
    return client


async def test_prices_are_requested_with_the_contract_tariff() -> None:
    client = make_client(PROPOSITION)
    prices = await client.get_day_prices(DAY, COST_LEVEL_TOTAL)
    assert prices.electricity == [(23, 0.17)]

    calls = {call.args[0]: call.args[1] for call in client._call.call_args_list}
    assert calls[_PROPOSITION]["screenData"]["variables"] == {"ContractInfo": {"ContractId": "42"}}
    assert calls[_PROPOSITION]["clientVariables"]["PriceDate"] == "2027-01-01"
    # Without the tariff the server returns generic, non-contract prices.
    assert calls[_PRICES]["screenData"]["variables"]["ContractProposition"] == PROPOSITION


async def test_missing_tariff_is_an_error() -> None:
    client = make_client({"Electricity": {"PropositionTypeId": "", "Price": "0"}})
    with pytest.raises(NextEnergyError):
        await client.get_day_prices(DAY, COST_LEVEL_TOTAL)
    assert _PRICES not in [call.args[0] for call in client._call.call_args_list]


async def test_api_version_may_contain_base64_characters() -> None:
    client = NextEnergyClient(MagicMock(), "user", "secret")
    client._get_json = AsyncMock(return_value={"manifest": {"versionToken": "v"}})
    client._get_text = AsyncMock(return_value=f'"{_PROPOSITION.action}", "{_PROPOSITION.path}", "a+b/c_d-e"')
    await client._load_versions()
    assert client._api_versions[_PROPOSITION.action] == "a+b/c_d-e"
