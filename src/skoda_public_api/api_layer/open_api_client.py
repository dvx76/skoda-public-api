from collections.abc import Awaitable
from typing import Any

from aiohttp import ClientSession

from ..models.active_ventilation import ActiveVentilation
from ..models.air_conditioning import AirConditioning
from ..models.auxiliary_heating import AuxiliaryHeating
from ..models.charging import Charging
from ..models.charging_profiles import ChargingProfile, ChargingProfiles
from ..models.configurations import (
    CHARGING_CURRENTS_AMPERE,
    ChargeModeConfiguration,
    ChargingCurrentConfiguration,
    ChargingLimitConfiguration,
    ConfigurationTargetTemperature,
    StartAirConditioningConfiguration,
    StartAuxiliaryHeatingConfiguration,
)
from ..models.driving_range import FuelStatus
from ..models.enums import ChargeMode, MaxChargeCurrentAcState
from ..models.parking_position import ParkingPosition
from ..models.vehicle import Odometer, VehicleResponse
from ..models.vehicle_status import VehicleStatus
from .const import PRODUCTION_BASE_URL
from .rest_api import CommandEndpointResult, SkodaRestAPI


class OpenAPIClient:
    """Async client for the Škoda Open API that returns parsed Pydantic models.

    Each ``get_*`` method except ``get_vehicle()`` requests one section of
    ``GET /api/v1/vehicles/{vin}`` and returns ``None`` when the response leaves
    that section out: the vehicle does not support it, or the API could not
    retrieve it this time. The response then lists a ``*_UNSUPPORTED`` or
    ``*_UNAVAILABLE`` error in ``VehicleResponse.errors``, which only
    ``get_vehicle()`` returns.

    Commands return a :class:`CommandEndpointResult` with the response status
    and headers. Every method raises an :class:`OpenApiError` subclass when the
    request fails or times out, or when a ``get_*`` response does not match its
    model. After each successful request, ``last_headers`` holds its response
    headers (lower-case names), which the rate limit and API key properties read.
    """

    def __init__(
        self, api_key: str, session: ClientSession, base_url: str = PRODUCTION_BASE_URL
    ) -> None:
        self.rest_api = SkodaRestAPI(
            api_key=api_key, session=session, base_url=base_url
        )
        self.last_headers: dict[str, Any] = {}

    @property
    def api_key_expires_at(self) -> str | None:
        """Expiration timestamp of the API key from the last response, or None."""
        return self.last_headers.get("x-api-key-expires-at")

    @property
    def rate_limit_remaining(self) -> int | None:
        """Requests left in the quota window from the last response, or None."""
        val = self.last_headers.get("ratelimit-remaining")
        return int(val) if val is not None else None

    @property
    def rate_limit_reset(self) -> int | None:
        """Seconds until the quota window resets from the last response, or None."""
        val = self.last_headers.get("ratelimit-reset")
        return int(val) if val is not None else None

    async def get_vehicle(
        self, vin: str, include: list[str] | None = None
    ) -> VehicleResponse:
        """Return the whole vehicle response, including its ``errors``.

        ``include`` limits the response to the named sections, such as
        ``["charging"]``; the ``vin`` is always returned. Without it the
        response holds every section the vehicle supports, and unsupported
        sections are simply absent: ``*_UNSUPPORTED`` errors are only reported
        for sections named in ``include``.
        """
        endpoint_result = await self.rest_api.get_vehicle(vin, include=include)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_vehicle_status(self, vin: str) -> VehicleStatus | None:
        """Return the lock, door, window and light status, or None if left out."""
        endpoint_result = await self.rest_api.get_vehicle_status(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_air_conditioning(self, vin: str) -> AirConditioning | None:
        """Return the vehicle's air conditioning state, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_air_conditioning(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_parking_positions(self, vin: str) -> ParkingPosition | None:
        """Return the vehicle's parking position, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_parking_positions(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_auxiliary_heating(self, vin: str) -> AuxiliaryHeating | None:
        """Return the vehicle's auxiliary heating state, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_auxiliary_heating(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_odometer(self, vin: str) -> Odometer | None:
        """Return the vehicle's odometer reading, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_odometer(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_charging(self, vin: str) -> Charging | None:
        """Return the vehicle's charging state and settings, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_charging(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_active_ventilation(self, vin: str) -> ActiveVentilation | None:
        """Return the vehicle's active ventilation state, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_active_ventilation(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_fuel_status(self, vin: str) -> FuelStatus | None:
        """Return the vehicle's fuel and battery levels and driving range, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_fuel_status(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_charging_profiles(self, vin: str) -> ChargingProfiles | None:
        """Return the vehicle's charging profiles, or None if the response leaves it out."""
        endpoint_result = await self.rest_api.get_charging_profiles(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def _send_command(
        self, command: Awaitable[CommandEndpointResult]
    ) -> CommandEndpointResult:
        """Send a command and keep its response headers, like the GET methods do."""
        result = await command
        self.last_headers = result.headers
        return result

    async def start_air_conditioning(
        self,
        vin: str,
        temperature: float | None = None,
        unit: str = "CELSIUS",
        without_external_power: bool = True,
    ) -> CommandEndpointResult:
        """Starts the air conditioning for the vehicle with the given VIN.

        Without a temperature, the vehicle uses its last set target temperature.
        """
        temp_obj = None
        if temperature is not None:
            temp_obj = ConfigurationTargetTemperature(
                value=temperature,
                unit=unit,
            )

        config = StartAirConditioningConfiguration(
            target_temperature=temp_obj,
            air_conditioning_without_external_power=without_external_power,
        )
        return await self._send_command(
            self.rest_api.start_air_conditioning(vin, config)
        )

    async def stop_air_conditioning(self, vin: str) -> CommandEndpointResult:
        """Stops the air conditioning of the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.stop_air_conditioning(vin))

    async def start_auxiliary_heating(
        self,
        vin: str,
        spin: str,
        duration_in_seconds: int = 120,
        start_mode: str | None = None,
        target_temperature: float | None = None,
        unit: str = "CELSIUS",
    ) -> CommandEndpointResult:
        """Starts the auxiliary heating for the vehicle with the given VIN.

        ``start_mode`` and ``target_temperature`` are vehicle-dependent: pass them
        only when ``VehicleResponse.supported_parameters()`` lists them for
        ``startAuxiliaryHeating``. Left out, the vehicle uses its own settings.
        """
        temp_obj = None
        if target_temperature is not None:
            temp_obj = ConfigurationTargetTemperature(
                value=target_temperature,
                unit=unit,
            )

        config = StartAuxiliaryHeatingConfiguration(
            spin=spin,
            duration_in_seconds=duration_in_seconds,
            start_mode=start_mode,
            target_temperature=temp_obj,
        )
        return await self._send_command(
            self.rest_api.start_auxiliary_heating(vin, config)
        )

    async def stop_auxiliary_heating(self, vin: str) -> CommandEndpointResult:
        """Stops the auxiliary heating of the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.stop_auxiliary_heating(vin))

    async def start_active_ventilation(self, vin: str) -> CommandEndpointResult:
        """Starts the active ventilation for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.start_active_ventilation(vin))

    async def stop_active_ventilation(self, vin: str) -> CommandEndpointResult:
        """Stops the active ventilation of the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.stop_active_ventilation(vin))

    async def start_charging(self, vin: str) -> CommandEndpointResult:
        """Starts the charging process for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.start_charging(vin))

    async def stop_charging(self, vin: str) -> CommandEndpointResult:
        """Stops the charging process for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.stop_charging(vin))

    async def set_charge_limit(self, vin: str, limit: int) -> CommandEndpointResult:
        """Sets the maximum charging limit in percent for the vehicle with the given VIN.

        Vehicles typically accept values between 50 and 100 in steps of 10.
        """
        config = ChargingLimitConfiguration(target_state_of_charge_in_percent=limit)
        return await self._send_command(self.rest_api.set_charging_limit(vin, config))

    async def set_charging_current(
        self, vin: str, ampere: int
    ) -> CommandEndpointResult:
        """Sets the maximum charging current in ampere (5, 10, 13 or 32) for the vehicle with the given VIN.

        Only for vehicles that list ``maxChargingCurrentAmpere`` in the
        ``vehicleDependentParameters`` of their ``setChargingCurrent`` operation;
        the others take ``set_charging_current_reduced()``. Raises ``ValueError``
        for any other value, before sending the request.
        """
        if ampere not in CHARGING_CURRENTS_AMPERE:
            raise ValueError(
                f"Charging current must be one of {CHARGING_CURRENTS_AMPERE}, got {ampere}"
            )
        config = ChargingCurrentConfiguration(max_charging_current_ampere=ampere)
        return await self._send_command(self.rest_api.set_charging_current(vin, config))

    async def set_charging_current_reduced(
        self, vin: str, reduced: bool
    ) -> CommandEndpointResult:
        """Sets the charging current to REDUCED (True) or MAXIMUM (False) for the vehicle with the given VIN.

        Only for vehicles that list ``chargingCurrent`` in the
        ``vehicleDependentParameters`` of their ``setChargingCurrent`` operation;
        the others take ``set_charging_current()``.
        """
        config = ChargingCurrentConfiguration(
            charging_current=MaxChargeCurrentAcState.REDUCED
            if reduced
            else MaxChargeCurrentAcState.MAXIMUM
        )
        return await self._send_command(self.rest_api.set_charging_current(vin, config))

    async def set_charge_mode(
        self, vin: str, mode: ChargeMode
    ) -> CommandEndpointResult:
        """Sets the charge mode for the vehicle with the given VIN.

        The modes a vehicle offers are reported in
        ``Charging.settings.available_charge_modes``. Raises ``ValueError`` for
        ``ChargeMode.UNKNOWN``, before sending the request.
        """
        if mode is ChargeMode.UNKNOWN:
            raise ValueError(f"Unknown charge mode: {mode}")
        config = ChargeModeConfiguration(charge_mode=mode)
        return await self._send_command(self.rest_api.set_charge_mode(vin, config))

    async def update_charging_profile(
        self, vin: str, profile: ChargingProfile
    ) -> CommandEndpointResult:
        """Updates a charging profile of the vehicle with the given VIN.

        The vehicle applies the profile as a whole, so pass the complete profile
        as returned by ``get_charging_profiles()`` with the desired fields
        changed, e.g. ``profile.settings.target_state_of_charge_in_percent = 80``.
        """
        return await self._send_command(
            self.rest_api.update_charging_profile(vin, profile)
        )
