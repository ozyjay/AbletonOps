"""LiveOps execution routes and recorded verification."""


def report() -> dict:
    offline = [
        ("list-sets", "read"),
        ("library setup", "configure_and_index"),
        ("library refresh", "index"),
        ("library search", "read"),
        ("library browser-search", "read"),
        ("library browser-annotate", "index"),
        ("library browser-link-file", "index"),
        ("archive dependencies", "supplied_references"),
        ("archive dependencies --set", "saved_file_references"),
        ("archive snapshot", "preview_and_apply"),
        ("archive restore", "preview_and_apply"),
        ("archive retire", "preview_and_apply"),
        ("set plan-save-as", "preview"),
        ("set verify-save-as", "read_back"),
    ]
    operations = [{"command": command, "adapter": "filesystem", "mode": mode} for command, mode in offline]
    operations.extend(
        {"command": command, "adapter": "guided_live_ui", "mode": mode}
        for command, mode in (
            ("library plan-load", "preview"),
            ("library plan-native-device", "preview"),
            ("library verify-load", "read_back"),
            ("library verify-device-load", "read_back"),
        )
    )
    operations.extend((
        {"command": "set plan-open", "adapter": "live_log", "mode": "preview"},
        {"command": "set verify-open", "adapter": "live_log", "mode": "read_back"},
        {"command": "set plan-save", "adapter": "windows-uia", "mode": "preview"},
        {"command": "set apply-save", "adapter": "windows-uia", "mode": "dispatch_and_verify",
         "host_evidence": {"live_version": "12.4.16", "edition": "Suite", "locale": "English",
                           "record": "docs/development/liveops-lifecycle-verification.md#host-checks-on-9-december-2026"}},
        {"command": "set verify-save", "adapter": "windows-uia", "mode": "read_back"},
        {"command": "set apply-open", "adapter": "windows_process", "mode": "cold_open",
         "host_evidence": {"live_version": "12.4.16", "edition": "Suite", "locale": "English",
                           "record": "docs/development/liveops-proposal.md#project-and-set-lifecycle"}},
        {"command": "set apply-open", "adapter": "windows-uia", "mode": "prepared_dialog_open",
         "host_evidence": {"live_version": "12.4.17", "edition": "Suite", "locale": "English",
                           "record": "docs/development/liveops-lifecycle-verification.md#prepared-open-on-live-12417"}},
        {"command": "set apply-save-as", "adapter": "windows-uia", "mode": "prepared_dialog_save_as",
         "host_evidence": {"live_version": "12.4.16", "edition": "Suite", "locale": "English",
                           "record": "docs/development/liveops-proposal.md#project-and-set-lifecycle"}},
        {"command": "library stage-sample-bridge", "adapter": "filesystem", "mode": "stage_setup"},
        {"command": "library browser-refresh", "adapter": "livecontrol_browser", "mode": "index"},
        {"command": "library browser-resolve", "adapter": "livecontrol_browser", "mode": "read"},
        {"command": "library plan-native-insert", "adapter": "livecontrol_native_insert", "mode": "preview"},
        {"command": "library apply-native-insert", "adapter": "livecontrol_native_insert", "mode": "dispatch"},
        {"command": "library verify-native-insert", "adapter": "livecontrol_native_insert", "mode": "read_back"},
        {"command": "library plan-browser-load", "adapter": "livecontrol_browser_load", "mode": "preview"},
        {"command": "library apply-browser-load", "adapter": "livecontrol_browser_load", "mode": "dispatch"},
        {"command": "library verify-browser-load", "adapter": "livecontrol_browser_load", "mode": "read_back"},
        {"command": "library plan-sample-load", "adapter": "abletonosc_sample_bridge", "mode": "preview"},
        {"command": "library apply-sample-load", "adapter": "abletonosc_sample_bridge", "mode": "dispatch_and_verify",
         "host_evidence": {"live_version": "12.4.16", "edition": "Suite", "locale": "English",
                           "record": "docs/development/liveops-proposal.md#library-discovery-indexing-and-loading"}},
        {"command": "library verify-sample-load", "adapter": "abletonosc_sample_bridge", "mode": "read_back"},
        {"command": "library plan-live-clip-load", "adapter": "windows_live_clip_drop", "mode": "preview"},
        {"command": "library apply-live-clip-load", "adapter": "windows_live_clip_drop", "mode": "dispatch_and_verify"},
        {"command": "library verify-live-clip-load", "adapter": "windows_live_clip_drop", "mode": "read_back"},
        {"command": "render plan", "adapter": "guided_live_ui", "mode": "offline_preview"},
        {"command": "render apply", "adapter": "guided_live_ui", "mode": "handoff"},
        {"command": "render plan", "adapter": "windows-uia", "mode": "preview"},
        {"command": "render apply", "adapter": "windows-uia", "mode": "dispatch_and_verify",
         "host_evidence": {"live_version": "12.4.16", "edition": "Suite", "locale": "English",
                           "record": "livecontrol/docs/verification.md#6-december-2026-liveops-main-wav-render"}},
        {"command": "render verify", "adapter": "filesystem", "mode": "read_back"},
        {"command": "render recover", "adapter": "filesystem", "mode": "publish_staged_wav"},
    ))
    return {
        "operations": operations,
        "guided_host_evidence": {
            "platform": "Windows",
            "host": "Ableton Live 12 Suite",
            "read_back": "LiveControl via AbletonOSC",
            "date": "2026-12-09",
            "verified": [
                "new", "open", "first_save", "save", "automated_save_in_place", "save_as", "save_copy", "template",
                "dirty_switch_cancel", "dirty_switch_save", "dirty_switch_discard", "save_collision_decline",
                "sample_load", "automated_sample_load", "automated_sample_timeout_recovery",
                "rack_load", "native_device_load", "native_preset_load", "restored_set_reopen",
                "reopen_with_original_sample_unavailable", "plugin_dependency",
                "collect_all_and_save", "live_verified_retirement", "coordinated_mcp_writes", "live_mcp_main_render",
            ],
            "pending": [],
            "records": [
                "docs/development/liveops-lifecycle-verification.md",
                "docs/development/liveops-proposal.md",
            ],
        },
        "limitations": [
            "Host evidence describes recorded fixtures.",
            "Guided Live operations require observing the active Set, destination and dialogs in Live.",
            "Save in place requires the loopback Set identity bridge and a reviewed foreground Live window.",
            "Archive dependency reports classify supplied references and runtime requirements.",
            "Retirement relies on an operator's confirmation of the Live reopen and dependency review.",
            "Windows render dispatch requires a prepared Export dialog owned by the reviewed Live window and user-asserted constant tempo.",
        ],
    }
