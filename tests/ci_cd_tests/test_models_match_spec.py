"""Tests that the models match the committed copy of the Škoda public API spec.

When the library targets a new API version, replace tests/myskoda-public-api.yaml
with the published spec of that version and bump TARGET_API_VERSION; the tests
then list what the models miss.
"""

from enum import Enum
from pathlib import Path
import re
import types
from typing import Any, Union, get_args, get_origin

from pydantic import BaseModel
from pydantic.fields import FieldInfo
import pytest
import yaml

from skoda_public_api.models.active_ventilation import ActiveVentilation
from skoda_public_api.models.air_conditioning import AirConditioning, WindowHeating
from skoda_public_api.models.auxiliary_heating import AuxiliaryHeating
from skoda_public_api.models.charging import (
    BatteryStatus,
    Charging,
    ChargingSettings,
    ChargingStatus,
)
from skoda_public_api.models.charging_profiles import (
    ChargingProfile,
    ChargingProfiles,
    ChargingProfileSettings,
    ChargingTime,
    CurrentVehiclePositionProfile,
    MinBatteryStateOfCharge,
    Timer,
)
from skoda_public_api.models.common import TargetTemperature, VehicleError
from skoda_public_api.models.configurations import (
    ChargeModeConfiguration,
    ChargingCurrentConfiguration,
    ChargingLimitConfiguration,
    ConfigurationTargetTemperature,
    StartAirConditioningConfiguration,
    StartAuxiliaryHeatingConfiguration,
)
from skoda_public_api.models.driving_range import EngineRange, FuelStatus
from skoda_public_api.models.parking_position import ParkingPosition
from skoda_public_api.models.problem_details import ProblemDetails
from skoda_public_api.models.vehicle import (
    Odometer,
    VehicleDependentParameter,
    VehicleObject,
    VehicleOperation,
    VehicleResponse,
)
from skoda_public_api.models.vehicle_status import (
    OverallVehicleStatus,
    VehicleStatus,
    VehicleStatusDetail,
)

TARGET_API_VERSION = "1.3.0"

SPEC = yaml.safe_load(
    (Path(__file__).parents[1] / "myskoda-public-api.yaml").read_text(encoding="utf-8")
)
SCHEMAS: dict[str, dict[str, Any]] = SPEC["components"]["schemas"]

# The models implementing each object schema in components.schemas. Inline
# object schemas are checked against the model of the field that holds them.
SCHEMA_MODELS: dict[str, tuple[type[BaseModel], ...]] = {
    "VehicleResponse": (VehicleResponse,),
    "Vehicle": (VehicleObject,),
    "VehicleStatus": (VehicleStatus,),
    "OverallVehicleStatus": (OverallVehicleStatus,),
    "VehicleStatusDetail": (VehicleStatusDetail,),
    "Odometer": (Odometer,),
    "FuelStatus": (FuelStatus,),
    "EngineRange": (EngineRange,),
    "AirConditioning": (AirConditioning,),
    "AuxiliaryHeating": (AuxiliaryHeating,),
    "ActiveVentilation": (ActiveVentilation,),
    "TargetTemperature": (TargetTemperature, ConfigurationTargetTemperature),
    "WindowHeating": (WindowHeating,),
    "StartAirConditioningConfiguration": (StartAirConditioningConfiguration,),
    "StartAuxiliaryHeatingConfiguration": (StartAuxiliaryHeatingConfiguration,),
    "Charging": (Charging,),
    "ChargingStatus": (ChargingStatus,),
    "BatteryStatus": (BatteryStatus,),
    "ChargingSettings": (ChargingSettings,),
    "ChargingCurrent": (ChargingCurrentConfiguration,),
    "ChargingLimit": (ChargingLimitConfiguration,),
    "ChargeMode": (ChargeModeConfiguration,),
    "ChargingProfiles": (ChargingProfiles,),
    "ChargingProfile": (ChargingProfile,),
    "CurrentVehiclePositionProfile": (CurrentVehiclePositionProfile,),
    "ChargingProfileSettings": (ChargingProfileSettings,),
    "MinBatteryStateOfCharge": (MinBatteryStateOfCharge,),
    "ChargingTime": (ChargingTime,),
    "Timer": (Timer,),
    "ParkingPosition": (ParkingPosition,),
    "VehicleOperation": (VehicleOperation,),
    "VehicleDependentParameter": (VehicleDependentParameter,),
    "VehicleError": (VehicleError,),
    "ProblemDetail": (ProblemDetails,),
}

# Fields whose required flag deliberately differs from the spec, and why.
REQUIRED_EXCEPTIONS: dict[tuple[type[BaseModel], str], str] = {
    (VehicleObject, "vin"): "Optional in the spec, but every response is for the "
    "VIN in the request path, and callers rely on it being a str.",
    (ChargingProfile, "timers"): "Responses can carry null; it is read as no timers "
    "and always sent as a list.",
    (VehicleOperation, "vehicleDependentParameters"): "API versions before 1.2.0 "
    "do not report it.",
    (VehicleOperation, "requiresSpin"): "API versions before 1.3.0 do not report it.",
    (ConfigurationTargetTemperature, "unit"): "Request model: defaults to CELSIUS, "
    "which is always sent.",
}


def _classes(annotation: Any) -> list[Any]:
    """Return the types in an annotation, unwrapping unions and lists."""
    if get_origin(annotation) in (Union, types.UnionType, list):
        return [cls for arg in get_args(annotation) for cls in _classes(arg)]
    return [annotation]


def _subclasses(annotation: Any, base: type) -> list[type]:
    return [
        cls
        for cls in _classes(annotation)
        if isinstance(cls, type) and issubclass(cls, base)
    ]


def _fields_by_alias(model: type[BaseModel]) -> dict[str, FieldInfo]:
    return {field.alias or name: field for name, field in model.model_fields.items()}


def _schema_cases() -> list[Any]:
    """Pair each object schema, including inline ones, with its models."""
    cases = []

    def add(label: str, schema: dict[str, Any], model: type[BaseModel]) -> None:
        cases.append(pytest.param(schema, model, id=f"{model.__name__}({label})"))
        fields = _fields_by_alias(model)
        for name, prop in schema.get("properties", {}).items():
            inline = prop.get("items", prop)
            if "properties" in inline and name in fields:
                for nested in _subclasses(fields[name].annotation, BaseModel):
                    add(f"{label}.{name}", inline, nested)

    for schema_name, models in SCHEMA_MODELS.items():
        for model in models:
            add(schema_name, SCHEMAS[schema_name], model)
    return cases


SCHEMA_CASES = _schema_cases()

_VALUES_INTRO = re.compile(r"(?:Possible|Allowed)\s+values?\s+(?:is|are):?")


def _documented_values(prop: dict[str, Any]) -> set[str] | None:
    """Return the values a string property documents, or None if it lists none.

    The spec lists most values in the description rather than as an enum, as
    "Possible values are:" followed by "* VALUE - meaning" bullets, and a few
    inline, as in "Possible value is OPEN, CLOSED, UNKNOWN or UNSUPPORTED."
    """
    if enum := prop.get("items", prop).get("enum"):
        return set(enum)
    description = prop.get("description", "")
    intro = _VALUES_INTRO.search(description)
    if intro is None:
        return None
    rest = description[intro.end() :]
    if rest.startswith("\n"):
        values = set()
        # The bullets end at the first line that is not indented.
        for line in rest.splitlines()[1:]:
            if not line[:1].isspace():
                break
            if bullet := re.match(r"\s*\*\s+(\w+)", line):
                values.add(bullet[1])
        return values
    sentence = re.split(r"\.(?:\s|$)", rest, maxsplit=1)[0]
    return set(re.findall(r"\b(?:[A-Z][A-Z0-9_]+|\d+)\b", sentence))


def test_spec_is_the_targeted_version() -> None:
    assert SPEC["info"]["version"] == TARGET_API_VERSION


def test_every_object_schema_has_a_model() -> None:
    object_schemas = {
        name for name, schema in SCHEMAS.items() if schema.get("type") == "object"
    }
    assert object_schemas - SCHEMA_MODELS.keys() == set()


@pytest.mark.parametrize(("schema", "model"), SCHEMA_CASES)
def test_fields_match_spec(schema: dict[str, Any], model: type[BaseModel]) -> None:
    """Each spec property has a field of the model, and no field is not in the spec."""
    properties = schema.get("properties", {})
    fields = _fields_by_alias(model)

    assert {
        "missing in model": sorted(properties.keys() - fields.keys()),
        "not in spec": sorted(fields.keys() - properties.keys()),
    } == {"missing in model": [], "not in spec": []}

    for name, prop in properties.items():
        ref = prop.get("items", prop).get("$ref", "").rsplit("/", 1)[-1]
        if ref in SCHEMA_MODELS:
            used = _subclasses(fields[name].annotation, BaseModel)
            assert set(used) & set(SCHEMA_MODELS[ref]), (
                f"{name} is a {ref}, but the model uses {used}"
            )


@pytest.mark.parametrize(("schema", "model"), SCHEMA_CASES)
def test_required_fields_match_spec(
    schema: dict[str, Any], model: type[BaseModel]
) -> None:
    """Required properties are required fields; optional ones have a default."""
    spec_required = set(schema.get("required", []))
    fields = _fields_by_alias(model)

    wrong = {
        name: "required in spec" if name in spec_required else "optional in spec"
        for name in schema.get("properties", {}).keys() & fields.keys()
        if (name in spec_required) != fields[name].is_required()
        and (model, name) not in REQUIRED_EXCEPTIONS
    }
    stale_exceptions = [
        name
        for exception_model, name in REQUIRED_EXCEPTIONS
        if exception_model is model
        and (name in spec_required) == fields[name].is_required()
    ]

    assert wrong == {}
    assert stale_exceptions == []


@pytest.mark.parametrize(("schema", "model"), SCHEMA_CASES)
def test_enum_values_match_spec(schema: dict[str, Any], model: type[BaseModel]) -> None:
    """Each value the spec documents for a property exists in the field's enum."""
    fields = _fields_by_alias(model)
    missing = {}
    for name, prop in schema.get("properties", {}).items():
        documented = _documented_values(prop)
        assert documented != set(), f"{name}: could not parse its documented values"
        if documented is None or name not in fields:
            continue
        for enum in _subclasses(fields[name].annotation, Enum):
            if absent := documented - {member.value for member in enum}:
                missing[f"{name} ({enum.__name__})"] = sorted(absent)

    assert missing == {}
