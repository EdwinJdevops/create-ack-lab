"""Synthetic timestamp controls, not additional service observations."""
import unittest

from verify_dynamodb import incarnation


class InventoryTimestampControls(unittest.TestCase):
    def test_epoch_and_offset_timestamp_identify_same_instant(self):
        self.assertEqual(incarnation({'CreationDateTime': 1796364000}),
                         incarnation({'CreationDateTime': '2026-12-04T07:00:00+01:00'}))

    def test_name_alone_does_not_establish_creation_incarnation(self):
        self.assertIsNone(incarnation({'TableName': 'same-name'}))

    def test_timestamp_without_timezone_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'no timezone'):
            incarnation({'CreationDateTime': '2026-12-04T07:00:00'})


if __name__ == '__main__':
    unittest.main()
