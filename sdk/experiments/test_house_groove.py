import unittest

from house_groove import HouseGroove


class HouseGrooveTests(unittest.TestCase):
    def test_seed_only_varies_ghost_hat_velocity(self):
        base = HouseGroove(seed=1, hat_variation=16).note_file()
        self.assertEqual(base, HouseGroove(seed=1, hat_variation=16).note_file())
        other = HouseGroove(seed=2, hat_variation=16).note_file()
        changed = [(a, b) for a, b in zip(base["notes"], other["notes"], strict=True) if a != b]
        self.assertTrue(changed)
        for first, second in changed:
            self.assertEqual(first["pitch"], 42)
            self.assertEqual(first["start"] % 1, 0.75)
            self.assertEqual(first | {"velocity": second["velocity"]}, second)

    def test_bounds_mapping_anchors_and_polyphony_at_maximum_swing(self):
        result = HouseGroove(kick=0, clap=127, hat=64, swing=66, hat_variation=16).note_file()
        self.assertEqual(result["length_beats"], 8)
        notes = result["notes"]
        self.assertEqual(len(notes), 28)
        self.assertEqual([n["start"] for n in notes if n["pitch"] == 0], list(range(8)))
        self.assertEqual([n["start"] for n in notes if n["pitch"] == 127], [1, 3, 5, 7])
        self.assertEqual([n["start"] for n in notes if n["pitch"] == 64],
                         [beat + offset for beat in range(8) for offset in (0.5, 0.83)])
        ends_by_pitch = {}
        for note in notes:
            end = note["start"] + note["duration"]
            self.assertLessEqual(ends_by_pitch.get(note["pitch"], 0), note["start"])
            self.assertLessEqual(end, result["length_beats"])
            self.assertTrue(1 <= note["velocity"] <= 127)
            ends_by_pitch[note["pitch"]] = end
        self.assertEqual(max(sum(n["start"] <= t < n["start"] + n["duration"] for n in notes)
                             for t in {n["start"] for n in notes}), 2)

    def test_rejects_out_of_range_values_and_duplicate_pads(self):
        for options in ({"tempo_bpm": 141}, {"kick": 39}, {"hat": 128}, {"swing": 67},
                        {"hat_variation": -1}, {"seed": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                HouseGroove(**options)
