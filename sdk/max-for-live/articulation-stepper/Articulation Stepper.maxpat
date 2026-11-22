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
          "id": "obj-1",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-2",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-3",
          "maxclass": "live.menu",
          "patching_rect": [
            10,
            30,
            210,
            24
          ],
          "varname": "articulation",
          "parameter_enable": 1,
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "float"
          ],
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
          "id": "obj-4",
          "maxclass": "newobj",
          "patching_rect": [
            20,
            210,
            100,
            22
          ],
          "text": "prepend select",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-5",
          "maxclass": "textbutton",
          "patching_rect": [
            235,
            30,
            72,
            24
          ],
          "text": "Previous",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "int"
          ],
          "mode": 0,
          "outputmode": 1,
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
          "id": "obj-6",
          "maxclass": "message",
          "patching_rect": [
            235,
            210,
            72,
            22
          ],
          "text": "previous",
          "numinlets": 2,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-7",
          "maxclass": "textbutton",
          "patching_rect": [
            315,
            30,
            72,
            24
          ],
          "text": "Next",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "int"
          ],
          "mode": 0,
          "outputmode": 1,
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
          "id": "obj-8",
          "maxclass": "message",
          "patching_rect": [
            315,
            210,
            72,
            22
          ],
          "text": "next",
          "numinlets": 2,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-9",
          "maxclass": "textbutton",
          "patching_rect": [
            395,
            30,
            72,
            24
          ],
          "text": "Send",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "int"
          ],
          "mode": 0,
          "outputmode": 1,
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
          "id": "obj-10",
          "maxclass": "message",
          "patching_rect": [
            395,
            210,
            72,
            22
          ],
          "text": "send",
          "numinlets": 2,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-11",
          "maxclass": "textbutton",
          "patching_rect": [
            475,
            30,
            72,
            24
          ],
          "text": "Release",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "int"
          ],
          "mode": 0,
          "outputmode": 1,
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
          "id": "obj-12",
          "maxclass": "message",
          "patching_rect": [
            475,
            210,
            72,
            22
          ],
          "text": "flush",
          "numinlets": 2,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-13",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-14",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-15",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            300,
            190,
            22
          ],
          "text": "prepend config inputcc",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-16",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-17",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-18",
          "maxclass": "newobj",
          "patching_rect": [
            165,
            325,
            190,
            22
          ],
          "text": "prepend config inputchannel",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-19",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-20",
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
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "float"
          ],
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
          "id": "obj-21",
          "maxclass": "newobj",
          "patching_rect": [
            320,
            350,
            190,
            22
          ],
          "text": "prepend config format",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-22",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-23",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-24",
          "maxclass": "newobj",
          "patching_rect": [
            475,
            375,
            190,
            22
          ],
          "text": "prepend config invert",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-25",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-26",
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
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            "float"
          ],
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
          "id": "obj-27",
          "maxclass": "newobj",
          "patching_rect": [
            630,
            400,
            190,
            22
          ],
          "text": "prepend config outputmode",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-28",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-29",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-30",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            425,
            190,
            22
          ],
          "text": "prepend config legato",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-31",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-32",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-33",
          "maxclass": "newobj",
          "patching_rect": [
            165,
            450,
            190,
            22
          ],
          "text": "prepend config staccato",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-34",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-35",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-36",
          "maxclass": "newobj",
          "patching_rect": [
            320,
            475,
            190,
            22
          ],
          "text": "prepend config pizzicato",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-37",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-38",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-39",
          "maxclass": "newobj",
          "patching_rect": [
            475,
            500,
            190,
            22
          ],
          "text": "prepend config outputcc",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-40",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-41",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-42",
          "maxclass": "newobj",
          "patching_rect": [
            630,
            525,
            190,
            22
          ],
          "text": "prepend config outputchannel",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-43",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-44",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-45",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            550,
            190,
            22
          ],
          "text": "prepend config throttle",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-46",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-47",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-48",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            575,
            190,
            22
          ],
          "text": "prepend config duration",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-49",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-50",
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
          "outlettype": [
            "",
            "float"
          ],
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
          "id": "obj-51",
          "maxclass": "newobj",
          "patching_rect": [
            790,
            600,
            190,
            22
          ],
          "text": "prepend config velocity",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-52",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-53",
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
          ],
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-54",
          "maxclass": "newobj",
          "patching_rect": [
            10,
            720,
            55,
            22
          ],
          "text": "midiin",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            "int"
          ]
        }
      },
      {
        "box": {
          "id": "obj-55",
          "maxclass": "newobj",
          "patching_rect": [
            240,
            750,
            220,
            22
          ],
          "text": "js articulation_stepper.js",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "",
            "",
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-56",
          "maxclass": "newobj",
          "patching_rect": [
            240,
            800,
            60,
            22
          ],
          "text": "midiout",
          "numinlets": 1,
          "numoutlets": 0
        }
      },
      {
        "box": {
          "id": "obj-57",
          "maxclass": "newobj",
          "patching_rect": [
            550,
            720,
            90,
            22
          ],
          "text": "live.thisdevice",
          "numinlets": 1,
          "numoutlets": 3,
          "outlettype": [
            "bang",
            "int",
            "int"
          ]
        }
      },
      {
        "box": {
          "id": "obj-58",
          "maxclass": "newobj",
          "patching_rect": [
            550,
            750,
            60,
            22
          ],
          "text": "deferlow",
          "numinlets": 1,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      },
      {
        "box": {
          "id": "obj-59",
          "maxclass": "message",
          "patching_rect": [
            550,
            780,
            60,
            22
          ],
          "text": "ready",
          "numinlets": 2,
          "numoutlets": 1,
          "outlettype": [
            ""
          ]
        }
      }
    ],
    "lines": [
      {
        "patchline": {
          "source": [
            "obj-3",
            0
          ],
          "destination": [
            "obj-4",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-4",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-55",
            1
          ],
          "destination": [
            "obj-3",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-5",
            0
          ],
          "destination": [
            "obj-6",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-6",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-7",
            0
          ],
          "destination": [
            "obj-8",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-8",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-9",
            0
          ],
          "destination": [
            "obj-10",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-10",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-11",
            0
          ],
          "destination": [
            "obj-12",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-12",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-14",
            0
          ],
          "destination": [
            "obj-15",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-15",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-17",
            0
          ],
          "destination": [
            "obj-18",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-18",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-20",
            0
          ],
          "destination": [
            "obj-21",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-21",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-23",
            0
          ],
          "destination": [
            "obj-24",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-24",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-26",
            0
          ],
          "destination": [
            "obj-27",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-27",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-29",
            0
          ],
          "destination": [
            "obj-30",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-30",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-32",
            0
          ],
          "destination": [
            "obj-33",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-33",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-35",
            0
          ],
          "destination": [
            "obj-36",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-36",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-38",
            0
          ],
          "destination": [
            "obj-39",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-39",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-41",
            0
          ],
          "destination": [
            "obj-42",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-42",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-44",
            0
          ],
          "destination": [
            "obj-45",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-45",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-47",
            0
          ],
          "destination": [
            "obj-48",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-48",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-50",
            0
          ],
          "destination": [
            "obj-51",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-51",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-54",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-55",
            0
          ],
          "destination": [
            "obj-56",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-55",
            2
          ],
          "destination": [
            "obj-52",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-57",
            0
          ],
          "destination": [
            "obj-58",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-58",
            0
          ],
          "destination": [
            "obj-59",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj-59",
            0
          ],
          "destination": [
            "obj-55",
            0
          ]
        }
      }
    ],
    "parameters": {
      "obj-3": [
        "Articulation",
        "Articulation",
        0
      ],
      "obj-14": [
        "Encoder CC",
        "Encoder CC",
        0
      ],
      "obj-17": [
        "Input ch (0 = any)",
        "Input ch (0 = any)",
        0
      ],
      "obj-20": [
        "Relative format",
        "Relative format",
        0
      ],
      "obj-23": [
        "Reverse direction",
        "Reverse direction",
        0
      ],
      "obj-26": [
        "Output mode",
        "Output mode",
        0
      ],
      "obj-29": [
        "Legato note / CC value",
        "Legato note / CC value",
        0
      ],
      "obj-32": [
        "Staccato note / CC value",
        "Staccato note / CC value",
        0
      ],
      "obj-35": [
        "Pizzicato note / CC value",
        "Pizzicato note / CC value",
        0
      ],
      "obj-38": [
        "Output CC",
        "Output CC",
        0
      ],
      "obj-41": [
        "Output channel",
        "Output channel",
        0
      ],
      "obj-44": [
        "Min step interval (ms)",
        "Min step interval (ms)",
        0
      ],
      "obj-47": [
        "Keyswitch length (ms)",
        "Keyswitch length (ms)",
        0
      ],
      "obj-50": [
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
      "creationdate": 0,
      "modificationdate": 0,
      "viewrect": [
        0,
        0,
        300,
        500
      ],
      "autoorganize": 1,
      "hideprojectwindow": 1,
      "showdependencies": 1,
      "autolocalize": 0,
      "contents": {
        "patchers": {}
      },
      "layout": {},
      "searchpath": {},
      "detailsvisible": 0,
      "amxdtype": 1835887981,
      "readonly": 0,
      "devpathtype": 0,
      "devpath": ".",
      "sortmode": 0,
      "viewmode": 0
    },
    "autosave": 0
  }
}
