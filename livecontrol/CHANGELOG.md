# Changelog

## [0.7.1](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.7.0...livecontrol-v0.7.1) (2026-12-21)


### Bug Fixes

* **livecontrol:** cover guarded Live Clip observations in release checks ([e878a7c](https://github.com/ozyjay/AbletonOps/commit/e878a7c94a3c24e2a63f07818eb67044fa28fac6))

## [0.7.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.6.1...livecontrol-v0.7.0) (2026-12-21)


### Features

* **livecontrol:** add operation options for device editing, Live Clip loading, and MIDI creation ([0f7f572](https://github.com/ozyjay/AbletonOps/commit/0f7f5729f3ac2dcbe07d0599c4ca46fa8bfc5b95))
* **livecontrol:** expose guarded Live Clip observations ([1718410](https://github.com/ozyjay/AbletonOps/commit/1718410ef2d58724ebedbc093459c4725f321acc))

## [0.6.1](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.6.0...livecontrol-v0.6.1) (2026-12-20)

* Verify guarded Browser and explicit device appends, including changed selection, uncertain dispatch, independent read-back and replay rejection.

## [0.6.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.5.0...livecontrol-v0.6.0) (2026-12-20)


### Features

* **browser:** implement browser probe for Live's Browser API with scoped sampling ([3fd0680](https://github.com/ozyjay/AbletonOps/commit/3fd068013fa205a1a805a787e7848f714c3fffbf))
* **livecontrol:** fill missing hits without replacing source events ([0f2fc6c](https://github.com/ozyjay/AbletonOps/commit/0f2fc6cbf238d40559bb13aba99a673ed632b92e))
* **liveops:** discover, index and guard native Browser loads ([d25427f](https://github.com/ozyjay/AbletonOps/commit/d25427f421542db242c4e54cf2c4c700efbf26ac))
* **liveops:** qualify Browser appends and link saved preset origins ([fcf7a1a](https://github.com/ozyjay/AbletonOps/commit/fcf7a1ab77b142039b97ecd06e3fa62b03efb09d))
* **opencode:** extend conditions and improve reporting for variation previews ([3a7a6be](https://github.com/ozyjay/AbletonOps/commit/3a7a6bee013ebc1858b70f4a342cc9e464f25a16))


### Bug Fixes

* **livecontrol:** report bounded note path and schema diagnostics ([17eace4](https://github.com/ozyjay/AbletonOps/commit/17eace49a6ccd29a29c43663b336b7e05ce3c0a0))


### Documentation

* **livecontrol:** require grounded previews and operator handoff ([153e5ee](https://github.com/ozyjay/AbletonOps/commit/153e5ee08c3878a6d67caaf77db31d9f373d0e96))
* **verification:** add detailed performance comparison for Qwen4 and Gemma 4 models ([096329d](https://github.com/ozyjay/AbletonOps/commit/096329d1c5665cb16111a5b44aaf1614c6e18c89))

## [0.5.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.4.0...livecontrol-v0.5.0) (2026-12-17)


### Features

* implement device tree command for nested racks and drum pad mappings ([d32979e](https://github.com/ozyjay/AbletonOps/commit/d32979ef20c8c13b325e220bcc27ac4b46932b11))


### Documentation

* add instructions for updating the livecontrol-session skill and verifying documentation links ([77adca4](https://github.com/ozyjay/AbletonOps/commit/77adca423062939388b3cc6bda042ea184f96370))
* update SKILL.md with enhanced instructions for live session inspection and clip variation handling ([322d9ce](https://github.com/ozyjay/AbletonOps/commit/322d9ce68137946d972b1e75a1d2da594c107110))
* update verification.md with latest test results and device tree checks ([5dd90b0](https://github.com/ozyjay/AbletonOps/commit/5dd90b0b5e2da0c56df914e7e5bcbe000c4041a0))

## [0.4.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.3.0...livecontrol-v0.4.0) (2026-12-12)


### Features

* Enhance AbletonOps MCP with new clip handling and validation ([d66ce8a](https://github.com/ozyjay/AbletonOps/commit/d66ce8a9865ef60821d5353bdfe8448212d924fb))
* update LiveOps and LiveControl for schema 3 support and recovery fixes ([77b0b94](https://github.com/ozyjay/AbletonOps/commit/77b0b94fea0372b1c459110545657f9fd6e234d5))


### Documentation

* document open recovery cases and issues from review of `d66ce8a` in LiveOps and LiveControl ([a3ead1f](https://github.com/ozyjay/AbletonOps/commit/a3ead1fcd83e011e4b7c1849904b1df03c9cbb2d))
* plan Live Browser discovery and catalogue integration ([71d6a61](https://github.com/ozyjay/AbletonOps/commit/71d6a6118bd85fa1efbe9f6d924fe2e71866f08f))
* plan LiveControl and LiveOps environment discovery ([78346fb](https://github.com/ozyjay/AbletonOps/commit/78346fb5d0119a49c84a865aa9dcbea7e3aeddd8))
* qualify Live Browser discovery and load roadmap ([ad67287](https://github.com/ozyjay/AbletonOps/commit/ad67287135fa4f7f1edd56a6cd15d54db8fdd935))
* update roadmap and proposal for environment discovery and resource resolution ([39ef16a](https://github.com/ozyjay/AbletonOps/commit/39ef16a0843de38e982a71209e6b13426fbf1a04))

## [0.3.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.2.0...livecontrol-v0.3.0) (2026-12-10)

### Features

* Shift MIDI notes in place while preserving note IDs and extended note data.
* Preserve surrounding envelope points and clip boundaries during envelope edits.
* Expand Remote Script support for Arrangement editing, scene placement, and audio warping.
* Add verification of the active Set against the expected saved Set.

## [0.2.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.1.0...livecontrol-v0.2.0) (2026-12-06)


### Features

* enhance AbletonOps release workflow and add LiveOps testing functionality ([60feb92](https://github.com/ozyjay/AbletonOps/commit/60feb926d62bcec6a938cd0360a89d2fc3230fce))
* enhance LiveControl CLI and session handling for clip creation and insertion verification ([b24ca52](https://github.com/ozyjay/AbletonOps/commit/b24ca52f28ca0f3574007ba20d88b0a72b250592))
* **release:** implement LiveControl release workflow and verification process ([70ceca5](https://github.com/ozyjay/AbletonOps/commit/70ceca56c141900f449337d29b55d35a2670865f))
* update development and musical knowledge roadmaps with current milestones and implementation details ([187a50f](https://github.com/ozyjay/AbletonOps/commit/187a50f08f1492fed5dcb09b9f9e87560f09532f))


### Documentation

* add AbletonOps musical knowledge base ([a4f7908](https://github.com/ozyjay/AbletonOps/commit/a4f7908e263c85c89ac6adb11828b18661d2fb3a))
* **livecontrol:** plan backend-independent architecture refactor ([e5d3068](https://github.com/ozyjay/AbletonOps/commit/e5d3068ef9cc2b923df50f15d83506291cf35989))
