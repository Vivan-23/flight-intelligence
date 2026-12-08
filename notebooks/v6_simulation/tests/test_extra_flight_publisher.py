import unittest
from types import SimpleNamespace
from datetime import datetime, timezone
from unittest.mock import Mock
from v6_simulation.backend_publisher import BackendPublisher

class ExtraFlightTests(unittest.TestCase):
    def test_extra_flight_has_no_nonexistent_parent(self):
        now = datetime.now(timezone.utc)
        flight = SimpleNamespace(flight_id="EXTRA-1",base_flight_id="NONEXISTENT",extra_flight=True,
            flight_number="TEST1",scheduled_departure=now,scheduled_arrival=now,
            actual_departure=now,actual_arrival=now,status="SCHEDULED",delay_minutes=0,rerouted=False)
        publisher = BackendPublisher("http://unused")
        publisher._get_optional = Mock(return_value=None)
        publisher._post = Mock()
        publisher._ensure_flight(flight,1,2,3,4)
        self.assertIsNone(publisher._post.call_args.args[1]["baseFlightId"])
