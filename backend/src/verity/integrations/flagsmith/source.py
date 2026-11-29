"""Read-only access to Flagsmith experimentation data (interface + Management API version)."""

from __future__ import annotations

from typing import Protocol

from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.models import (
    ExperimentSummary,
    ResultsEnvelope,
    WarehouseConnectionInfo,
)
from verity.integrations.flagsmith.parsing import (
    parse_experiments,
    parse_results,
    parse_warehouse_connections,
)


class ExperimentationSource(Protocol):
    """What Verity needs from Flagsmith. Every method is read-only."""

    def ping(self) -> None: ...

    def list_warehouse_connections(self) -> list[WarehouseConnectionInfo]: ...

    def list_experiments(self) -> list[ExperimentSummary]: ...

    def get_results(self, experiment_id: int) -> ResultsEnvelope: ...


class FlagsmithExperimentationSource:
    """:class:`ExperimentationSource` backed by the Flagsmith Management API.

    Paths are taken from Flagsmith's ``api/environments/urls.py`` and ``experimentation/views.py``
    and are prefixed with ``/api/v1/environments/<environment key>/``.
    """

    def __init__(self, client: FlagsmithClient, environment_key: str) -> None:
        self._client = client
        self._base = f"/api/v1/environments/{environment_key}"

    def close(self) -> None:
        self._client.close()

    def ping(self) -> None:
        self._client.ping()

    def list_warehouse_connections(self) -> list[WarehouseConnectionInfo]:
        return parse_warehouse_connections(
            self._client.get_paginated_list(
                f"{self._base}/warehouse-connections/", what="warehouse connections"
            )
        )

    def list_experiments(self) -> list[ExperimentSummary]:
        return parse_experiments(
            self._client.get_paginated_list(f"{self._base}/experiments/", what="experiments")
        )

    def get_results(self, experiment_id: int) -> ResultsEnvelope:
        return parse_results(
            self._client.get_json(f"{self._base}/experiments/{experiment_id}/results/")
        )
