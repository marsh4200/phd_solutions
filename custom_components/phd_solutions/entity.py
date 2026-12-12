"""Base class: every entity reads the matrix's polled state and tags itself for the card."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .matrix import PHDMatrix


class PHDEntity(CoordinatorEntity[PHDMatrix]):
    _attr_has_entity_name = True

    def __init__(
        self,
        matrix: PHDMatrix,
        platform: str,
        key: str,
        role: str,
        output: int | None = None,
    ) -> None:
        super().__init__(matrix)
        self.matrix = matrix
        self._output = output
        self._role = role
        self._attr_unique_id = f"{matrix.entry_id}_{key}"
        # Fixed entity IDs, so dashboards keep working after renames.
        self.entity_id = f"{platform}.{matrix.id_prefix}_{key}"
        self._attr_device_info = (
            matrix.output_device_info(output) if output else matrix.device_info
        )

    @property
    def card_attributes(self) -> dict:
        """Read by the PHD Matrix card to find and arrange entities."""
        attrs = {"phd_entry": self.matrix.entry_id, "phd_role": self._role}
        if self._output:
            attrs["output"] = self._output
        return attrs

    @property
    def extra_state_attributes(self) -> dict:
        return self.card_attributes
