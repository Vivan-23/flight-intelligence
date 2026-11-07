import json
import unittest
from unittest.mock import Mock
from v6_simulation.rabbitmq_publisher import RabbitMQPublisher
class ReplayTests(unittest.TestCase):
 def test_replayed_observation_uses_same_event_id(self):
  p=RabbitMQPublisher('amqp://unused'); channel=Mock();p._channel=Mock(return_value=channel)
  state={'flightId':'F1','timestampUtc':'2026-01-01T01:00:00Z'}
  p.publish_state(state);p.publish_state(state)
  a,b=[json.loads(x.kwargs['body']) for x in channel.basic_publish.call_args_list]
  self.assertEqual(a['eventId'],b['eventId'])
  p.publish_state(dict(state,flightId='F2'))
  c=json.loads(channel.basic_publish.call_args.kwargs['body']);self.assertNotEqual(a['eventId'],c['eventId'])
