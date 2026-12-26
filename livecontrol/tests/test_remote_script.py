from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from livecontrol.backends.remote_script import register
from livecontrol.backends.remote_script_common import PREFIX
from support import AbletonOSCDouble, CLIHarness, dropped


class Envelope:
    def __init__(self):
        self.events = {beat: self.event(beat, 0.7) for beat in (0, 1, 2, 3, 4)}

    @staticmethod
    def event(beat, value, curve=None):
        return SimpleNamespace(time=beat, value=value, control_coefficients=curve or Envelope.coefficients())

    @staticmethod
    def coefficients(x1=0.5, y1=0.5, x2=0.5, y2=0.5):
        return SimpleNamespace(x1=x1, y1=y1, x2=x2, y2=y2)

    def events_in_range(self, start, end):
        return [event for event in self.events.values() if start <= event.time <= end]

    def value_at_time(self, time):
        return self.events[time].value

    def create_event(self, event):
        if event.time in self.events:
            raise AssertionError("Live would duplicate the existing event.")
        self.events[event.time] = event

    def delete_events_in_range(self, start, end):
        for beat in tuple(self.events):
            if start <= beat < end:
                self.events.pop(beat)


class NativeClip:
    is_midi_clip = True
    is_audio_clip = is_recording = is_overdubbing = False
    looping = True
    has_envelopes = False
    length = end_marker = loop_end = 4.0
    start_marker = loop_start = 0.0

    def __init__(self, name):
        self.name = name
        self._live_ptr = id(self)
        self.notes = [SimpleNamespace(note_id=i, pitch=pitch, start_time=start, duration=0.25, velocity=90,
                                      mute=False, probability=0.45, velocity_deviation=3, release_velocity=38)
                      for i, pitch, start in ((1, 36, 0), (2, 42, 2), (3, 42, 2))]
        self.envelope = Envelope()

    def get_all_notes_extended(self):
        return deepcopy(self.notes)

    def get_notes_by_id(self, ids):
        return [deepcopy(note) for note in self.notes if note.note_id in ids]

    def apply_note_modifications(self, updated):
        by_id = {note.note_id: note for note in updated}
        self.notes = [by_id.get(note.note_id, note) for note in self.notes]

    def remove_notes_by_id(self, ids):
        self.notes = [note for note in self.notes if note.note_id not in ids]

    def automation_envelope(self, control):
        return self.envelope

    def create_automation_envelope(self, control):
        self.envelope = Envelope()
        self.envelope.events.clear()
        return self.envelope


class NativeAudio(NativeClip):
    is_midi_clip = is_playing = False
    is_audio_clip = warping = True
    file_path = "Samples/Signal.wav"
    sample_length, sample_rate = 96000, 48000
    gain, pitch_coarse, pitch_fine = 0.4, 0, 0

    def __init__(self, name):
        super().__init__(name)
        self.warp_markers = [SimpleNamespace(beat_time=beat, sample_time=beat / 2) for beat in (0, 1, 3, 4)]

    def sample_to_beat_time(self, sample):
        return sample / self.sample_rate * 2

    def add_warp_marker(self, marker):
        self.warp_markers.append(marker)

    def move_warp_marker(self, beat, delta):
        marker = next(marker for marker in self.warp_markers if marker.beat_time == beat)
        marker.beat_time += delta

    def remove_warp_marker(self, beat):
        marker = next(marker for marker in self.warp_markers if marker.beat_time == beat)
        self.warp_markers.remove(marker)


class NativeTrack:
    is_frozen = False
    is_foldable = False
    group_track = None

    def __init__(self, name, clips):
        self.name = name
        self._live_ptr = id(self)
        self.clip_slots = [SimpleNamespace(has_clip=clip is not None, clip=clip) for clip in clips]
        for slot in self.clip_slots:
            slot._live_ptr = id(slot)
        self.can_be_armed = self.has_midi_input = True
        self.arm = False
        self.arrangement_clips = []
        self.take_lanes = []
        self.mixer_device = SimpleNamespace(volume=SimpleNamespace(_live_ptr=10, name="Track Volume",
                                                                 min=0, max=1, is_quantized=False))
        self.devices = [SimpleNamespace(parameters=[self.mixer_device.volume])]

    def duplicate_clip_to_arrangement(self, clip, start):
        copy = deepcopy(clip)
        copy._live_ptr = id(copy)
        copy.start_time, copy.end_time = start, start + clip.length
        self.arrangement_clips.append(copy)
        return copy

    def delete_clip(self, clip):
        self.arrangement_clips.remove(clip)


class ExtensionDouble(AbletonOSCDouble):
    def __init__(self, sock):
        super().__init__(sock)
        self.callbacks = {}
        self.traced = NativeClip("Drum Pattern")
        self.native = NativeTrack("Drums", [self.traced, NativeClip("Fill"), None])
        self.native_song = SimpleNamespace(
            tracks=[self.native, NativeTrack("Audio", [None, None, None])],
            scenes=[SimpleNamespace(name=name, _live_ptr=index) for index, name in enumerate(self.scenes)],
            file_path="Fixture.als", _live_ptr=123, is_playing=False, record_mode=False, session_record=False,
            begin_undo_step=lambda: None, end_undo_step=lambda: None,
            return_tracks=[SimpleNamespace(name="A-Reverb")], master_track=SimpleNamespace(name="Main"),
        )
        server = SimpleNamespace(_local_addr=("127.0.0.1", 0), add_handler=self.callbacks.__setitem__)
        register(SimpleNamespace(song=self.native_song, osc_server=server))

    def handle(self, address, args):
        if address in self.callbacks:
            return self.callbacks[address](args)
        return super().handle(address, args)


class RemoteScript(CLIHarness):
    def test_session_capture_rechecks_destination_and_reports_new_midi(self):
        current_view = SimpleNamespace(is_view_visible=lambda name: name == "Session")
        app = SimpleNamespace(get_application=lambda: SimpleNamespace(view=current_view))
        live = SimpleNamespace(Application=app, Song=SimpleNamespace(CaptureDestination=SimpleNamespace(session=1)))
        args = ("song", "capture-session", "--track", "Drums", "--scene", 3)
        submit = f"{PREFIX}/capture/submit"
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            song = server.native_song
            slot = server.native.clip_slots[2]
            song.view = SimpleNamespace(highlighted_clip_slot=slot)
            song.can_capture_midi = False
            server.native.arm = True
            captures = []

            def capture(destination):
                captures.append(destination)
                slot.clip = NativeClip("Captured")
                slot.has_clip = True
                song.is_playing = True

            song.capture_midi = capture
            self.call(*args, code="extension_rejected")
            song.can_capture_midi = True
            song.tracks[1].arm = True
            self.call(*args, code="extension_rejected")
            song.tracks[1].arm = False
            song.view.highlighted_clip_slot = song.tracks[1].clip_slots[2]
            self.call(*args, code="extension_rejected")
            song.view.highlighted_clip_slot = slot
            self.assertEqual(self.call(*args, "--dry-run")["status"], "dry_run")

            def changed(peer, params):
                song.scenes[2].name = "New destination"
                peer.reply(submit, peer.handle(submit, params))

            server.next(submit, changed)
            self.call(*args, code="extension_rejected")
            self.assertEqual(captures, [])
            result = self.call(*args)
            self.assertEqual((result["clip_name"], result["note_count"], result["is_playing"]), ("Captured", 3, True))
            self.assertEqual(captures, [1])

    def test_session_capture_reports_unexpected_slot_and_does_not_replay(self):
        app = SimpleNamespace(get_application=lambda: SimpleNamespace(
            view=SimpleNamespace(is_view_visible=lambda name: name == "Session")))
        live = SimpleNamespace(Application=app, Song=SimpleNamespace(CaptureDestination=SimpleNamespace(session=1)))
        args = ("song", "capture-session", "--track", "Drums", "--scene", 3)
        submit = f"{PREFIX}/capture/submit"
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            song = server.native_song
            server.native.arm = True
            song.can_capture_midi = True
            song.view = SimpleNamespace(highlighted_clip_slot=server.native.clip_slots[2])
            calls = []

            def wrong_slot(destination):
                calls.append(destination)
                other = song.tracks[1].clip_slots[2]
                other.clip = NativeClip("Wrong")
                other.has_clip = True

            song.capture_midi = wrong_slot
            result = self.call(*args, code="capture_unverified")
            self.assertEqual(result["error"]["detail"], "unexpected_session_destination")
            self.assertFalse(server.native.clip_slots[2].has_clip)
            self.assertEqual(calls, [1])
            self.assertEqual(server.counts[submit], 1)

    def test_capture_observation_rejects_replay_and_changed_session_without_another_write(self):
        view = SimpleNamespace(is_view_visible=lambda _: True)
        live = SimpleNamespace(Application=SimpleNamespace(get_application=lambda: SimpleNamespace(view=view)),
                               Song=SimpleNamespace(CaptureDestination=SimpleNamespace(session=1)))
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            song = server.native_song
            slot = server.native.clip_slots[2]
            song.view = SimpleNamespace(highlighted_clip_slot=slot)
            song.can_capture_midi = True
            server.native.arm = True
            captured = []
            song.capture_midi = captured.append

            def native(action, *args):
                _, status, result = server.callbacks[f"{PREFIX}/capture/{action}"]((1, json.dumps(args)))
                return status, json.loads(result) if status == "ok" else result

            self.assertEqual(native("observe", "missing")[0], "rejected")
            song.record_mode = True
            self.assertEqual(native("preview", 0, 2)[0], "rejected")
            song.record_mode = False
            view.is_view_visible = lambda _: False
            self.assertEqual(native("preview", 0, 2)[0], "rejected")
            view.is_view_visible = lambda _: True
            _, plan = native("preview", 0, 2)
            revision = plan["revision"]
            self.assertEqual(native("submit", 0, 2, revision)[0], "ok")
            self.assertEqual(native("submit", 0, 2, revision)[0], "rejected")
            self.assertEqual(native("observe", revision)[1], {"status": "pending"})
            slot.clip = NativeAudio("Unexpected audio")
            slot.has_clip = True
            self.assertEqual(native("observe", revision)[1]["reason"], "destination_is_not_midi")
            slot.clip = NativeClip("Pending capture")
            slot.clip.notes.clear()
            self.assertEqual(native("observe", revision)[1], {"status": "pending"})
            song.scenes.reverse()
            self.assertEqual(native("observe", revision)[1]["reason"], "set_or_session_inventory_changed")
            self.assertEqual(captured, [1])

    def test_locator_edits_recheck_position_and_preserve_other_cues(self):
        view = SimpleNamespace(is_view_visible=lambda _: False)
        live = SimpleNamespace(Application=SimpleNamespace(get_application=lambda: SimpleNamespace(
            view=view)))
        add = ("arrangement", "add-locator", "--beat", 12, "--name", "Break")
        delete = ("arrangement", "delete-locator", "--beat", 12, "--name", "Break")
        address = f"{PREFIX}/arrangement/locator-edit"
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            song = server.native_song
            neighbor = SimpleNamespace(_live_ptr=1, time=16.0, name="Outro")
            song.cue_points = [neighbor]
            song.current_song_time = song.start_time = 12.0
            song.clip_trigger_quantization = 4
            clock = SimpleNamespace(beats=1, sub_division=1, ticks=1)
            song.get_current_beats_song_time = lambda: clock
            song.is_cue_point_selected = lambda: any(cue.time == song.current_song_time for cue in song.cue_points)
            toggles = []

            def toggle():
                toggles.append(song.current_song_time)
                if song.is_cue_point_selected():
                    song.cue_points[:] = [cue for cue in song.cue_points if cue.time != song.current_song_time]
                else:
                    song.cue_points.append(SimpleNamespace(_live_ptr=2, time=song.current_song_time, name="1"))

            song.set_or_delete_cue = toggle
            self.call(*add[:-3], "nan", "--name", "Break", code="usage")
            self.call(*add, code="extension_rejected")
            view.is_view_visible = lambda name: name == "Arranger"
            song.is_playing = True
            self.call(*add, code="extension_rejected")
            song.is_playing = False
            song.set_or_delete_cue = None
            self.call(*add, code="extension_rejected")
            song.set_or_delete_cue = toggle
            song.current_song_time = 8.0
            self.call(*add, code="extension_rejected")
            song.current_song_time = 12.0
            song.start_time = 8.0
            self.call(*add, code="extension_rejected")
            song.start_time = 12.0
            clock.sub_division = 3
            self.call(*add, code="extension_rejected")
            clock.sub_division = 1
            selection = song.is_cue_point_selected
            song.is_cue_point_selected = True
            self.call(*add, code="extension_rejected")
            song.is_cue_point_selected = selection
            self.assertEqual(self.call(*add, "--dry-run")["status"], "dry_run")
            self.assertEqual(song.cue_points, [neighbor])

            def changed(peer, params):
                neighbor.name = "Finale"
                peer.reply(address, peer.handle(address, params))

            server.next(address, changed)
            self.call(*add, code="extension_rejected")
            self.assertEqual(toggles, [])
            self.assertEqual(self.call(*add)["after"], "Break")
            self.call(*add, code="extension_rejected")
            self.call(*delete[:-1], "Wrong", code="extension_rejected")
            self.assertEqual(self.call(*delete, "--dry-run")["status"], "dry_run")

            def lost_reply(peer, params):
                peer.handle(address, params)

            server.next(address, lost_reply)
            result = self.call(*delete, code="write_unverified")
            self.assertEqual(result["error"]["cause"], "extension_timeout")
            self.assertEqual(toggles, [12, 12])
            self.assertEqual(song.cue_points, [neighbor])
            self.assertEqual(neighbor.name, "Finale")

            song.set_or_delete_cue = lambda: None
            result = self.call(*add, code="write_unverified")
            self.assertIn("exactly one new locator", result["error"]["detail"])

            def wrong_beat():
                song.cue_points.append(SimpleNamespace(_live_ptr=3, time=11.0, name="1"))

            song.set_or_delete_cue = wrong_beat
            result = self.call(*add, code="write_unverified")
            self.assertIn("at beat 11", result["error"]["detail"])
            self.assertEqual([cue.name for cue in song.cue_points], ["Finale", "1"])

    def test_browser_discovery_rechecks_pages_and_resolves_exact_items(self):
        def item(uri, children=()):
            return SimpleNamespace(name="Same", uri=uri, is_folder=False, children=children)

        items = [item("private:one", [item("private:child")]), item("private:two"), item("private:two")]
        live = ModuleType("Live")
        browser = SimpleNamespace(instruments=SimpleNamespace(children=items))
        live.Application = SimpleNamespace(get_application=lambda: SimpleNamespace(browser=browser))
        listing = ("browser", "list")
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            first = self.call(*listing, "--scope", "instruments", "--limit", "2")
            self.assertEqual((first["coverage"], first["reason"], first["offset"]), ("partial", "more_pages", 0))
            cursor = first["cursor"]
            server.next(f"{PREFIX}/browser/v2/page", dropped)
            self.call(*listing, "--cursor", cursor, code="extension_timeout")
            page = self.call(*listing, "--cursor", cursor)
            self.assertEqual((page["generation"], page["coverage"], page["offset"]),
                             (first["generation"], "complete", 2))
            self.assertEqual(self.call(*listing, "--cursor", cursor), page)
            self.assertEqual(self.call(*listing, "--generation", first["generation"]), first)
            exact, ambiguous = first["items"]
            self.assertEqual(self.call("browser", "resolve", "--item", exact["id"])["item"], exact)
            self.call("browser", "resolve", "--item", ambiguous["id"], code="extension_rejected")
            self.assertNotIn("private:", json.dumps(first))
            child = self.call(*listing, "--parent", exact["id"])["items"][0]
            self.assertEqual(self.call("browser", "resolve", "--item", child["id"])["item"], child)
            items.append(item("private:new"))
            self.call(*listing, "--cursor", cursor, code="extension_rejected")
            self.call(*listing, "--generation", first["generation"], code="extension_rejected")
            self.call("browser", "resolve", "--item", child["id"], code="extension_rejected")
            items.pop()
            self.call(*listing, "--cursor", cursor, code="extension_rejected")
            self.call(*listing, "--generation", first["generation"], code="extension_rejected")
            before_switch = self.call(*listing, "--scope", "instruments", "--limit", "2")
            server.native_song.file_path = "Other.als"
            self.call(*listing, "--cursor", before_switch["cursor"], code="extension_rejected")
            self.call(*listing, "--cursor", cursor, "--limit", "4", code="usage")
            self.assertEqual(self.call(*listing, "--scope", "plugins")["coverage"], "unsupported")

    def test_browser_packs_pages_past_the_probe_limit_without_claiming_availability(self):
        folders = [SimpleNamespace(name=name, uri=f"private:{name}", is_folder=True, children=())
                   for name in ("Drums", "MIDI Clips", "Sounds")]
        pack = SimpleNamespace(name="Beat Tools", uri="private:beat-tools", is_folder=False,
                               is_loadable=False, children=folders)
        items = [SimpleNamespace(name=f"Pack {index:02d}", uri=f"private:{index}", children=())
                 for index in range(34)]
        browser = SimpleNamespace(packs=SimpleNamespace(children=[*items, pack]))
        live = SimpleNamespace(Application=SimpleNamespace(get_application=lambda: SimpleNamespace(browser=browser)))
        listing = ("browser", "list")
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener):
            first = self.call(*listing, "--scope", "packs", "--limit", 16)
            second = self.call(*listing, "--cursor", first["cursor"])
            last = self.call(*listing, "--cursor", second["cursor"])
            self.assertEqual((last["scope"], last["generation"], last["offset"], last["coverage"]),
                             ("packs", first["generation"], 32, "complete"))
            entry = last["items"][-1]
            self.assertEqual((entry["name"], entry["folder"], entry["has_exact_reference"]),
                             ("Beat Tools", False, True))
            self.assertEqual((entry["installation"], entry["loadability"]), ("unknown", "unknown"))
            resolved = self.call("browser", "resolve", "--item", entry["id"])
            self.assertEqual((resolved["scope"], resolved["item"]), ("packs", entry))
            contents = self.call(*listing, "--parent", entry["id"])
            self.assertEqual((contents["coverage"], [row["name"] for row in contents["items"]]),
                             ("complete", ["Drums", "MIDI Clips", "Sounds"]))
            browser.packs.children.pop()
            self.call("browser", "resolve", "--item", entry["id"], code="extension_rejected")

    def test_browser_probe_samples_duplicate_names_and_one_parent(self):
        preset = SimpleNamespace(name="Preset", is_folder=False, is_loadable=True)
        child = SimpleNamespace(name="Instrument Rack", is_folder=False, is_loadable=True, children=[preset])
        items = [SimpleNamespace(name="Same", uri="private:one", is_folder=True, children=[child]),
                 SimpleNamespace(name="Same", uri="private:two", is_folder=False, is_loadable=True)]
        live = ModuleType("Live")
        browser = SimpleNamespace(instruments=SimpleNamespace(children=iter(items)),
                                  current_project=SimpleNamespace(children=[]))
        live.Application = SimpleNamespace(get_application=lambda: SimpleNamespace(browser=browser))
        read = ("browser", "probe", "--scope", "instruments")
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener) as server:
            first = self.call(*read, "--limit", "1")
            self.assertEqual((first["coverage"], first["reason"]), ("partial", "item_limit"))
            self.assertEqual(len(first["items"]), 1)
            browser.instruments.children = items
            complete = self.call(*read)
            self.assertEqual((complete["coverage"], complete["reason"]), ("complete", None))
            self.assertEqual([item["name"] for item in complete["items"]], ["Same", "Same"])
            self.assertEqual(first["items"][0], complete["items"][0])
            self.assertNotEqual(complete["items"][0]["uri_fingerprint"], complete["items"][1]["uri_fingerprint"])
            self.assertNotIn("private:", json.dumps(complete))
            nested = self.call(*read, "--children-of", "1")
            self.assertEqual(nested["parents"], [complete["items"][0]])
            self.assertEqual(nested["items"], [{"name": "Instrument Rack", "folder": False,
                                                 "loadable_hint": True, "uri_fingerprint": None}])
            leaf = self.call(*read, "--children-of", "1", "--children-of", "1")
            self.assertEqual(leaf["parents"], [complete["items"][0], nested["items"][0]])
            self.assertEqual([item["name"] for item in leaf["items"]], ["Preset"])
            self.assertEqual(self.call("browser", "probe", "--scope", "current-project")["items"], [])
            self.assertEqual(self.call("browser", "probe", "--scope", "plugins")["coverage"], "unsupported")
            self.call(*read, "--children-of", "3", code="extension_rejected")
            self.call(*read, "--limit", "33", code="usage")
            self.call(*read, "--children-of", "1", "--children-of", "1", "--children-of", "1", code="usage")
            address = f"{PREFIX}/browser/v1/probe"
            server.next(address, lambda peer, args: peer.reply(address, (args[0], "ok", '{}')))
            self.call(*read, code="unexpected_reply")
            server.next(address, lambda peer, args: peer.reply(address, (args[0], "ok", '{"protocol":0}')))
            self.call(*read, code="extension_unavailable")
            server.next(address, lambda peer, _: peer.reply("/live/error", (f"Unknown OSC address: {address}",)))
            self.call(*read, code="extension_unavailable")
            server.next(address, dropped)
            self.call(*read, code="extension_unavailable")

    def test_browser_probe_reports_time_budget_and_read_failure(self):
        live = ModuleType("Live")
        browser = SimpleNamespace(instruments=SimpleNamespace(children=[]))
        live.Application = SimpleNamespace(get_application=lambda: SimpleNamespace(browser=browser))
        with patch.dict(sys.modules, {"Live": live}), ExtensionDouble(self.listener):
            with patch("livecontrol.backends.remote_script_browser.monotonic", side_effect=[0.0, 0.01, 0.06, 0.07]):
                result = self.call("browser", "probe", "--scope", "instruments")
            self.assertEqual((result["coverage"], result["reason"], result["items"]), ("partial", "time_budget", []))
            browser.instruments = object()
            self.assertEqual(self.call("browser", "probe", "--scope", "instruments")["coverage"], "unavailable")

    def test_guarded_device_move_checks_identified_chain(self):
        with ExtensionDouble(self.listener) as server:
            track, song = server.native, server.native_song
            track.is_foldable = False
            effects = [SimpleNamespace(_live_ptr=index, name=name, class_name=name, type=2)
                       for index, name in enumerate(("Utility", "Filter", "Saturator"), 100)]
            track.devices = effects[:]
            calls = []

            def move(device, target, insertion):
                calls.append((device, target, insertion))
                source = target.devices.index(device)
                target.devices.pop(source)
                target.devices.insert(insertion - (source < insertion), device)

            song.move_device = move
            args = ("device", "move", "--track", "Drums", "--device", 1, "--to-position", 3)
            track.is_frozen = True
            self.call(*args, "--dry-run", code="extension_rejected")
            track.is_frozen = False
            self.call(*args[:-1], 1, "--dry-run", code="extension_rejected")
            song.move_device = None
            self.call(*args, "--dry-run", code="extension_rejected")
            song.move_device = move
            preview = self.call(*args, "--dry-run")
            self.assertEqual(preview["after"], [["Filter", "Filter"], ["Saturator", "Saturator"], ["Utility", "Utility"]])
            track.devices[2].name = "Changed"
            self.call(*args, "--revision", preview["revision"], code="extension_rejected")
            track.devices[2].name = "Saturator"
            effects[1].type = 1
            self.call(*args, "--dry-run", code="extension_rejected")
            effects[1].type = 2
            song.move_device = lambda *_: None
            unverified = self.call(*args, "--revision", preview["revision"], code="write_unverified")
            self.assertEqual(unverified["error"]["observed"]["status"], "device_move_unverified")
            self.assertEqual([effect.name for effect in track.devices], ["Utility", "Filter", "Saturator"])
            song.move_device = move
            result = self.call(*args, "--revision", preview["revision"])
            self.assertEqual(result["status"], "verified")
            self.assertEqual(calls, [(effects[0], track, 3)])
            self.assertIs(track.devices[2], effects[0])
            self.call(*args, "--revision", preview["revision"], code="extension_rejected")
            self.assertEqual(len(calls), 1)

    def test_native_insert_cli_binds_preview_and_recovers_lost_submit_reply(self):
        entries = [SimpleNamespace(name=f"Other {i}", uri=f"fixture:{i}", is_folder=False, is_loadable=True)
                   for i in range(16)]
        entries.append(SimpleNamespace(name="Drift", uri="fixture:drift", is_folder=False, is_loadable=True))
        browser = SimpleNamespace(instruments=SimpleNamespace(children=entries))
        app = SimpleNamespace(browser=browser, get_major_version=lambda: 12, get_minor_version=lambda: 4,
                              get_bugfix_version=lambda: 17)
        live = SimpleNamespace(Application=SimpleNamespace(get_application=lambda: app))
        with patch.dict(sys.modules, {"Live": live}), patch.object(sys, "platform", "win32"), \
                ExtensionDouble(self.listener) as server, TemporaryDirectory() as directory:
            song, track = server.native_song, server.native
            song.return_tracks = []
            song.master_track = SimpleNamespace(_live_ptr=910, name="Main", devices=[])
            song.tracks[1].devices = []
            track.devices = []
            track.has_midi_output = True
            calls = []

            def insert(name, position):
                calls.append((name, position))
                device = SimpleNamespace(_live_ptr=912, name=name, class_name="Drift")
                track.devices.append(device)
                track.arm = True
                return device

            track.insert_device = insert
            args = ("device", "plan-insert", "--track", "Drums", "--instrument", "Drift")
            self.call(*args[:-1], "Missing", code="instrument_unresolved")
            preview = self.call(*args)
            self.assertEqual((preview["set"], preview["instrument"]), ("Fixture.als", "Drift"))
            self.assertEqual(calls, [])
            path = Path(directory) / "plan.json"
            options = ("--plan", path, "--expected-plan-id", preview["id"])
            path.write_text(json.dumps(preview | {"track": "Other"}), encoding="utf-8")
            self.call("device", "apply-insert", *options, code="invalid_insert_plan")
            path.write_text(json.dumps(preview), encoding="utf-8")
            result = self.call("device", "verify-insert", *options, code="write_unverified")
            self.assertEqual(result["error"]["observed"]["reason"], "no_recorded_attempt")
            with patch.object(song.master_track, "name", "Changed"):
                self.call("device", "apply-insert", *options, code="extension_rejected")
            self.assertEqual(calls, [])

            address = f"{PREFIX}/native-load/v2/submit"

            def submit_without_reply(peer, params):
                peer.handle(address, params)

            server.next(address, submit_without_reply)
            result = self.call("device", "apply-insert", *options)
            self.assertEqual((result["status"], result["device"]["class_name"]), ("verified", "Drift"))
            self.assertFalse(track.arm)
            self.assertEqual(self.call("device", "verify-insert", *options), result)
            with patch.object(track.devices[0], "_live_ptr", 913):
                result = self.call("device", "verify-insert", *options, code="write_unverified")
                self.assertEqual(result["error"]["observed"]["reason"], "submitted_device_identity_changed")
            self.call("device", "apply-insert", *options, code="extension_rejected")
            self.assertEqual(calls, [("Drift", -1)])

    def test_read_nested_device_tree(self):
        hat_sample = SimpleNamespace(name="909 Hat", class_name="OriginalSimpler", can_have_chains=False)
        hat_chain = SimpleNamespace(name="Closed Hi Hat", in_note=42, out_note=60, devices=[hat_sample])
        all_notes = SimpleNamespace(name="All Notes", in_note=-1, out_note=60, devices=[])
        pad = SimpleNamespace(note=42, name="Closed Hi Hat", chains=[hat_chain])
        empty = SimpleNamespace(note=43, name="Empty", chains=[])
        drum_rack = SimpleNamespace(name="909 Core Kit", class_name="DrumGroupDevice", can_have_chains=True,
                                    can_have_drum_pads=True, chains=[hat_chain, all_notes],
                                    drum_pads=[pad, empty], return_chains=[])
        outer_rack = SimpleNamespace(
            name="909 Flavour Kit", class_name="InstrumentGroupDevice", can_have_chains=True,
            can_have_drum_pads=False, chains=[SimpleNamespace(name="Kit", devices=[drum_rack])],
            return_chains=[SimpleNamespace(name="Room", devices=[])],
        )
        read = ("device", "tree", "--track", "Drums")
        with ExtensionDouble(self.listener) as server:
            server.native.devices = [hat_sample, outer_rack]
            tree = self.call(*read)
            self.assertEqual(tree["track_index"], 1)
            self.assertEqual([node["device"] for node in tree["devices"]], [1, 2])
            rack = tree["devices"][1]
            self.assertEqual(rack["return_chains"], [{"chain": 1, "name": "Room", "devices": []}])
            drum = rack["chains"][0]["devices"][0]
            self.assertEqual(drum["drum_pads"], [{"note": 42, "name": "Closed Hi Hat"}])
            self.assertEqual(drum["chains"][0], {"chain": 1, "name": "Closed Hi Hat", "receive_note": 42,
                                                 "play_note": 60, "devices": [tree["devices"][0]]})
            self.assertEqual(drum["chains"][1]["receive_note"], -1)
            self.assertEqual(self.call(*read, "--device", "2")["devices"], [rack])
            self.call(*read, "--device", "0", code="usage")
            self.call(*read, "--device", "3", code="extension_rejected")
            address = f"{PREFIX}/device/tree"
            server.next(address, lambda peer, _: peer.reply("/live/error", (f"Unknown OSC address: {address}",)))
            self.call(*read, code="extension_unavailable")
            server.next(address, lambda peer, args: peer.reply(address, (args[0], "ok", '{}')))
            self.call(*read, code="unexpected_reply")
            server.next(address, lambda peer, args: peer.reply(
                address, (args[0], "ok", '{"track_index":1,"track":"Moved","devices":[]}')))
            self.call(*read, code="set_changed")
            server.next(address, dropped)
            self.call(*read, code="extension_timeout")
            self.assertEqual({path for path, _ in server.writes}, {address})

    def test_stage_hook_preserves_source_and_sample_registration(self):
        with TemporaryDirectory() as directory:
            source, output = Path(directory) / "Original", Path(directory) / "Staged"
            (source / "abletonosc").mkdir(parents=True)
            song = source / "abletonosc/song.py"
            original = ('from .handler import AbletonOSCHandler\nclass Song:\n    def init_api(self):\n'
                        '        self.osc_server.add_handler("/live/song/get/track_names", song_get_track_names)\n'
                        '        register_abletonops_sample(self)\n')
            song.write_text(original, encoding="utf-8")
            manager = source / "manager.py"
            manager.write_text("def start(self):\n    self.osc_server = abletonosc.OSCServer()\n", encoding="utf-8")
            arguments = ("bridge", "stage", "--abletonosc", source, "--output", output)
            self.assertEqual(self.call(*arguments)["status"], "staged")
            self.assertEqual(song.read_text(encoding="utf-8"), original)
            staged = (output / "abletonosc/song.py").read_text(encoding="utf-8")
            self.assertIn("register_abletonops_livecontrol(self)", staged)
            self.assertIn("register_abletonops_sample(self)", staged)
            self.assertTrue((output / "abletonosc/remote_script_browser.py").is_file())
            self.assertIn('local_addr=("127.0.0.1",', (output / "manager.py").read_text(encoding="utf-8"))
            self.call(*arguments, code="stage_destination")
            song.write_text("wrong source", encoding="utf-8")
            self.call(*arguments[:-1], output.with_name("Bad"), code="stage_failed")
            song.write_text(original, encoding="utf-8")
            manager.write_text("unsupported = True\n", encoding="utf-8")
            self.call(*arguments[:-1], output.with_name("BadManager"), code="stage_failed")
            self.call(*arguments[:-1], source / "Nested", code="stage_destination")

    def test_in_place_shift_preserves_ids_and_all_other_note_fields(self):
        read = ("clip", "read", "--track", "Drums", "--scene", "1", "--extended")
        shift = ("clip", "shift", "--track", "Drums", "--scene", "1", "--in-place", "--from-beat", "1",
                 "--beats", "0.125")
        with ExtensionDouble(self.listener) as server:
            baseline = self.call(*read)["extended_notes"]
            self.assertEqual(self.call(*shift, "--dry-run")["note_ids"], [2, 3])
            self.assertEqual(server.counts[f"{PREFIX}/notes/shift"], 0)
            self.assertEqual(self.call(*shift)["status"], "verified")
            self.assertEqual(self.call(*read)["extended_notes"], [baseline[0], *(
                note | {"start": 2.125} for note in baseline[1:])])
            self.assertEqual(server.counts[f"{PREFIX}/notes/shift"], 1)
            shift_address = f"{PREFIX}/notes/shift"

            def stale(peer, args):
                server.traced.notes[0].velocity += 1
                peer.reply(shift_address, peer.handle(shift_address, args))

            server.next(shift_address, stale)
            self.call(*shift, code="extension_rejected")
            self.assertEqual(server.traced.notes[1].start_time, 2.125)
            server.next(shift_address, dropped)
            result = self.call(*shift, code="shift_unverified")
            self.assertEqual(result["error"]["cause"], "extension_timeout")
            self.assertEqual(server.counts[shift_address], 3)

    def test_note_shift_rechecks_recording_and_verifies_changed_ids(self):
        shift = ("clip", "shift", "--track", "Drums", "--scene", "1", "--in-place", "--from-beat", "1",
                 "--beats", "0.125")
        with ExtensionDouble(self.listener) as server:
            self.assertEqual(self.call(*shift[:-1], "0")["status"], "unchanged")
            server.traced.is_recording = True
            self.call(*shift, code="extension_rejected")
            server.traced.is_recording = False
            apply = server.traced.apply_note_modifications

            def replace_note_ids(notes):
                apply(notes)
                for index, note in enumerate(server.traced.notes):
                    note.note_id = 10 + index

            server.traced.apply_note_modifications = replace_note_ids
            self.call(*shift, code="shift_unverified")
            self.assertEqual(server.counts[f"{PREFIX}/notes/shift"], 2)

    def test_native_transform_operations_preserve_ids_and_unedited_fields(self):
        read = ("clip", "read", "--track", "Drums", "--scene", 1, "--extended")
        cases = (
            ("transpose", 2, ("--pitch", 36), (1,), {"pitch": 38}, -100, "transform_out_of_range"),
            ("shift", 0.125, ("--from-beat", 1), (2, 3), {"start": 2.3125}, 10, "transform_out_of_range"),
            ("trim", 0.125, (), (1, 2, 3), {"duration": 0.125}, 0, "usage"),
            ("stretch", 1.25, ("--from-beat", 1), (2, 3),
             {"start": 2.484375, "duration": 0.3125}, 100, "transform_out_of_range"),
            ("quantize", 1, ("--grid", 0.25), (2, 3), {"start": 2.25}, -1, "usage"),
            ("velocity", -200, (), (1, 2, 3), {"velocity": 1}, 1.5, "usage"),
            ("humanize", 0.01, ("--seed", 33, "--from-beat", 1), (2, 3), None, -1, "usage"),
        )
        with ExtensionDouble(self.listener) as server:
            original = deepcopy(server.traced.notes)
            for note in original[1:]:
                note.start_time = 2.1875
            for operation, amount, filters, ids, fields, invalid, failure in cases:
                with self.subTest(operation=operation):
                    server.traced.notes = deepcopy(original)
                    baseline = self.call(*read)["extended_notes"]
                    args = ("clip", "transform", operation, "--track", "Drums", "--scene", 1, *filters, "--amount")
                    preview = self.call(*args, amount, "--dry-run")
                    self.assertEqual(self.call(*read)["extended_notes"], baseline)
                    self.assertEqual(tuple(item["note_id"] for item in preview["changes"]), ids)
                    if fields is not None:
                        self.assertEqual([item["fields"] for item in preview["changes"]], [fields] * len(ids))
                    self.call(*args, invalid, code=failure)
                    applied = self.call(*args, amount)
                    self.assertEqual(applied["changes"], preview["changes"])
                    patches = {item["note_id"]: item["fields"] for item in applied["changes"]}
                    self.assertEqual(self.call(*read)["extended_notes"],
                                     [note | patches.get(note["note_id"], {}) for note in baseline])

    def test_native_transform_rejects_stale_notes_and_never_retries_an_uncertain_write(self):
        args = ("clip", "transform", "velocity", "--track", "Drums", "--scene", 1, "--amount", 5)
        address = f"{PREFIX}/notes/patch"
        with ExtensionDouble(self.listener) as server:
            def stale(peer, params):
                server.traced.notes[0].release_velocity = 51
                peer.reply(address, peer.handle(address, params))

            server.next(address, stale)
            self.call(*args, code="extension_rejected")
            self.assertEqual([note.velocity for note in server.traced.notes], [90, 90, 90])
            server.traced.is_recording = True
            self.call(*args, code="extension_rejected")
            server.traced.is_recording = False
            self.assertEqual(self.call(*args[:-1], 0)["status"], "unchanged")

            def applied_reply_lost(peer, params):
                peer.handle(address, params)

            server.next(address, applied_reply_lost)
            result = self.call(*args, code="transform_unverified")
            self.assertEqual(result["error"]["cause"], "extension_timeout")
            self.assertEqual([note.velocity for note in server.traced.notes], [95, 95, 95])
            self.assertEqual(server.counts[address], 3)
            bad_apply = server.traced.apply_note_modifications

            def changed_release(notes):
                bad_apply(notes)
                server.traced.notes[0].release_velocity = 0

            server.traced.apply_note_modifications = changed_release
            result = self.call(*args, code="transform_unverified")
            self.assertIn("different note IDs, fields or playback bounds", result["error"]["message"])
            self.call("clip", "transform", "velocity", "--track", "Drums", "--scene", 3,
                      "--amount", 5, code="empty_slot")
            self.call("clip", "transform", "transpose", "--track", "Drums", "--scene", 1,
                      "--amount", 128, code="transform_out_of_range")

            snapshot = json.loads(server.callbacks[f"{PREFIX}/notes/read"]((1, "[0,1]"))[2])
            probe = server.callbacks[address]
            for changes in ([[2, {}]], [[2, {"mute": True}]], [[2, {"velocity": 0}]],
                            [[2, {"pitch": 128}]], [[2, {"duration": -1}]], [[2, {"start": "bad"}]],
                            [[2, {"start": 4}]], [[2, {"velocity": 70}], [2, {"velocity": 72}]]):
                with self.subTest(changes=changes):
                    self.assertEqual(probe((1, json.dumps([0, 1, snapshot["revision"], changes])))[1], "rejected")

    def test_groove_assignment_binds_pool_and_retains_session_note_fields(self):
        args = ("clip", "groove", "--track", "Drums", "--scene", 1)
        address = f"{PREFIX}/groove/assign"
        with ExtensionDouble(self.listener) as server:
            clip = server.traced
            original = deepcopy(clip.notes)
            first, second = [SimpleNamespace(_live_ptr=index, name=name, base=3, timing_amount=100.0,
                                             random_amount=0.0, velocity_amount=0.0, quantization_amount=0.0)
                             for index, name in ((10, "Swing 66"), (11, "Swing 54"))]
            server.native_song.groove_pool = SimpleNamespace(grooves=[first, second])
            server.native_song.groove_amount = 0
            clip.has_groove = True
            clip.groove = first
            pool = self.call("song", "grooves")
            self.assertEqual([row["name"] for row in pool["grooves"]], ["Swing 66", "Swing 54"])
            server.next(f"{PREFIX}/groove/pool", dropped)
            self.call("song", "grooves", code="extension_timeout")
            self.assertEqual(self.call(*args)["groove"], pool["grooves"][0])
            self.call(*args, "--dry-run", code="usage")
            self.call(*args, "--name", "Missing", code="extension_rejected")
            server.native_song.groove_pool.grooves.append(SimpleNamespace(**(vars(second) | {"_live_ptr": 12})))
            self.call(*args, "--name", "Swing 54", code="extension_rejected")
            server.native_song.groove_pool.grooves.pop()
            server.native_song.is_playing = True
            self.call(*args, "--name", "Swing 54", code="extension_rejected")
            server.native_song.is_playing = False
            self.assertEqual(self.call(*args, "--name", "Swing 66")["status"], "unchanged")
            self.assertEqual(self.call(*args, "--name", "Swing 54", "--dry-run")["after"], pool["grooves"][1])

            def stale(peer, params):
                second.timing_amount = 75.0
                peer.reply(address, peer.handle(address, params))

            server.next(address, stale)
            self.call(*args, "--name", "Swing 54", code="extension_rejected")
            self.assertIs(clip.groove, first)
            self.assertEqual(self.call(*args, "--name", "Swing 54")["status"], "verified")
            self.assertEqual(self.call(*args)["groove"]["timing"], 75.0)
            self.assertEqual(clip.notes, original)

            def applied_reply_lost(peer, params):
                peer.handle(address, params)

            server.next(address, applied_reply_lost)
            self.call(*args, "--name", "Swing 66", code="groove_unverified")
            self.assertIs(clip.groove, first)
            self.assertEqual(clip.notes, original)
            self.assertEqual(server.counts[address], 3)

    def test_session_split_keeps_stable_ids_and_preserves_source_on_partial_write(self):
        args = ("clip", "split", "--track", "Drums", "--scene", 1,
                "--left-scene", 2, "--right-scene", 3, "--at", 1)
        address = f"{PREFIX}/phrase/split"
        with ExtensionDouble(self.listener) as server:
            source, left, right = server.native.clip_slots
            for destination in (left, right):
                destination.has_clip = destination.is_group_slot = False
                destination.clip = None
            original = deepcopy(source.clip.notes)

            def duplicate(slot):
                clip = deepcopy(source.clip)
                clip._live_ptr = id(clip)
                slot.clip = clip
                slot.has_clip = True

            source.duplicate_clip_to = duplicate
            self.call(*args[:-1], 0.125, code="extension_rejected")
            source.clip.is_recording = True
            self.call(*args, code="extension_rejected")
            source.clip.is_recording = False
            source.clip.has_envelopes = True
            self.call(*args, "--dry-run", code="extension_rejected")
            source.clip.has_envelopes = False
            left.has_clip = True
            self.call(*args, "--dry-run", code="extension_rejected")
            left.has_clip = False
            self.call(*args[:-1], 0, "--dry-run", code="extension_rejected")
            self.call(*args[:-1], 3, "--dry-run", code="extension_rejected")
            preview = self.call(*args, "--dry-run")
            self.assertEqual([part["note_ids"] for part in preview["parts"]], [[1], [2, 3]])
            self.assertFalse(left.has_clip or right.has_clip)

            def stale(peer, params):
                source.clip.notes[0].probability = 0.33
                peer.reply(address, peer.handle(address, params))

            server.next(address, stale)
            self.call(*args, code="extension_rejected")
            self.assertFalse(left.has_clip or right.has_clip)
            source.clip.notes = deepcopy(original)

            def bad_duplicate(slot):
                duplicate(slot)
                slot.clip.notes.clear()

            source.duplicate_clip_to = bad_duplicate
            bad_copy = self.call(*args, code="split_unverified")["error"]
            self.assertEqual(bad_copy["completed"], [])
            self.assertIn("did not match the source", bad_copy["detail"])
            left.clip, left.has_clip = None, False

            def dropped_note_write(slot):
                duplicate(slot)
                slot.clip.remove_notes_by_id = lambda ids: None

            source.duplicate_clip_to = dropped_note_write
            bad_edit = self.call(*args, code="split_unverified")["error"]
            self.assertEqual(bad_edit["completed"], [])
            self.assertIn("planned notes", bad_edit["detail"])
            left.clip, left.has_clip = None, False

            def blocked_right(slot):
                if slot is right:
                    raise RuntimeError("Second copy pending")
                duplicate(slot)

            source.duplicate_clip_to = blocked_right
            output = self.call(*args, code="split_unverified")["error"]
            self.assertEqual([part["scene"] for part in output["completed"]], [2])
            self.assertEqual(output["unresolved"]["scene"], 3)
            self.assertEqual(source.clip.notes, original)
            left.clip, left.has_clip = None, False
            source.duplicate_clip_to = duplicate
            self.assertEqual(self.call(*args)["parts"], preview["parts"])
            self.assertEqual((left.clip.loop_start, left.clip.loop_end), (0, 1))
            self.assertEqual((right.clip.start_marker, right.clip.end_marker), (1, 4))
            self.assertEqual(left.clip.notes + right.clip.notes, original)
            self.assertEqual(source.clip.notes, original)

    def test_notes_only_merge_reads_extended_fields_and_keeps_source_clips(self):
        def note_specification(pitch, start_time, duration, velocity, mute, probability, deviation, release):
            return SimpleNamespace(pitch=pitch, start_time=start_time, duration=duration, velocity=velocity,
                                   mute=mute, probability=probability, velocity_deviation=deviation,
                                   release_velocity=release)

        live_clip = SimpleNamespace(MidiNoteSpecification=note_specification)
        args = ("clip", "merge", "--track", "Drums", "--scene", 1, "--append-scene", 2, "--to-scene", 3)
        address = f"{PREFIX}/phrase/merge"
        with patch.dict(sys.modules, {"Live.Clip": live_clip}), ExtensionDouble(self.listener) as server:
            first, second, destination = server.native.clip_slots
            destination.is_group_slot = False
            created = []

            def create(length):
                clip = NativeClip("Merged")
                clip.notes.clear()
                clip.length = clip.end_marker = clip.loop_end = length
                def add(specs):
                    for index, note in enumerate(specs, 1):
                        note.note_id = index
                    clip.notes = list(specs)
                    created.extend(specs)

                clip.add_new_notes = add
                destination.clip = clip
                destination.has_clip = True

            destination.create_clip = create
            later = deepcopy(second.clip.notes)
            second.clip.start_marker = 1.0
            self.call(*args, "--notes-only", code="extension_rejected")
            second.clip.start_marker = 0.0
            self.call(*args, code="usage")
            server.native_song.is_playing = True
            self.call(*args, "--notes-only", "--dry-run", code="extension_rejected")
            server.native_song.is_playing = False
            destination.has_clip = True
            self.call(*args, "--notes-only", "--dry-run", code="extension_rejected")
            destination.has_clip = False
            second.clip.looping = False
            self.call(*args, "--notes-only", "--dry-run", code="extension_rejected")
            second.clip.looping = True
            second.clip.notes[0].duration = 5
            self.call(*args, "--notes-only", "--dry-run", code="extension_rejected")
            second.clip.notes = deepcopy(later)
            earlier = deepcopy(first.clip.notes)
            first.clip.notes.clear()
            second.clip.notes.clear()
            self.call(*args, "--notes-only", "--dry-run", code="extension_rejected")
            first.clip.notes = earlier
            second.clip.notes = deepcopy(later)
            plan = self.call(*args, "--notes-only", "--dry-run")
            self.assertEqual((plan["second_start_beat"], plan["note_count"]), (4, 6))
            self.assertFalse(destination.has_clip)

            def stale(peer, params):
                second.clip.notes[0].velocity_deviation = 9
                peer.reply(address, peer.handle(address, params))

            server.next(address, stale)
            self.call(*args, "--notes-only", code="extension_rejected")
            self.assertFalse(destination.has_clip)
            second.clip.notes = later
            first_before = deepcopy(first.clip.notes)

            destination.create_clip = lambda _: None
            missing = self.call(*args, "--notes-only", code="merge_unverified")["error"]
            self.assertEqual(missing["stage"], "create_clip")
            self.assertFalse(destination.has_clip)

            def create_without_note_write(length):
                create(length)
                destination.clip.add_new_notes = lambda specs: None

            destination.create_clip = create_without_note_write
            lost_notes = self.call(*args, "--notes-only", code="merge_unverified")["error"]
            self.assertEqual(lost_notes["stage"], "add_notes")
            self.assertTrue(destination.has_clip)
            self.assertEqual(destination.clip.notes, [])
            destination.clip, destination.has_clip = None, False
            destination.create_clip = create

            result = self.call(*args, "--notes-only")
            self.assertEqual(result["length_beats"], 8)
            self.assertEqual(sorted(item.start_time for item in created), [0, 2, 2, 4, 6, 6])
            self.assertTrue(all((item.probability, item.velocity_deviation, item.release_velocity) == (0.45, 3, 38)
                                for item in created))
            self.assertEqual(first.clip.notes, first_before)
            self.assertEqual(second.clip.notes, later)

    def test_scene_placement_skips_empty_slots_and_stops_on_overlap(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8", "--section", "2", "12")
        with ExtensionDouble(self.listener) as server:
            plan = self.call(*args, "--dry-run")
            self.assertEqual([clip["start_beat"] for clip in plan["placements"]], [8, 12])
            self.assertEqual([slot["track_index"] for slot in plan["skipped"]], [2, 2])
            self.assertEqual(server.native.arrangement_clips, [])
            self.call(*args[:-1], "11", code="extension_rejected")
            self.assertEqual(self.call(*args)["status"], "verified")
            self.assertEqual([(clip.start_time, clip.end_time) for clip in server.native.arrangement_clips],
                             [(8, 12), (12, 16)])
            self.call(*args, code="extension_rejected")
            self.assertEqual(len(server.native.arrangement_clips), 2)

    def test_arrangement_section_preserves_source_tracks_offsets_and_gaps(self):
        args = ("arrangement", "duplicate-section", "--range", 0, 12, "--to", 24)
        address = f"{PREFIX}/arrangement/section-duplicate"
        with ExtensionDouble(self.listener) as server:
            tracks = server.native_song.tracks
            first = tracks[0].duplicate_clip_to_arrangement(NativeClip("Intro"), 0)
            later = tracks[1].duplicate_clip_to_arrangement(NativeAudio("Fill"), 8)
            self.call(*args[:3], 16, 20, "--to", 24, code="extension_rejected")
            self.call(*args[:-1], 1e300, code="extension_rejected")
            server.native_song.is_playing = True
            self.call(*args, code="extension_rejected")
            server.native_song.is_playing = False
            self.call(*args[:-1], 4, code="extension_rejected")
            self.call(*args[:3], 1, 12, "--to", 24, code="extension_rejected")
            occupied = tracks[1].duplicate_clip_to_arrangement(NativeAudio("Existing"), 28)
            self.call(*args, code="extension_rejected")
            tracks[1].arrangement_clips.remove(occupied)
            first.has_envelopes = True
            self.call(*args, code="extension_rejected")
            first.has_envelopes = False
            plan = self.call(*args, "--dry-run")
            self.assertEqual(plan["destination"], [24, 36])
            self.assertEqual([(row["track"], row["source_start_beat"], row["start_beat"]) for row in plan["placements"]],
                             [("Drums", 0, 24), ("Audio", 8, 32)])

            def changed(peer, params):
                first.notes[0].velocity = 70
                peer.reply(address, peer.handle(address, params))

            server.next(address, changed)
            self.call(*args, code="extension_rejected")
            self.assertEqual([track.arrangement_clips for track in tracks], [[first], [later]])
            self.assertEqual(self.call(*args)["placements"], plan["placements"])
            self.assertEqual([[clip.start_time for clip in track.arrangement_clips] for track in tracks],
                             [[0, 24], [8, 32]])
            self.assertEqual(tracks[0].arrangement_clips[1].notes, first.notes)
            self.assertEqual(tracks[1].arrangement_clips[1].warp_markers, later.warp_markers)

    def test_arrangement_move_verifies_destination_before_removing_exact_source(self):
        args = ("arrangement", "move-clip", "--track-index", 1, "--range", 0, 4, "--to", 12)
        with ExtensionDouble(self.listener) as server:
            track = server.native
            duplicate, delete = track.duplicate_clip_to_arrangement, track.delete_clip
            source = duplicate(server.traced, 0)
            neighbor = duplicate(server.traced, 16)
            self.call(*args[:5], 1, 4, "--to", 12, code="extension_rejected")
            track.is_frozen = True
            self.call(*args, code="extension_rejected")
            track.is_frozen = False
            track.delete_clip = None
            self.call(*args, code="extension_rejected")
            track.delete_clip = delete
            self.call(*args[:-1], 2, code="extension_rejected")
            self.call(*args[:-1], 16, code="extension_rejected")
            plan = self.call(*args, "--dry-run")
            self.assertEqual(plan["placements"][0]["start_beat"], 12)
            self.assertEqual(track.arrangement_clips, [source, neighbor])

            def damaged_copy(clip, beat):
                result = duplicate(clip, beat)
                result.notes[0].probability = 0.1
                return result

            track.duplicate_clip_to_arrangement = damaged_copy
            error = self.call(*args, code="placement_unverified")["error"]
            self.assertEqual(error["phase"], "copy")
            self.assertEqual(track.arrangement_clips[:2], [source, neighbor])
            delete(track.arrangement_clips[-1])
            track.duplicate_clip_to_arrangement = duplicate

            def failed_removal(clip):
                self.assertIs(clip, source)

            track.delete_clip = failed_removal
            error = self.call(*args, code="placement_unverified")["error"]
            self.assertEqual(error["phase"], "remove-source")
            self.assertEqual(track.arrangement_clips[:2], [source, neighbor])
            self.assertEqual(track.arrangement_clips[-1].notes, source.notes)
            delete(track.arrangement_clips[-1])
            track.delete_clip = delete
            self.assertEqual(self.call(*args)["placements"], plan["placements"])
            self.assertEqual([clip.start_time for clip in track.arrangement_clips], [16, 12])
            self.assertEqual(track.arrangement_clips[-1].notes, source.notes)

    def test_arrangement_trim_preserves_loop_and_note_ids_in_one_undo_step(self):
        class TimelineClip(NativeClip):
            _looping = True
            resize = True

            @property
            def looping(self):
                return self._looping

            @looping.setter
            def looping(self, value):
                self._looping = value
                if not value and self.resize:
                    self.end_time = self.start_time + self.loop_end - self.loop_start

        args = ("arrangement", "trim-clip", "--track-index", 1, "--range", 40, 44, "--end", 43)
        address = f"{PREFIX}/arrangement/trim-clip"
        with ExtensionDouble(self.listener) as server:
            track = server.native
            clip = TimelineClip("Trim")
            clip.start_time, clip.end_time = 40, 44
            neighbor = track.duplicate_clip_to_arrangement(server.traced, 44)
            track.arrangement_clips.insert(0, clip)
            steps = []
            server.native_song.begin_undo_step = lambda: steps.append("begin")
            server.native_song.end_undo_step = lambda: steps.append("end")
            self.call(*args[:-1], 44, code="extension_rejected")
            clip.start_marker = 0.125
            self.call(*args, code="extension_rejected")
            clip.start_marker = 0
            clip.has_envelopes = True
            self.call(*args, code="extension_rejected")
            clip.has_envelopes = False
            plan = self.call(*args, "--dry-run")
            self.assertEqual(steps, [])
            self.assertEqual(clip.end_time, 44)

            def changed(peer, params):
                clip.notes[0].note_id = 102
                peer.reply(address, peer.handle(address, params))

            server.next(address, changed)
            self.call(*args, code="extension_rejected")
            self.assertEqual(steps, [])
            notes = deepcopy(clip.notes)
            clip.resize = False
            outcome = self.call(*args, code="placement_unverified")
            self.assertEqual(outcome["error"]["phase"], "trim")
            self.assertEqual(steps, ["begin", "end"])
            clip.resize = True
            self.assertEqual(self.call(*args)["placements"], plan["placements"])
            self.assertEqual((clip.start_time, clip.end_time, clip.end_marker, clip.loop_end, clip.looping),
                             (40, 43, 4, 4, True))
            self.assertEqual(clip.notes, notes)
            self.assertEqual(track.arrangement_clips, [clip, neighbor])
            self.assertEqual(steps, ["begin", "end", "begin", "end"])

    def test_scene_placement_observes_partial_copy_without_replaying(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8", "--section", "2", "12")
        with ExtensionDouble(self.listener) as server:
            self.call(*args[:-1], "nan", code="usage")
            self.call(*args[:-1], "bar", code="usage")
            self.call("arrangement", "place-scenes", "--section", "3", "4", code="extension_rejected")
            server.native_song.is_playing = True
            self.call(*args, code="extension_rejected")
            server.native_song.is_playing = False
            copy = server.native.duplicate_clip_to_arrangement

            def moved_copy(clip, start):
                return copy(clip, start if start == 8 else start + 0.5)

            server.native.duplicate_clip_to_arrangement = moved_copy
            output = self.call(*args, code="placement_unverified")["error"]
            self.assertEqual([item["start_beat"] for item in output["completed"]], [8])
            self.assertEqual(output["unresolved"]["start_beat"], 12)
            self.assertEqual([clip.start_time for clip in server.native.arrangement_clips], [8, 12.5])
            self.assertEqual(server.counts[f"{PREFIX}/arrangement/place"], 1)

    def test_scene_placement_rechecks_set_and_supports_warped_audio(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8")
        address = f"{PREFIX}/arrangement/place"
        with ExtensionDouble(self.listener) as server:
            audio = NativeAudio("Test Signal")
            track = server.native_song.tracks[1]
            track.clip_slots[0] = SimpleNamespace(has_clip=True, clip=audio)
            audio.warping = False
            server.native_song.tempo = 124.0
            server.native_song.tempo_follower_enabled = server.native_song.is_ableton_link_enabled = False
            server.native_song.master_track.mixer_device = SimpleNamespace(
                song_tempo=SimpleNamespace(automation_state=0))
            self.call(*args, code="extension_rejected")
            audio.warping = True
            track.is_frozen = True
            self.call(*args, code="extension_rejected")
            track.is_frozen = False
            audio.start_marker = 0.25
            self.call(*args, code="extension_rejected")
            audio.start_marker = 0

            def change_track_order(peer, params):
                server.native_song.tracks.reverse()
                peer.reply(address, peer.handle(address, params))

            server.next(address, change_track_order)
            self.call(*args, code="extension_rejected")
            self.assertEqual(track.arrangement_clips, [])
            server.native_song.tracks.reverse()
            server.next(address, dropped)
            self.assertEqual(self.call(*args, code="placement_unverified")["error"]["cause"], "extension_timeout")
            self.assertEqual(self.call(*args)["status"], "verified")
            self.assertEqual(track.arrangement_clips[0].file_path, audio.file_path)

    def test_unwarped_placement_verifies_the_full_sample_at_fixed_tempo(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8")
        address = f"{PREFIX}/arrangement/place"
        with ExtensionDouble(self.listener) as server:
            song = server.native_song
            song.tempo = 124.0
            song.tempo_follower_enabled = song.is_ableton_link_enabled = False
            parameter = SimpleNamespace(automation_state=0)
            song.master_track.mixer_device = SimpleNamespace(song_tempo=parameter)
            track = song.tracks[1]
            audio = NativeAudio("Test Signal")
            audio.warping = audio.looping = False
            audio.loop_end = 2
            del audio.warp_markers
            track.clip_slots[0] = SimpleNamespace(has_clip=True, clip=audio)
            self.assertIn("native copy span", self.call(*args, code="extension_rejected")["error"]["message"])
            song.tempo = 120.0
            parameter.automation_state = 2
            self.assertIn("fixed", self.call(*args, code="extension_rejected")["error"]["message"])
            parameter.automation_state = 0
            audio.loop_end = 1.5
            self.assertIn("whole sample", self.call(*args, code="extension_rejected")["error"]["message"])
            audio.loop_end = 2
            plan = self.call(*args, "--dry-run")["placements"][1]
            self.assertEqual((plan["end_beat"], plan["tempo_bpm"], plan["sample_duration_seconds"]), (12, 120, 2))

            def change_tempo(peer, params):
                song.tempo = 124.0
                peer.reply(address, peer.handle(address, params))

            server.next(address, change_tempo)
            self.call(*args, code="extension_rejected")
            self.assertEqual(track.arrangement_clips, [])
            self.assertEqual(server.native.arrangement_clips, [])
            song.tempo = 120.0
            self.assertEqual(self.call(*args)["placements"][1], plan)
            self.assertEqual(track.arrangement_clips[0].loop_end, 2)

    def test_warped_placement_checks_preview_and_copied_markers(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8")
        address = f"{PREFIX}/arrangement/place"
        with ExtensionDouble(self.listener) as server:
            track = server.native
            source = NativeAudio("Signal")
            track.clip_slots[0].clip = source

            def change_source(peer, params):
                source.warp_markers[1].beat_time = 1.25
                peer.reply(address, peer.handle(address, params))

            server.next(address, change_source)
            self.call(*args, code="extension_rejected")
            self.assertFalse(track.arrangement_clips)
            copy = track.duplicate_clip_to_arrangement

            def change_copy(clip, start):
                result = copy(clip, start)
                result.warp_markers[1].beat_time = 1
                return result

            track.duplicate_clip_to_arrangement = change_copy
            result = self.call(*args, code="placement_unverified")["error"]
            self.assertEqual(result["unresolved"]["name"], "Signal")
            self.assertEqual(len(track.arrangement_clips), 1)

    def test_placement_detects_a_shifted_region_with_unchanged_length(self):
        args = ("arrangement", "place-scenes", "--section", "1", "8")
        address = f"{PREFIX}/arrangement/place"
        with ExtensionDouble(self.listener) as server:
            track = server.native
            source = NativeAudio("Signal")
            source.end_marker = source.loop_end = source.length = 2.0
            track.clip_slots[0].clip = source

            def shift(clip):
                clip.start_marker = clip.loop_start = 1.0
                clip.end_marker = clip.loop_end = 3.0

            def change_source(peer, params):
                shift(source)
                peer.reply(address, peer.handle(address, params))

            server.next(address, change_source)
            self.call(*args, code="extension_rejected")
            self.assertFalse(track.arrangement_clips)
            source.start_marker = source.loop_start = 0.0
            source.end_marker = source.loop_end = 2.0
            duplicate = track.duplicate_clip_to_arrangement

            def change_copy(clip, start):
                copy = duplicate(clip, start)
                shift(copy)
                return copy

            track.duplicate_clip_to_arrangement = change_copy
            result = self.call(*args, code="placement_unverified")["error"]
            self.assertEqual(result["unresolved"]["name"], "Signal")
            self.assertEqual(len(track.arrangement_clips), 1)

    def test_extension_reads_reject_malformed_and_stale_replies(self):
        args = ("clip", "read", "--track", "Drums", "--scene", "1", "--extended")
        read_address = f"{PREFIX}/notes/read"
        with ExtensionDouble(self.listener) as server:
            for reply in (("ok", "not JSON"), ("ok", "[]"), ("ok", "{}"), ("unknown", "host failure")):
                server.next(read_address, lambda peer, params: peer.reply(read_address, (params[0], *reply)))
                self.call(*args, code="extension_error" if reply[0] == "unknown" else "unexpected_reply")

            def invalid_note(peer, params):
                nonce, _, payload = peer.callbacks[read_address](params)
                snapshot = json.loads(payload)
                snapshot["notes"][0][1] = 128
                peer.reply(read_address, (nonce, "ok", json.dumps(snapshot)))

            server.next(read_address, invalid_note)
            self.call(*args, code="unexpected_reply")
            server.traced.is_midi_clip = False
            self.call(*args, code="extension_rejected")
            self.assertEqual(server.counts[f"{PREFIX}/notes/shift"], 0)

    def test_envelope_point_preserves_boundaries_and_surrounding_events(self):
        args = ("--track", "Drums", "--scene", "1", "--volume")
        edit = ("envelope", "set-point", *args, "--start", "1", "--end", "3", "--beat", "2", "--value", "0.55")
        live_envelope = ModuleType("Live.Envelope")
        live_envelope.EnvelopeEvent = Envelope.event
        live_envelope.EnvelopeEventControlCoefficients = Envelope.coefficients
        with ExtensionDouble(self.listener) as server, patch.dict(sys.modules, {"Live.Envelope": live_envelope}):
            before = self.call("envelope", "read", *args)["points"]
            self.assertEqual(self.call(*edit, "--dry-run")["before"], before[2] | {"value": 0.7})
            self.assertEqual(server.traced.envelope.events[2].value, 0.7)
            self.call(*edit[:-1], "1.1", code="extension_rejected")
            self.assertEqual(self.call(*edit)["status"], "verified")
            after = self.call("envelope", "read", *args, "--sample-beat", "2")
            self.assertEqual(after["points"], [*before[:2], before[2] | {"stored_value": 0.55}, *before[3:]])
            self.assertEqual(after["samples"], [{"beat": 2, "value": 0.55}])
            self.call("envelope", "read", *args, "--sample-beat", "9", code="extension_rejected")

    def test_envelope_aborts_after_unexpected_removal_and_lost_apply(self):
        lane = ("--track", "Drums", "--scene", "1", "--device", "1", "--parameter", "1")
        edit = ("envelope", "set-point", *lane, "--start", "1", "--end", "3", "--beat", "2", "--value", "0.55")
        address = f"{PREFIX}/envelope/point"
        live_envelope = ModuleType("Live.Envelope")
        live_envelope.EnvelopeEvent = Envelope.event
        live_envelope.EnvelopeEventControlCoefficients = Envelope.coefficients
        with ExtensionDouble(self.listener) as server, patch.dict(sys.modules, {"Live.Envelope": live_envelope}):
            read = ("envelope", "read", "--track", "Drums", "--scene", "1", "--device", "1")
            self.call(*read, code="usage")
            self.call(*read, "--parameter", "1", "--sample-beat", "inf", code="usage")
            self.call(*edit[:-1], "nan", code="usage")
            server.traced.envelope = None
            self.assertTrue(self.call(*edit, "--dry-run")["creates_envelope"])
            self.assertEqual(self.call(*edit)["status"], "verified")
            self.assertEqual(self.call(*edit)["status"], "verified")
            server.traced.envelope = Envelope()
            server.next(address, dropped, offset=2)
            output = self.call(*edit, code="envelope_unverified")["error"]
            self.assertEqual(output["cause"], "extension_timeout")

            envelope = server.traced.envelope
            delete = envelope.delete_events_in_range

            def delete_neighbor(start, end):
                delete(start, end)
                envelope.events.pop(3)

            envelope.delete_events_in_range = delete_neighbor
            output = self.call(*edit, code="envelope_unverified")["error"]
            self.assertEqual(output["unresolved"], "remove_point")
            self.assertNotIn(2, envelope.events)

            server.traced.envelope = Envelope()
            original = server.traced.envelope.create_event

            def create_wrong_value(event):
                event.value += 0.1
                original(event)

            server.traced.envelope.create_event = create_wrong_value
            output = self.call(*edit, code="envelope_unverified")["error"]
            self.assertAlmostEqual(output["observed"][2]["stored_value"], 0.65)

    def test_warp_add_and_move_preserve_media_and_other_anchors(self):
        args = ("--track", "Audio", "--scene", "1")
        add = ("warp", "add", *args, "--sample-seconds", "1")
        move = ("warp", "move", *args, "--beat", "2", "--to-beat", "2.25")
        live_clip = ModuleType("Live.Clip")
        live_clip.WarpMarker = lambda sample, beat: SimpleNamespace(beat_time=beat, sample_time=sample)
        with ExtensionDouble(self.listener) as server, patch.dict(sys.modules, {"Live.Clip": live_clip}):
            track = server.native_song.tracks[1]
            audio = NativeAudio("Test Signal")
            track.clip_slots[0] = SimpleNamespace(has_clip=True, clip=audio)
            before = self.call("warp", "read", *args)
            self.call("warp", "read", "--track", "Drums", "--scene", "1", code="extension_rejected")
            self.call(*add[:-1], "0", code="extension_rejected")
            self.assertEqual(self.call(*add, "--dry-run")["after"], {"beat": 2, "sample_seconds": 1})
            self.assertEqual(self.call(*add)["status"], "verified")
            self.call(*move[:-1], "3", code="extension_rejected")
            audio.is_playing = True
            self.call(*move, code="extension_rejected")
            audio.is_playing = False
            self.assertEqual(self.call(*move)["status"], "verified")
            after = self.call("warp", "read", *args)
            inserted = {"beat": 2.25, "sample_seconds": 1, "hidden": False}
            self.assertEqual(after, before | {"markers": [*before["markers"][:2], inserted, *before["markers"][2:]]})
            self.call(*add[:-1], "nan", code="usage")
            self.call(*add[:-1], "3", code="extension_rejected")
            address = f"{PREFIX}/warp/edit"
            server.next(address, dropped, offset=2)
            output = self.call(*move[:-3], "2.25", "--to-beat", "2.5", code="warp_unverified")["error"]
            self.assertEqual(output["cause"], "extension_timeout")
            read = f"{PREFIX}/warp/read"
            server.next(read, lambda peer, params: peer.reply(read, (params[0], "ok", '{"markers":[[]]}')))
            self.call("warp", "read", *args, code="unexpected_reply")

    def test_warp_delete_preserves_outer_anchors_and_rechecks_marker_identity(self):
        slot_options = ("--track", "Audio", "--scene", 1)
        args = ("warp", "delete", *slot_options, "--beat", 1)
        address = f"{PREFIX}/warp/edit"
        with ExtensionDouble(self.listener) as server:
            clip = NativeAudio("Warped Test")
            server.native_song.tracks[1].clip_slots[0] = SimpleNamespace(has_clip=True, clip=clip)
            before = self.call("warp", "read", *slot_options)
            self.call(*args[:-1], 0, code="extension_rejected")
            self.call(*args[:-1], 3, code="extension_rejected")
            self.call(*args[:-1], 4, code="extension_rejected")
            preview = self.call(*args, "--dry-run")
            self.assertEqual(preview["before"], {"beat": 1, "sample_seconds": 0.5})
            self.assertIsNone(preview["after"])
            self.assertEqual(self.call("warp", "read", *slot_options), before)

            def stale(peer, params):
                clip.warp_markers[1].sample_time = 0.7
                peer.reply(address, peer.handle(address, params))

            server.next(address, stale, offset=2)
            self.call(*args, code="extension_rejected")
            self.assertEqual(len(clip.warp_markers), 4)
            clip.warp_markers[1].sample_time = 0.5
            self.assertEqual(self.call(*args)["status"], "verified")
            after = self.call("warp", "read", *slot_options)
            self.assertEqual(after["markers"], before["markers"][:1] + before["markers"][2:])
            self.assertEqual(after["playback_region"], before["playback_region"])
            self.assertEqual(after["file_path"], before["file_path"])

    def test_read_take_lanes_and_group_structure(self):
        with ExtensionDouble(self.listener) as server:
            track = server.native_song.tracks[1]
            server.native.is_foldable = True
            track.group_track = server.native
            structure = self.call("song", "structure")
            self.assertEqual(structure["tracks"][1]["group_track_index"], 1)
            self.assertEqual(structure["returns"], [{"return_index": 1, "name": "A-Reverb"}])
            self.assertEqual(structure["master"], {"name": "Main"})
            read = ("arrangement", "take-lanes", "--track", "Audio")
            self.assertEqual(self.call(*read)["lanes"], [])
            take = NativeAudio("Take 1")
            take.start_time, take.end_time, take.warping = 8.0, 12.0, False
            track.take_lanes = [SimpleNamespace(name="First take", arrangement_clips=[take])]
            self.assertEqual(self.call(*read)["lanes"], [{"lane": 1, "name": "First take", "clips": [
                {"name": "Take 1", "start_beat": 8, "end_beat": 12, "type": "audio", "file_path": take.file_path,
                 "start_marker": 0, "end_marker": 4, "marker_time_basis": "seconds"}]}])
            address = f"{PREFIX}/arrangement/take-lanes"
            server.next(address, lambda peer, args: peer.reply(address, (args[0], "ok", '{}')))
            self.call(*read, code="set_changed")
            server.next(f"{PREFIX}/song/structure", dropped)
            self.call("song", "structure", code="extension_timeout")
