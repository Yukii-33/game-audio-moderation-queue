import unittest

from src.queue_worker import decide_queue


class QueueDecisionTests(unittest.TestCase):
    def test_safety_language_enters_moderation_queue(self):
        decision = decide_queue("Someone threatened to dox the player")
        self.assertEqual(decision.queue, "moderation")
        self.assertIn("safety", decision.reason)

    def test_normal_callout_enters_game_events(self):
        self.assertEqual(decide_queue("Meet at the blue gate").queue, "game-events")


if __name__ == "__main__":
    unittest.main()
