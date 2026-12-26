# Changelog

## [0.11.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.10.0...livecontrol-v0.11.0) (2026-12-26)


### Features

* **pack-status:** enhance Pack status reading and window handling for improved reliability ([e836362](https://github.com/ozyjay/AbletonOps/commit/e83636283c579282461d2816f9c5d6d3db520093))

## [0.10.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.9.0...livecontrol-v0.10.0) (2026-12-26)


### Features

* **device:** add CLI commands for native instrument insertion and verification ([0ee6454](https://github.com/ozyjay/AbletonOps/commit/0ee645401edc47f7c4300537bb4706e28727fb36))
* **pack-download:** implement Pack update download workflow with preview, apply, and verify commands ([81f5058](https://github.com/ozyjay/AbletonOps/commit/81f505898213a342673a9982c303ce2da1e5ea6a))
* **pack-status:** implement Pack download and update status reporting in Live's Browser ([28787f3](https://github.com/ozyjay/AbletonOps/commit/28787f398bde4f777d96fb2037a3d087216531ff))
* **packs:** add support for Packs in browser discovery and CLI commands ([4244fc7](https://github.com/ozyjay/AbletonOps/commit/4244fc79339fe8ddb36eb55c0def87532b782763))


### Documentation

* **roadmap:** update runtime discovery details for Instruments, Plug-ins, and Packs ([b0adb3e](https://github.com/ozyjay/AbletonOps/commit/b0adb3e25641ce01d152cf151d97d4732cc64e42))
* **verification:** update host evidence link for standalone native instrument append ([59f00ca](https://github.com/ozyjay/AbletonOps/commit/59f00caf6845c746cede1d7b6d7eddcd0747d715))

## [0.9.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.8.0...livecontrol-v0.9.0) (2026-12-24)


### Features

* **session:** add session listening functionality with audio analysis ([e88b1c1](https://github.com/ozyjay/AbletonOps/commit/e88b1c1e7ddf9e06c50e83b562ed7abf853e426e))
* **session:** implement session clip bounce and verification commands ([316ceec](https://github.com/ozyjay/AbletonOps/commit/316ceec3c1a75ed1bda531f5765991685b8c62f2))

## [0.8.0](https://github.com/ozyjay/AbletonOps/compare/livecontrol-v0.7.1...livecontrol-v0.8.0) (2026-12-21)


### Features

* **livecontrol:** assign Session grooves from the Groove Pool ([1eb96e4](https://github.com/ozyjay/AbletonOps/commit/1eb96e4f55305aa29f5fd80eedce4caaa0cfd541))
* **livecontrol:** delete exact interior warp markers ([52859b6](https://github.com/ozyjay/AbletonOps/commit/52859b637ac4542e03d0bd8c8b9d5fdd3fa86971))
* **livecontrol:** duplicate bounded Arrangement sections ([c19fabe](https://github.com/ozyjay/AbletonOps/commit/c19fabe2dead6f8d4f673fefb78dfef282c3f6ec))
* **livecontrol:** guard Arrangement locator creation and deletion ([0148110](https://github.com/ozyjay/AbletonOps/commit/0148110e7663f52b5743cfdc4722c1863dc0678e))
* **livecontrol:** guard Session MIDI capture and read back its clip ([ca0c8a4](https://github.com/ozyjay/AbletonOps/commit/ca0c8a499ddf95ee3fd4f3bf6563be27e819556b))
* **livecontrol:** merge readable MIDI notes into a new Session clip ([1d98370](https://github.com/ozyjay/AbletonOps/commit/1d983703ec2e118df8bd6473dd0aa5e9b52a8f9b))
* **livecontrol:** move bounded Arrangement clips after copy verification ([c06880f](https://github.com/ozyjay/AbletonOps/commit/c06880f8c89b644ca6bec2542fe94eee71dd7360))
* **livecontrol:** place compatible unwarped clips in Arrangement ([391ae14](https://github.com/ozyjay/AbletonOps/commit/391ae14ec52f9fb4f6ab0f623882d64f76824fce))
* **livecontrol:** reorder guarded top-level audio effects ([9ed7cdb](https://github.com/ozyjay/AbletonOps/commit/9ed7cdb15f0c9fe5e34c03470e1d02e004161f67))
* **livecontrol:** split Session MIDI into verified native copies ([f31892e](https://github.com/ozyjay/AbletonOps/commit/f31892e005450d6bb6fd558ed1b53cb5a6ec236e))
* **livecontrol:** transform Session MIDI notes by stable ID ([a7ea872](https://github.com/ozyjay/AbletonOps/commit/a7ea872ecb4d5c5190f436a384834fdcd38cc48c))
* **livecontrol:** trim bounded MIDI Arrangement right edges ([9d99ce2](https://github.com/ozyjay/AbletonOps/commit/9d99ce2c41a31386bccf06d9ee6cf24e3afb8687))
* **liveops:** export and verify named Arrangement stems ([d2cca84](https://github.com/ozyjay/AbletonOps/commit/d2cca8473674262546a0e0a59319548682f0b660))
* **liveops:** import guarded audio Live Clips with collected WAVs ([abb24f5](https://github.com/ozyjay/AbletonOps/commit/abb24f56c371735c256a0a51bb6927f38a32d466))
* **liveops:** promote a whole audio take in a saved Set copy ([bc65352](https://github.com/ozyjay/AbletonOps/commit/bc65352575deea78f680d27a1295c602d41b9d58))
* **liveops:** publish verified Arrangement fades in saved Set copies ([5da9a71](https://github.com/ozyjay/AbletonOps/commit/5da9a71a7574623433d6de94d658cde7ed337cb1))
* **liveops:** relink and replace saved Arrangement samples ([c66e987](https://github.com/ozyjay/AbletonOps/commit/c66e9874c9343d74aae580a3b2381ae84d1f72fa))
* **liveops:** reorder ordinary tracks in a saved Set copy ([4268e6e](https://github.com/ozyjay/AbletonOps/commit/4268e6e000b28cf33d456c3368400b720ec41970))
* **liveops:** replace one guarded Arrangement volume point ([89fffed](https://github.com/ozyjay/AbletonOps/commit/89fffedcc6be334d76db428aace530b281bd3d37))
* **liveops:** verify a frozen MIDI track and bounced delivery ([287bfbc](https://github.com/ozyjay/AbletonOps/commit/287bfbc31b067f885291cd41550e22e40ec73735))


### Documentation

* link the seven verified LiveOps and LiveControl workflows ([9badd16](https://github.com/ozyjay/AbletonOps/commit/9badd164dde043adba6a10396acb7e330cc378f3))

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
