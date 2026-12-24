# Commit IDs before and after the author correction

On 2026-12-24 the history of all three branches (main, vggt-bench, prereg-vggt-draft) was rewritten
to put the correct author name on every commit and to remove tool-generated trailer lines from the messages.
Nothing else changed: every commit keeps its files (identical tree hash), its parents, its author date and its
commit date. Only the commit IDs are new.

Commit IDs quoted in the documents and in the `commit` column of `results/vggt_runs.csv` are the old IDs.
They were left as written. Use this table to find the matching new commit; the short ID is the first seven
characters of the long one. A backup of the old history is kept offline.

| Author date | Old ID | New ID | Subject |
|---|---|---|---|
| 2026-12-04 00:47 | `d247fda00bb792ce9ad9f24f31e090f159b0bc22` | `d0c72708bd3b69a08bdacbb737d7dcce0c46b1ba` | R&S HackaTUM 2026 Task 1: stereo-rig SfM trajectory kit |
| 2026-12-04 00:57 | `a4b825df676489ab8a4984ca720052a5944f591c` | `cbb5f795b54533363c28d65f2776466f9a6c3d25` | Rewrite README for public release; add --scale to repair_outliers |
| 2026-12-04 01:21 | `459a6f3dba9dd6e911850d62c7b15537bab0cc55` | `779eda9dee20a175b5b72707fee4ac5693677596` | Add radar stitching simulation and trajectory replay |
| 2026-12-12 03:49 | `03496381597bbf8496cdaba33a7346bf20578980` | `4f598e55d232bbdda4348d6f4be75f213b1bb55e` | Add draft pre-registration for v1 baseline (window size and VGGT arm pending) |
| 2026-12-12 05:33 | `3af0c583f3ae0e9600f1f308a7b25b66f5766db2` | `7941e401af113fb0aa53d17529893a82b5469817` | Complete VGGT pre-registration draft (not frozen) |
| 2026-12-12 05:42 | `0d785c075958b23fc72a4c4a4c8742eef28e635d` | `6b038381a2bcef81fe0507dbb13fe2133662fa82` | Apply pre-registration decisions; add random-image probe and memory tests |
| 2026-12-12 06:50 | `0ebbcf96d827c13a1a15b5ebbd0e4185280eb3c7` | `ee3969d0b9984c99f1919d5b504e0cf351f07efa` | Log v1 baseline seq01 run (reported from laptop) |
| 2026-12-12 06:51 | `86e1ebe26da61a3aaef988c0311bd3574745a6d5` | `5df903c2bcaa974d58cde17031b85c8b59242f2b` | Pre-registration: take p95 position error from ref_scorer |
| 2026-12-12 08:28 | `c446a71618d6f724c1948d1f53d9d9406531cc34` | `fe3d8b72fb8f75bbe907e5261ecae451d569d720` | Log v1 baseline seq03 run: mismatch with README (reported from laptop) |
| 2026-12-12 08:31 | `2b26ef99372f1a796462ef407c7f4a4bf9006c07` | `8e07b280417940577e6764f84c5ff943fc8999cc` | Pre-registration: record data permission as verbal, from team call |
| 2026-12-12 09:42 | `75e20fdcb89b6b9424f45e5a3db39e76c91c1a88` | `0dbecb756159e9f1b311fd44e1cff6d29ef6ef42` | Add Alpha job scripts for the probe and memory tests |
| 2026-12-12 10:14 | `a36b548ea2a6884128ff572947ecf1fd8750c16c` | `6a167c304b51104a597f507a49ceed8e6786b4fd` | Log VGGT probe run on Alpha (random images) |
| 2026-12-12 10:25 | `bfef93d03f2cbc81324b7b8bbc55bf2152ef9fa7` | `60849d6f568322ba1b1f6c671d1a30e0fbe3d9cc` | Log VGGT memory test on Alpha (random images) |
| 2026-12-12 15:06 | `fcf9a572ebb7e1f07a706fbce8bd87002ef10223` | `21b1fcb21d2b3e58877729245b9a38c343f0e0c5` | Add check: pycolmap triangulation with fixed poses and rig |
| 2026-12-12 15:06 | `be956f0aa3fac22a8f7be03c42b699a14298eb15` | `53c1c8d9d23eb71acff471acb90045a9ead4662a` | Pre-registration draft: fill in answered items, add last-window rule |
| 2026-12-12 16:01 | `7f8aa88c7ca4a062f099e3658809716071886c1b` | `0e41a5a53305a59cb871e2d8492374500416278f` | Rewrite pre-registration draft around the accuracy limit (not frozen) |
| 2026-12-12 16:03 | `cba95689392962f69259784d1256869ca6da7a6e` | `b3cf04393124e96292ca52f33223781b9e963f32` | Pre-registration draft: data permission settled |
| 2026-12-12 16:06 | `4df7803315a50a15a9001eb30488358f3c08add0` | `03994019e6e8e75b354e8d7000f23831205adf68` | Add seeded runner for repeated C0 mappings |
| 2026-12-12 16:07 | `d56156a86842bd8d2d62731a7073d5c410325dc5` | `5d0c10922f6bd8baa3aa012e460f09677616e81e` | Add VGGT window inference with cached raw predictions |
| 2026-12-12 16:13 | `9c7233359f343cd78d27d79f563a8c15d13e1001` | `164d085ab0e522e98be8fa88ab6c4166ec7e2fb6` | Add A0, A1, A2 alignment with test; draft: B2 control, C2 checks, method-specific thresholds |
| 2026-12-12 16:31 | `d727fb5901e9f3538c455d8680a5345d6076e694` | `af44d713f97854acdc1314cd41d900d067084df7` | First VGGT result on seq01 (development): A0, A1, A2 |
| 2026-12-12 16:53 | `00194cef6bdca7d15fe3abb75ae1e49ad2243ec4` | `32877626bbfe1b1a5f20026d20e288f3a4601ed2` | Split the A2 error on seq01, correct the draft, add the B0/B1/B2 backend and the convergence test |
| 2026-12-12 17:25 | `d52cb1c72e1de3e506f69fc7f3982a81ff25c933` | `aed7b4f537c20c491d88a50cb73ee7bc1dd3b96e` | B0, B1 and B2 on seq01; VGGT on seq03 and seq06; no-motion start for the convergence test |
| 2026-12-12 17:41 | `1988ec55c8546d9a7ce6c889f50a8e06444f0c23` | `c6a026d1460d67462e62b62b67b031bd5d804895` | Development experiment C4: matches between frames far apart in time |
| 2026-12-12 17:58 | `af19647a78bffb3fb466857ba1776bb0110cdf6e` | `6f94be31cef861fcc5defdab28ce21baa13981ca` | Five C0 repeats and B1 on seq03 |
| 2026-12-12 18:48 | `e5e77089bc14666274d1c567e28611b0415586f4` | `2c3c6b7c5c8079659f915b1fc38f6046caaf6a39` | seq03 B0/B2, long-range matching (no gain), noise and gyroscope checks |
| 2026-12-12 19:44 | `6dd46503cf98c9a3e41f4bf0115e8e5ea7cbd069` | `a6573d2d677344be4978bcaaeb4edc71dcf642a4` | Five C0 repeats on seq01 |
| 2026-12-12 19:45 | `a2dc4c637a567f537bd3afcd7043ac8257fb506b` | `da22bf658ffa8d4a9e511d080ffd6a82af07ec31` | C3 development: estimate the right camera pose from images, apply it across recordings |
| 2026-12-12 20:38 | `7eb6eaeae36d87b91bf7c2a761faec33ba5162ed` | `70003306328d105c8688f8ca6b420015510ffd02` | B3: stereo odometry start; convergence test on seq01; static start works on a second run |
| 2026-12-12 21:16 | `d2fae24a41205bd2480fdd0d49fcef7a5e1ba2a3` | `fe254d4df215e0e8ecb0f1d8d45fd5c914d5eacf` | C5 development: gyroscope-assisted rotations |
| 2026-12-12 21:27 | `1bb9d6c054dc2a395f66cdc9629da22d1b54df44` | `7bb358deb3318b6f3147684ca575801fe5e992f1` | C3 cross-tests on seq01 and seq03, static start repeats |
| 2026-12-12 21:36 | `dc888f0c724b1ee4b07cfdb1e249cb86269ec297` | `0432b44d100d0e239df3d8b9a789244aae65d207` | Scale from one recording applied to the other (exploratory): seq03 0.987 mm |
| 2026-12-12 21:46 | `aa566522ef15877a7709775ed18c1217c6abcaf7` | `62f2b22a389ea9488f81701fc2868e0df53dcbf7` | Static start on seq03, first C0 run on seq06 |
| 2026-12-12 22:16 | `ac413de1727e982bbf1acb541dc49fb36cfee0c5` | `1cb30eeed3b769f993e7d4c31de7f20c4e86851d` | B3 on seq01 and seq03, B0 to B2 on seq06, gyroscope test on seq01 (no gain) |
| 2026-12-12 22:33 | `2ec470f38b855f10cdecbef8adabc23e67708c07` | `5abd541bbe7326683d6cbb175b72cf4948a7cb2c` | VGGT-Omega on seq01 (A2 6.0 mm); gyroscope test on seq03 (no gain) |
| 2026-12-12 22:43 | `373fd539255d17f7f38aed0750380ea390570191` | `c694b555a3b90e0fee8f3238a698942cd725508e` | B4 on seq01, leave-one-out calibration on seq06 |
| 2026-12-12 22:58 | `d8697ca7dfcfb3db4cee45625c6fa8112e58b698` | `611747b71e684705d2249717a7da4372ca626957` | Research review: state, decisions and three active tasks; subpixel refinement code |
| 2026-12-12 23:00 | `714accc87f1b10b883593e7c595dd57e7195384d` | `dcd75f74fc30a01d012411e6ea4f6f820fc6fc62` | D-CAL: upper limit of what a static calibration can explain (diagnostic, uses the reference) |
| 2026-12-12 23:01 | `29d28d56fccf0b0fd28ba7423f2d103bb8ca8c18` | `617fb523ccca04931342ddd66d593f428c751b06` | Leave-one-out calibration on seq01 |
| 2026-12-12 23:07 | `c382d93ee23b73e0974dfee14c025452e9dc313d` | `77a19afa8b8fa3bffd882d79502a6787ac73d1a5` | Leave-one-out calibration on seq03: better than B2 on all three recordings |
| 2026-12-12 23:39 | `84b07fccbc17b726e7456e97255c619343c34b01` | `df6809249300c46c41db2f72efb447a15ff5d0bb` | D-CAL: conditioning, stability over time and transfer check; first-45-frame table |
| 2026-12-12 23:41 | `ca364ec1d88231e6441cbfadd8460b766f8e2357` | `fdca75526ab5cc7d754a7ed3360ea9086c6beb79` | C2 on seq01, B3 and static start on seq06, attribution with separate calibration and test halves |
| 2026-12-12 23:42 | `4f3199e2898f8c52802f4e308a481a2db1575447` | `ddd96df3d348b4712da625a00e5b64db7e8af009` | Research state: corrections after the independent review |
| 2026-12-12 23:49 | `5fdcde83fb28f805df069e0b4cbb1c5570f74a1a` | `78648eef9967493870c682d0f74e07c22c5fb3c3` | D-CAL on seq01: upper limit 1.562 mm; static start on seq06 |
| 2026-12-13 00:07 | `51c71853ec9407edba4164f8a53909e8dfadd4a1` | `711383e61e4e3d1bcb005d7e4fa8a091be52e9e4` | Five C0 repeats on seq06 |
| 2026-12-13 00:12 | `1d9208a4c4db8bb93eeb2fd68490a4be8020c61a` | `5e921991f858f1ac9a6def32cba2e3a2181b2dfb` | C2 on seq03: no gain, rejected by its rule; D-CAL on seq06: upper limit 1.040 mm |
| 2026-12-13 00:28 | `17c7631478641c0118b4f0fffd628adecd9bc1e9` | `874514f88a080c1e74b7fb9c6d5160517a4d791f` | D-CAL on seq03: upper limit 1.018 mm |
| 2026-12-13 00:57 | `7b8be187a7cde93f75790cb6777b6c9e2b6395ad` | `f8cc3f193df7a27d6a3e8a8707deead1b4073066` | Research review: PIVOT to the scene shared by all recordings; T1 to T3 closed |
| 2026-12-13 00:59 | `4eddd8f30c63bff453aa071f0a0f05ecd020296b` | `f07071edbed0880a04c232e3a833afe3de5e6290` | T4/T5: shared-scene size and localisation in another recording's map, with a synthetic test |
| 2026-12-13 01:24 | `c27fe26dd08e1d4cd7eab013007b03fbb0300ff3` | `efb61ef0d07b746449e535dcbf40b436d375a6d8` | T4 done: the slow error belongs to the reference; stop shape work, escalate the reference |
| 2026-12-13 02:24 | `4f00e2fb84cd277255de4141eafcc87c3bd34357` | `e6c07c2d9ec86e69b92b58ba675824d4efd3f327` | T5: scale through the shared scene, fixed settings and synthetic test; clean timing on seq06 |
| 2026-12-13 02:48 | `7cd1be8f7d9695cc272d1e67ca243419d2ae0712` | `68b25a066f348569cd22b2cef4cee6e681db26fc` | T5 leave-one-out on B3; one script for the final test |
| 2026-12-13 02:48 | `617612ab04d243041a03333b376d9db22fa364a4` | `53feb0475aee3d8def95dd64a6483d70ce4657e6` | Proposal for the final test (not frozen); T5 and T6 recorded |
| 2026-12-13 03:40 | `b3550c1bb64c0775deb2bbf51e26397045854623` | `a64dfc0b1fcefb440eeadf2c135c21c26662c415` | Rehearsal of the final test on seq03; spread of C0 corrected, success rule made stricter |
| 2026-12-13 04:53 | `3d71bd7bda51635525a3ac5f1b8d5c295bbfedc9` | `99229acd33b7f85a6e24faa32d37281ff8d3de4f` | Scoring script for the final test, written and tested on development data before the freeze |
| 2026-12-13 04:55 | `66166b1b765400e6309e212dbd2f0f6ea38277f2` | `ddbccbdc6d6137208e73d3732e9799504fe664bd` | Freeze the configuration for the final test on seq02, 04, 05, 07, 08, 09 and 10 |
| 2026-12-13 13:44 | `b144bfa0dbce573a401e8c22b3d0d19e2160042a` | `4cf76837efc1720b0dd7c636deee26ce4651fda1` | Final test: seq10 interrupted by a power-off, logged; hashes of the six finished outputs before scoring |
| 2026-12-13 14:03 | `545f22d146b124e529ff369dacbdb9609c329ca9` | `3b2be93dd4b1acca8d5a62ac38c7629eca3440b6` | E1: experiment card, data preparation and DROID-SLAM runner for the public ESS-IO benchmark, before any run |
| 2026-12-13 14:13 | `509b670c536df77c6559352f470d68a38e30256c` | `4381aba225831e7d4cb6b1e5a041b6869f4b805a` | E1: scoring script with the rules of the experiment card, tested on made-up paths before any result |
| 2026-12-13 14:41 | `9f39937901842ced86821d0aa043ca38521ec8b0` | `16b2b4cb6a8707389d3b166a582004a78050f5ba` | Final test: hashes of all seven outputs, recorded before scoring |
| 2026-12-13 14:41 | `ee386ce8d12955d4a156aeadd6a17d795bf896ef` | `c99169e3ee494e89f42f0104f88f6d49297b9d0b` | Final test: official results of all five methods on seven recordings, unchanged output of the frozen scoring script |
| 2026-12-13 15:42 | `0ffd277e273e5ffb1ecc8c839e127581efb23582` | `99122213741d8856c329f5abd12d135c7398f1ee` | Final engineering review: STOP and ESCALATE, keep B3 without a scale factor |
| 2026-12-13 19:03 | `19a67c5e52eedb6ee4ebf5d8dce1953660e6a0e8` | `7d8695e90137df8136ab759ca9a7e59db60d0333` | E2: rules and scoring script for DROID-SLAM on seq01, seq03 and seq06, before any run |
| 2026-12-13 19:15 | `5e110d85cbee99565a24aa514a31a4d0ce006c8a` | `77fde207a0b0b22947c5a442e8d1559ca30d1115` | E2: DROID-SLAM on seq01, seq03 and seq06 is not better than B3, nine runs logged |
| 2026-12-13 22:07 | `ea111aed4089f040c3494d89d3c86e3013402b3b` | `45ee21e4ef54a3e0fa3332603b4d79e293c839fc` | E1: results on ESS-IO, DROID-SLAM is better than C0 and B3 on both clips, 18 runs logged |
| 2026-12-14 01:38 | `1ef1f069d1af5652dcb44934e3f821ba72cc606f` | `d831dcbbd5f97ecf193d65ce9d132649194169f3` | E3: rules and comparison script for DROID-SLAM on seq10, before any run |
| 2026-12-14 01:52 | `dc5dce15cb3143f50a2479c76541d23bbcacd4e4` | `f4c49544011500133643c71226e1447be5e68f49` | E3: DROID-SLAM on seq10 supports B3, reference jumps confirmed but they do not explain the 8 mm, three runs logged |
| 2026-12-14 02:14 | `2a782f057ef91386b707e610a4bb1c68de45c83f` | `f0d7bcbb2d4666797155edc568e8c7c9450c0058` | The organisers cannot be asked: reference accuracy stays unknown, task closed |
| 2026-12-14 02:29 | `cea205099e363238e5e255b9e04ab1bdfbdd1af7` | `b210db6e61e5e59a73309277678ada1ec26949f5` | README: B3 without a scale factor, final test numbers, v3 scale withdrawn, faults of the reference |
| 2026-12-14 02:29 | `3f097a2804625db7f3345cf27b7dfec3a5ffc3ec` | `c1831a263c5f096ca83127a9955a77cdf8880f5c` | B3 on seq11 to seq20: setup and warning limits, before any run finished |
| 2026-12-14 12:25 | `4daa4bd3345b5421c76795a86e10fe3265134733` | `e443f13d0d30badbed91894125418a3739360e03` | B3 on seq11 to seq20: ten paths, every frame posed, one warning (seq19), no scores possible |
| 2026-12-14 13:00 | `7e9548d36f70941621619c5af4af0c8f45837b61` | `5c00febe73030627887205b48a056a4bdc962453` | E4: rules for DROID-SLAM on seq19 before any run; README wording; workspace path as a variable |
| 2026-12-14 13:01 | `37efb3c53a681b2d658bb9b0ff5f8d354783424b` | `53e9f03037f7d8ea22bc999e548ef9ada6356a91` | tasks: E4 is waiting for the cluster |
| 2026-12-14 13:11 | `7681d6cf77d5ca06338587beacf158335d672081` | `908aa70c70576ea7263f16f4303500e738824093` | Merge vggt-bench: B3 as the main method, final test, corrected README |
