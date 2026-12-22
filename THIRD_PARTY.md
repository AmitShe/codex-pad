# Third-party credits and dependencies

The MIT license covers the original Codex Pad code and documentation in this repository. Separately obtained dependencies retain their respective terms.

| Project | Role |
| --- | --- |
| [Tastierino](https://github.com/iamvaleriofantozzi/Tastierino/tree/c14452609c5fd81f97be864398992ab433961177) | Pinned CH552G firmware base and Raw HID protocol; local firmware build dependency |
| [Stefan Wagner's CH55x MacroPad projects](https://github.com/wagiminator) | Original CH55x macropad work credited in the Tastierino firmware Makefile |
| [ch57x-keyboard-tool](https://github.com/kriomant/ch57x-keyboard-tool) | Stock-firmware investigation |
| [WCHISP](https://github.com/ch32-rs/wchisp) | Bootloader identification, DataFlash backup, flashing and verification |
| [SDCC](https://sdcc.sourceforge.net/) | CH552G firmware compiler |
| [hidapi / cython-hidapi](https://github.com/trezor/cython-hidapi) | Python USB HID transport; installed locally using the pinned dependency in `tools/requirements.txt` |
| [biemster's RGB macropad project](https://hackaday.io/project/189914-rgb-macropad-custom-firmware) and [CH55xduino bootloader discussion](https://hackaday.io/project/172143/instructions/discussion-184675) | Alternative P1.5 bootloader entry investigation |
| [WCH CH552 datasheet](https://cdn-learn.adafruit.com/assets/assets/000/129/847/original/CH552DS1.PDF) | Chip pinout, memory layout and bootloader configuration |

The exact Tastierino commit used for the build contains no repository-level license. Its source and the combined binary therefore remain locally obtained/build-generated dependencies. Neither the factory firmware nor any device-specific configuration backup is included.

Codex Pad is an independent project built to work with Codex. Codex is an OpenAI product.
