{
  "patcher": {
    "fileversion": 1,
    "appversion": {
      "major": 8,
      "minor": 6,
      "revision": 0,
      "architecture": "x64",
      "modernui": 1
    },
    "classnamespace": "box",
    "rect": [
      50,
      50,
      980,
      880
    ],
    "openrect": [
      0,
      0,
      950,
      169
    ],
    "openinpresentation": 1,
    "devicewidth": 950,
    "default_fontsize": 11,
    "default_fontname": "Arial",
    "boxes": [
      {
        "box": {
          "id": "title",
          "maxclass": "comment",
          "patching_rect": [
            10,
            5,
            230,
            18
          ],
          "text": "ARTICULATION STEPPER",
          "fontsize": 15,
          "presentation": 1,
          "presentation_rect": [
            10,
            5,
            230,
            18
          ]
        }
      },
      {
        "box": {
          "id": "subtitle",
          "maxclass": "comment",
          "patching_rect": [
            250,
            5,
            330,
            18
          ],
          "text": "Direction selects one of three playing styles",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            250,
            5,
            330,
            18
          ]
        }
      },
      {
        "box": {
          "id": "state",
          "maxclass": "live.menu",
          "patching_rect": [
            10,
            30,
            210,
            24
          ],
          "varname": "articulation",
          "parameter_enable": 1,
          "presentation": 1,
          "presentation_rect": [
            10,
            30,
            210,
            24
          ],
          "items": [
            "Legato",
            "Staccato",
            "Pizzicato"
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Articulation",
              "parameter_shortname": "Articulation",
              "parameter_type": 2,
              "parameter_enum": [
                "Legato",
                "Staccato",
                "Pizzicato"
              ],
              "parameter_mmin": 0,
              "parameter_mmax": 2,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "select-msg",
          "maxclass": "newobj",
          "patching_rect": [
            20,
            210,
            100,
            22
          ],
          "text": "prepend select"
        }
      },
      {
        "box": {
          "id": "previous",
          "maxclass": "textbutton",
          "patching_rect": [
            235,
            30,
            72,
            24
          ],
          "text": "Previous",
          "presentation": 1,
          "presentation_rect": [
            235,
            30,
            72,
            24
          ],
          "parameter_enable": 0
        }
      },
      {
        "box": {
          "id": "previous-command",
          "maxclass": "message",
          "patching_rect": [
            235,
            210,
            72,
            22
          ],
          "text": "previous"
        }
      },
      {
        "box": {
          "id": "next",
          "maxclass": "textbutton",
          "patching_rect": [
            315,
            30,
            72,
            24
          ],
          "text": "Next",
          "presentation": 1,
          "presentation_rect": [
            315,
            30,
            72,
            24
          ],
          "parameter_enable": 0
        }
      },
      {
        "box": {
          "id": "next-command",
          "maxclass": "message",
          "patching_rect": [
            315,
            210,
            72,
            22
          ],
          "text": "next"
        }
      },
      {
        "box": {
          "id": "send",
          "maxclass": "textbutton",
          "patching_rect": [
            395,
            30,
            72,
            24
          ],
          "text": "Send",
          "presentation": 1,
          "presentation_rect": [
            395,
            30,
            72,
            24
          ],
          "parameter_enable": 0
        }
      },
      {
        "box": {
          "id": "send-command",
          "maxclass": "message",
          "patching_rect": [
            395,
            210,
            72,
            22
          ],
          "text": "send"
        }
      },
      {
        "box": {
          "id": "flush",
          "maxclass": "textbutton",
          "patching_rect": [
            475,
            30,
            72,
            24
          ],
          "text": "Release",
          "presentation": 1,
          "presentation_rect": [
            475,
            30,
            72,
            24
          ],
          "parameter_enable": 0
        }
      },
      {
        "box": {
          "id": "flush-command",
          "maxclass": "message",
          "patching_rect": [
            475,
            210,
            72,
            22
          ],
          "text": "flush"
        }
      },
      {
        "box": {
          "id": "inputcc-label",
          "maxclass": "comment",
          "patching_rect": [
            10,
            62,
            145,
            18
          ],
          "text": "Encoder CC",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            10,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "inputcc",
          "maxclass": "live.numbox",
          "patching_rect": [
            10,
            80,
            145,
            20
          ],
          "varname": "inputcc",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            10,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Encoder CC",
              "parameter_shortname": "Encoder CC",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 127,
              "parameter_initial": [
                20
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "inputcc-msg",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            300,
            190,
            22
          ],
          "text": "prepend config inputcc"
        }
      },
      {
        "box": {
          "id": "inputchannel-label",
          "maxclass": "comment",
          "patching_rect": [
            165,
            62,
            145,
            18
          ],
          "text": "Input ch (0 = any)",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            165,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "inputchannel",
          "maxclass": "live.numbox",
          "patching_rect": [
            165,
            80,
            145,
            20
          ],
          "varname": "inputchannel",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            165,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Input ch (0 = any)",
              "parameter_shortname": "Input ch (0 = any)",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 16,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "inputchannel-msg",
          "maxclass": "newobj",
          "patching_rect": [
            165,
            325,
            190,
            22
          ],
          "text": "prepend config inputchannel"
        }
      },
      {
        "box": {
          "id": "format-label",
          "maxclass": "comment",
          "patching_rect": [
            320,
            62,
            145,
            18
          ],
          "text": "Relative format",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            320,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "format",
          "maxclass": "live.menu",
          "patching_rect": [
            320,
            80,
            145,
            20
          ],
          "varname": "format",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            320,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Relative format",
              "parameter_shortname": "Relative format",
              "parameter_type": 2,
              "parameter_mmin": 0,
              "parameter_mmax": 3,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1,
              "parameter_enum": [
                "Binary offset",
                "2s complement",
                "Signed bit 1",
                "Signed bit 2"
              ]
            }
          },
          "items": [
            "Binary offset",
            "2s complement",
            "Signed bit 1",
            "Signed bit 2"
          ]
        }
      },
      {
        "box": {
          "id": "format-msg",
          "maxclass": "newobj",
          "patching_rect": [
            320,
            350,
            190,
            22
          ],
          "text": "prepend config format"
        }
      },
      {
        "box": {
          "id": "invert-label",
          "maxclass": "comment",
          "patching_rect": [
            475,
            62,
            145,
            18
          ],
          "text": "Reverse direction",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            475,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "invert",
          "maxclass": "live.numbox",
          "patching_rect": [
            475,
            80,
            145,
            20
          ],
          "varname": "invert",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            475,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Reverse direction",
              "parameter_shortname": "Reverse direction",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 1,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "invert-msg",
          "maxclass": "newobj",
          "patching_rect": [
            475,
            375,
            190,
            22
          ],
          "text": "prepend config invert"
        }
      },
      {
        "box": {
          "id": "outputmode-label",
          "maxclass": "comment",
          "patching_rect": [
            630,
            62,
            145,
            18
          ],
          "text": "Output mode",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            630,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "outputmode",
          "maxclass": "live.menu",
          "patching_rect": [
            630,
            80,
            145,
            20
          ],
          "varname": "outputmode",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            630,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Output mode",
              "parameter_shortname": "Output mode",
              "parameter_type": 2,
              "parameter_mmin": 0,
              "parameter_mmax": 1,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1,
              "parameter_enum": [
                "Keyswitch",
                "CC"
              ]
            }
          },
          "items": [
            "Keyswitch",
            "CC"
          ]
        }
      },
      {
        "box": {
          "id": "outputmode-msg",
          "maxclass": "newobj",
          "patching_rect": [
            630,
            400,
            190,
            22
          ],
          "text": "prepend config outputmode"
        }
      },
      {
        "box": {
          "id": "legato-label",
          "maxclass": "comment",
          "patching_rect": [
            10,
            108,
            145,
            18
          ],
          "text": "Legato note / CC value",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            10,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "legato",
          "maxclass": "live.numbox",
          "patching_rect": [
            10,
            126,
            145,
            20
          ],
          "varname": "legato",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            10,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Legato note / CC value",
              "parameter_shortname": "Legato note / CC value",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 127,
              "parameter_initial": [
                24
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "legato-msg",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            425,
            190,
            22
          ],
          "text": "prepend config legato"
        }
      },
      {
        "box": {
          "id": "staccato-label",
          "maxclass": "comment",
          "patching_rect": [
            165,
            108,
            145,
            18
          ],
          "text": "Staccato note / CC value",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            165,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "staccato",
          "maxclass": "live.numbox",
          "patching_rect": [
            165,
            126,
            145,
            20
          ],
          "varname": "staccato",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            165,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Staccato note / CC value",
              "parameter_shortname": "Staccato note / CC value",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 127,
              "parameter_initial": [
                25
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "staccato-msg",
          "maxclass": "newobj",
          "patching_rect": [
            165,
            450,
            190,
            22
          ],
          "text": "prepend config staccato"
        }
      },
      {
        "box": {
          "id": "pizzicato-label",
          "maxclass": "comment",
          "patching_rect": [
            320,
            108,
            145,
            18
          ],
          "text": "Pizzicato note / CC value",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            320,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "pizzicato",
          "maxclass": "live.numbox",
          "patching_rect": [
            320,
            126,
            145,
            20
          ],
          "varname": "pizzicato",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            320,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Pizzicato note / CC value",
              "parameter_shortname": "Pizzicato note / CC value",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 127,
              "parameter_initial": [
                26
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "pizzicato-msg",
          "maxclass": "newobj",
          "patching_rect": [
            320,
            475,
            190,
            22
          ],
          "text": "prepend config pizzicato"
        }
      },
      {
        "box": {
          "id": "outputcc-label",
          "maxclass": "comment",
          "patching_rect": [
            475,
            108,
            145,
            18
          ],
          "text": "Output CC",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            475,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "outputcc",
          "maxclass": "live.numbox",
          "patching_rect": [
            475,
            126,
            145,
            20
          ],
          "varname": "outputcc",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            475,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Output CC",
              "parameter_shortname": "Output CC",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 127,
              "parameter_initial": [
                32
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "outputcc-msg",
          "maxclass": "newobj",
          "patching_rect": [
            475,
            500,
            190,
            22
          ],
          "text": "prepend config outputcc"
        }
      },
      {
        "box": {
          "id": "outputchannel-label",
          "maxclass": "comment",
          "patching_rect": [
            630,
            108,
            145,
            18
          ],
          "text": "Output channel",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            630,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "outputchannel",
          "maxclass": "live.numbox",
          "patching_rect": [
            630,
            126,
            145,
            20
          ],
          "varname": "outputchannel",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            630,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Output channel",
              "parameter_shortname": "Output channel",
              "parameter_type": 1,
              "parameter_mmin": 1,
              "parameter_mmax": 16,
              "parameter_initial": [
                1
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "outputchannel-msg",
          "maxclass": "newobj",
          "patching_rect": [
            630,
            525,
            190,
            22
          ],
          "text": "prepend config outputchannel"
        }
      },
      {
        "box": {
          "id": "throttle-label",
          "maxclass": "comment",
          "patching_rect": [
            790,
            12,
            145,
            18
          ],
          "text": "Min step interval (ms)",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            790,
            12,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "throttle",
          "maxclass": "live.numbox",
          "patching_rect": [
            790,
            30,
            145,
            20
          ],
          "varname": "throttle",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            790,
            30,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Min step interval (ms)",
              "parameter_shortname": "Min step interval (ms)",
              "parameter_type": 1,
              "parameter_mmin": 0,
              "parameter_mmax": 1000,
              "parameter_initial": [
                0
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "throttle-msg",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            550,
            190,
            22
          ],
          "text": "prepend config throttle"
        }
      },
      {
        "box": {
          "id": "duration-label",
          "maxclass": "comment",
          "patching_rect": [
            790,
            62,
            145,
            18
          ],
          "text": "Keyswitch length (ms)",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            790,
            62,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "duration",
          "maxclass": "live.numbox",
          "patching_rect": [
            790,
            80,
            145,
            20
          ],
          "varname": "duration",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            790,
            80,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Keyswitch length (ms)",
              "parameter_shortname": "Keyswitch length (ms)",
              "parameter_type": 1,
              "parameter_mmin": 1,
              "parameter_mmax": 2000,
              "parameter_initial": [
                30
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "duration-msg",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            575,
            190,
            22
          ],
          "text": "prepend config duration"
        }
      },
      {
        "box": {
          "id": "velocity-label",
          "maxclass": "comment",
          "patching_rect": [
            790,
            108,
            145,
            18
          ],
          "text": "Keyswitch velocity",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            790,
            108,
            145,
            18
          ]
        }
      },
      {
        "box": {
          "id": "velocity",
          "maxclass": "live.numbox",
          "patching_rect": [
            790,
            126,
            145,
            20
          ],
          "varname": "velocity",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 2,
          "presentation": 1,
          "presentation_rect": [
            790,
            126,
            145,
            20
          ],
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Keyswitch velocity",
              "parameter_shortname": "Keyswitch velocity",
              "parameter_type": 1,
              "parameter_mmin": 1,
              "parameter_mmax": 127,
              "parameter_initial": [
                100
              ],
              "parameter_initial_enable": 1
            }
          }
        }
      },
      {
        "box": {
          "id": "velocity-msg",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            600,
            190,
            22
          ],
          "text": "prepend config velocity"
        }
      },
      {
        "box": {
          "id": "monitor",
          "maxclass": "comment",
          "patching_rect": [
            10,
            149,
            330,
            18
          ],
          "text": "No incoming CC yet",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            10,
            149,
            330,
            18
          ]
        }
      },
      {
        "box": {
          "id": "hint",
          "maxclass": "comment",
          "patching_rect": [
            345,
            149,
            600,
            18
          ],
          "text": "Values are MIDI numbers. Configure for your instrument; press Send after loading.",
          "fontsize": 11,
          "presentation": 1,
          "presentation_rect": [
            345,
            149,
            600,
            18
          ]
        }
      },
      {
        "box": {
          "id": "midi-in",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            720,
            55,
            22
          ],
          "text": "midiin"
        }
      },
      {
        "box": {
          "id": "engine",
          "maxclass": "newobj",
          "patching_rect": [
            240,
            750,
            220,
            22
          ],
          "text": "js articulation_stepper.js",
          "numinlets": 1,
          "numoutlets": 3
        }
      },
      {
        "box": {
          "id": "midi-out",
          "maxclass": "newobj",
          "patching_rect": [
            240,
            800,
            60,
            22
          ],
          "text": "midiout"
        }
      },
      {
        "box": {
          "id": "live-ready",
          "maxclass": "newobj",
          "patching_rect": [
            550,
            720,
            90,
            22
          ],
          "text": "live.thisdevice"
        }
      },
      {
        "box": {
          "id": "defer",
          "maxclass": "newobj",
          "patching_rect": [
            550,
            750,
            60,
            22
          ],
          "text": "deferlow"
        }
      },
      {
        "box": {
          "id": "ready",
          "maxclass": "message",
          "patching_rect": [
            550,
            780,
            60,
            22
          ],
          "text": "ready"
        }
      }
    ],
    "lines": [
      {
        "patchline": {
          "source": [
            "state",
            0
          ],
          "destination": [
            "select-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "select-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "engine",
            1
          ],
          "destination": [
            "state",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "previous",
            0
          ],
          "destination": [
            "previous-command",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "previous-command",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "next",
            0
          ],
          "destination": [
            "next-command",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "next-command",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "send",
            0
          ],
          "destination": [
            "send-command",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "send-command",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "flush",
            0
          ],
          "destination": [
            "flush-command",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "flush-command",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "inputcc",
            0
          ],
          "destination": [
            "inputcc-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "inputcc-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "inputchannel",
            0
          ],
          "destination": [
            "inputchannel-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "inputchannel-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "format",
            0
          ],
          "destination": [
            "format-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "format-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "invert",
            0
          ],
          "destination": [
            "invert-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "invert-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputmode",
            0
          ],
          "destination": [
            "outputmode-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputmode-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "legato",
            0
          ],
          "destination": [
            "legato-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "legato-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "staccato",
            0
          ],
          "destination": [
            "staccato-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "staccato-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "pizzicato",
            0
          ],
          "destination": [
            "pizzicato-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "pizzicato-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputcc",
            0
          ],
          "destination": [
            "outputcc-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputcc-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputchannel",
            0
          ],
          "destination": [
            "outputchannel-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "outputchannel-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "throttle",
            0
          ],
          "destination": [
            "throttle-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "throttle-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "duration",
            0
          ],
          "destination": [
            "duration-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "duration-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "velocity",
            0
          ],
          "destination": [
            "velocity-msg",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "velocity-msg",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "midi-in",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "engine",
            0
          ],
          "destination": [
            "midi-out",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "engine",
            2
          ],
          "destination": [
            "monitor",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "live-ready",
            0
          ],
          "destination": [
            "defer",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "defer",
            0
          ],
          "destination": [
            "ready",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "ready",
            0
          ],
          "destination": [
            "engine",
            0
          ]
        }
      }
    ],
    "parameters": {
      "state": [
        "Articulation",
        "Articulation",
        0
      ],
      "inputcc": [
        "Encoder CC",
        "Encoder CC",
        0
      ],
      "inputchannel": [
        "Input ch (0 = any)",
        "Input ch (0 = any)",
        0
      ],
      "format": [
        "Relative format",
        "Relative format",
        0
      ],
      "invert": [
        "Reverse direction",
        "Reverse direction",
        0
      ],
      "outputmode": [
        "Output mode",
        "Output mode",
        0
      ],
      "legato": [
        "Legato note / CC value",
        "Legato note / CC value",
        0
      ],
      "staccato": [
        "Staccato note / CC value",
        "Staccato note / CC value",
        0
      ],
      "pizzicato": [
        "Pizzicato note / CC value",
        "Pizzicato note / CC value",
        0
      ],
      "outputcc": [
        "Output CC",
        "Output CC",
        0
      ],
      "outputchannel": [
        "Output channel",
        "Output channel",
        0
      ],
      "throttle": [
        "Min step interval (ms)",
        "Min step interval (ms)",
        0
      ],
      "duration": [
        "Keyswitch length (ms)",
        "Keyswitch length (ms)",
        0
      ],
      "velocity": [
        "Keyswitch velocity",
        "Keyswitch velocity",
        0
      ],
      "parameterbanks": {},
      "inherited_shortname": 1
    },
    "dependency_cache": [
      {
        "name": "articulation_stepper.js",
        "bootpath": ".",
        "patcherrelativepath": ".",
        "type": "TEXT",
        "implicit": 1
      }
    ],
    "project": {
      "version": 1,
      "amxdtype": 1835887981,
      "readonly": 0,
      "devpathtype": 0,
      "devpath": "."
    },
    "autosave": 0
  }
}
