from dataclasses import dataclass
from typing import Callable, Any, Dict, List
from .config import AIRPORTS
from .schemas import FlightInstance

@dataclass
class V5TrajectoryAdapter:
    """
    Production boundary for the existing V5 generator.

    seed_builder(flight) -> the 30-point seed DataFrame expected by V5.
    generator(seed_df, destination_lat, destination_lon, **kwargs) -> V5 trajectory.
    """
    seed_builder: Callable[[FlightInstance], Any]
    generator: Callable[..., Any]

    def generate(self, flight: FlightInstance, **kwargs):
        if flight.status == "CANCELLED":
            return None
        seed_df = self.seed_builder(flight)
        if seed_df is None:
            raise ValueError(f"No V5 seed available for {flight.flight_id}")
        destination = AIRPORTS[flight.destination]
        return self.generator(
            seed_df,
            destination.lat,
            destination.lon,
            **kwargs,
        )

def run_v5_batch(
    flights: List[FlightInstance],
    adapter: V5TrajectoryAdapter,
    include_cancelled: bool = False,
    on_result: Callable[[FlightInstance, Any], None] | None = None,
    on_error: Callable[[FlightInstance, Exception], None] | None = None,
    **kwargs,
) -> Dict[str, Any]:
    """
    Run V5 over an arbitrary number of generated flight instances.

    Sequential execution is intentional: the current V5/TabPFN stack is
    GPU/model-state heavy, so uncontrolled multiprocessing would duplicate
    models and usually make production throughput worse.
    """
    results = {}
    for flight in flights:
        if flight.status == "CANCELLED" and not include_cancelled:
            continue
        try:
            result = adapter.generate(flight, **kwargs)
            results[flight.flight_id] = result
            if on_result:
                on_result(flight, result)
        except Exception as exc:
            if on_error:
                on_error(flight, exc)
            else:
                raise
    return results
