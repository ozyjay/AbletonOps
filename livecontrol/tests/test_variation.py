import json
import unittest
from collections import Counter

from livecontrol.errors import LiveControlError
from livecontrol.notes import Clip, Note, fill_missing_hits, parse_clip


class FillMissingHits(unittest.TestCase):
    def setUp(self):
        self.source = Clip(4, tuple(Note(pitch, t, .125, 90, False)
                                    for pitch, beats in ((35, (0, 2)), (40, (1, 3)), (54, (.5, 2.5)))
                                    for t in beats))

    def test_straight_eighths_preserve_every_event(self):
        original = self.source.musical_payload()
        candidate, delta = fill_missing_hits(self.source, 54, 8, .125, 80)
        self.assertEqual(original, self.source.musical_payload())
        self.assertEqual(delta["additions"], [0, 1, 1.5, 2, 3, 3.5])
        self.assertEqual(delta["skips"], [.5, 2.5])
        self.assertEqual(delta["removals"], 0)
        self.assertEqual(delta["total"], 12)
        self.assertEqual(Counter(candidate.notes), Counter(self.source.notes) +
                         Counter(Note(54, t, .125, 80, False) for t in delta["additions"]))
        self.assertEqual(parse_clip(json.dumps(candidate.musical_payload())), candidate)
        again, dense = fill_missing_hits(candidate, 54, 8, .125, 80)
        self.assertEqual(candidate, again)
        self.assertEqual(dense["additions"], [])

    def test_offbeat_accents_and_duplicates_survive(self):
        extras = (Note(77, .5000001, .25, 111, False),) * 2 + (Note(35, 1.25, .5, 0, True),)
        clip = Clip(6, self.source.notes + extras)
        eighths, delta = fill_missing_hits(clip, 77, 8, .25, 61)
        self.assertEqual(delta["skips"], [.5])
        self.assertEqual(eighths.notes[:len(clip.notes)], clip.notes)
        quarters, delta = fill_missing_hits(clip, 77, 4, .125, 70)
        self.assertEqual(delta["additions"], list(range(6)))
        self.assertEqual(quarters.notes[:len(clip.notes)], clip.notes)

    def test_conflicts_and_seam(self):
        for note in (Note(54, .25, .125, 95, False), Note(54, 0, .25, 90, True),
                     Note(54, 0, .125, 0, False), Note(54, 0, .75, 95, False)):
            with self.subTest(note=note), self.assertRaisesRegex(LiveControlError, "Review"):
                fill_missing_hits(Clip(4, (note,)), 54, 8, .125, 80)
        with self.assertRaisesRegex(LiveControlError, "loop end"):
            fill_missing_hits(Clip(4.0625, ()), 54, 8, .125, 80)
        with self.assertRaisesRegex(LiveControlError, "choke"):
            fill_missing_hits(self.source, 42, 8, .125, 80, choke_pitches=(54,))

    def test_invalid_requests(self):
        for args in ((False, 8, .125, 80), (128, 8, .125, 80), (54, 16, .125, 80),
                     (54, 8, .6, 80), (54, 8, float("nan"), 80), (54, 8, .125, 0),
                     (54, 8, 1e-60, 80), (54, 8, .125, True)):
            with self.subTest(args=args), self.assertRaises(LiveControlError):
                fill_missing_hits(self.source, *args)
