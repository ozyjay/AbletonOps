{
  "patcher": {
    "fileversion": 1,
    "rect": [
      50,
      50,
      680,
      400
    ],
    "boxes": [
      {
        "box": {
          "id": "engine",
          "maxclass": "newobj",
          "patching_rect": [
            30,
            280,
            230,
            22
          ],
          "text": "js articulation_stepper.js",
          "numinlets": 1,
          "numoutlets": 3
        }
      },
      {
        "box": {
          "id": "print",
          "maxclass": "newobj",
          "patching_rect": [
            30,
            330,
            190,
            22
          ],
          "text": "print Stepper-MIDI"
        }
      },
      {
        "box": {
          "id": "state",
          "maxclass": "newobj",
          "patching_rect": [
            240,
            330,
            190,
            22
          ],
          "text": "print Stepper-State"
        }
      },
      {
        "box": {
          "id": "monitor",
          "maxclass": "newobj",
          "patching_rect": [
            450,
            330,
            190,
            22
          ],
          "text": "print Stepper-Input"
        }
      },
      {
        "box": {
          "id": "label-0",
          "maxclass": "comment",
          "patching_rect": [
            30,
            15,
            240,
            22
          ],
          "text": "1. Initialize (silent)"
        }
      },
      {
        "box": {
          "id": "command-0",
          "maxclass": "message",
          "patching_rect": [
            280,
            15,
            200,
            22
          ],
          "text": "ready"
        }
      },
      {
        "box": {
          "id": "label-1",
          "maxclass": "comment",
          "patching_rect": [
            30,
            49,
            240,
            22
          ],
          "text": "2. Use CC output"
        }
      },
      {
        "box": {
          "id": "command-1",
          "maxclass": "message",
          "patching_rect": [
            280,
            49,
            200,
            22
          ],
          "text": "config outputmode 1"
        }
      },
      {
        "box": {
          "id": "label-2",
          "maxclass": "comment",
          "patching_rect": [
            30,
            83,
            240,
            22
          ],
          "text": "3. Clockwise: 65"
        }
      },
      {
        "box": {
          "id": "command-2",
          "maxclass": "message",
          "patching_rect": [
            280,
            83,
            200,
            22
          ],
          "text": "176, 20, 65"
        }
      },
      {
        "box": {
          "id": "label-3",
          "maxclass": "comment",
          "patching_rect": [
            30,
            117,
            240,
            22
          ],
          "text": "4. Anticlockwise: 63"
        }
      },
      {
        "box": {
          "id": "command-3",
          "maxclass": "message",
          "patching_rect": [
            280,
            117,
            200,
            22
          ],
          "text": "176, 20, 63"
        }
      },
      {
        "box": {
          "id": "label-4",
          "maxclass": "comment",
          "patching_rect": [
            30,
            151,
            240,
            22
          ],
          "text": "5. Resend current state"
        }
      },
      {
        "box": {
          "id": "command-4",
          "maxclass": "message",
          "patching_rect": [
            280,
            151,
            200,
            22
          ],
          "text": "send"
        }
      },
      {
        "box": {
          "id": "label-5",
          "maxclass": "comment",
          "patching_rect": [
            30,
            185,
            240,
            22
          ],
          "text": "6. Use keyswitch output"
        }
      },
      {
        "box": {
          "id": "command-5",
          "maxclass": "message",
          "patching_rect": [
            280,
            185,
            200,
            22
          ],
          "text": "config outputmode 0"
        }
      },
      {
        "box": {
          "id": "label-6",
          "maxclass": "comment",
          "patching_rect": [
            30,
            219,
            240,
            22
          ],
          "text": "7. Release generated note"
        }
      },
      {
        "box": {
          "id": "command-6",
          "maxclass": "message",
          "patching_rect": [
            280,
            219,
            200,
            22
          ],
          "text": "flush"
        }
      }
    ],
    "lines": [
      {
        "patchline": {
          "source": [
            "command-0",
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
            "command-1",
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
            "command-2",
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
            "command-3",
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
            "command-4",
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
            "command-5",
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
            "command-6",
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
            "print",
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
            "engine",
            2
          ],
          "destination": [
            "monitor",
            0
          ]
        }
      }
    ]
  }
}