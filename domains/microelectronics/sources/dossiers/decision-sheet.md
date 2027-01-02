# Decision sheet for the open microelectronics sources

Prepared by an agent on 2027-01-02 for `authorize-microelectronics-sources` and checked by the group
audit on the same day ([record
0233](../../../../docs/impl/records/0233-microelectronics-elt-open-source-approval-implementation-audit.md)).
The owner decided on every line on the same day. No data endpoint was called for it.

An approval covers a bounded sample or curated observations, and no full collection. A line on hold
means no collection.

## Questions for the owner

The owner answered all three on 2027-01-02 ([record
0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

1. **Is the use of KN private and non-commercial?** Yes. KN can keep the pages and datasheets of Bosch
   Sensortec, Sensirion and Cologne Chip in the private archive. NXP and ams OSRAM can enter as curated
   values. The terms of these two say "personal", so the answer counts for the use by the owner alone.
   When others work with KN or its use becomes commercial, the owner decides on these five sources
   again. Without the condition the first three move to curated observations, and NXP and ams OSRAM are
   excluded. NXP is the only source for `C03` and `C06`.
2. **May KN request author names from Crossref?** No. No personal data is stored. Publications show
   publisher and funders, and not the institutes of authors.
3. **Do the Ukrainian phrases in [watch-topics.json](watch-topics.json) match the usage of the owner?**
   Yes, without a change.

## Decisions on the sources

The owner stated that all use of KN is private and non-commercial, and applied that to this table. The
proposals became the decisions. A sample of a policy source expires on 2028-01-02, any other on
2027-07-01. After that date the owner decides again.

| Source | Route | No account | Raw data kept | Export | Sample budget | Topics | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [MLPerf Tiny](mlperf-tiny.md) | Archive of each round through the GitHub API | Yes | Dataset 3,650 days | Permitted, with the footnote of MLCommons | 10 requests, 300 MiB | 2 | Approved |
| [CORDIS](cordis.md) | SPARQL queries | Yes | Dataset 3,650 days | Permitted, objectives private until the sample shows their licence | 20 requests, 50 MiB | 1-4 | Approved |
| [Crossref](crossref.md) | API without names and abstracts | Yes | Dataset 3,650 days | Permitted | 40 requests, 20 MiB | 1-4 | Approved |
| [arXiv](arxiv.md) | OAI-PMH, reserve | Yes | Dataset 3,650 days | Permitted | None now | 1-4 | On hold |
| [Raspberry Pi](raspberry-pi.md) | Datasheet files | Yes | Documents 3,650 days | Private | 15 requests, 60 MiB | 2 | Approved |
| [Bosch Sensortec](bosch-sensortec.md) | Pages and datasheets | Yes, ten datasheets excepted | Pages and documents 1,095 days | Private | 25 requests, 80 MiB | 1 | Approved |
| [Sensirion](sensirion.md) | Pages and datasheets | Yes | Pages and documents 1,095 days | Private | 25 requests, 80 MiB | None | Approved |
| [Cologne Chip](cologne-chip.md) | Pages and datasheets | Pages yes, documents unknown | Pages and documents 1,095 days | Private | 15 requests, 60 MiB | 2 | Approved |
| [Boreas](boreas.md) | Pages | Pages yes, documents unknown | Pages and documents 1,095 days | Private | 10 requests, 20 MiB | None | On hold |
| [NXP](nxp.md) | Curated only, read by a person | Yes, some documents excepted | None | Private | No request | 2 | Approved as curated |
| [ams OSRAM](curated-only-manufacturers.md#ams-osram) | Curated only | Unknown for each document | None | Private | No request | 4 | Approved as curated |
| [NanoXplore](curated-only-manufacturers.md#nanoxplore) | Curated only | Unknown for each document | None | Private | No request | 2 | Approved as curated |
| [Blumind](curated-only-manufacturers.md#blumind) | Curated only | Unknown for each document | None | Private | No request | 2 | Approved as curated |
| [SPARK](curated-only-manufacturers.md#spark-microsystems) | Curated only | Unknown for each document | None | Private | No request | None | Approved as curated |
| [Teledyne DALSA](curated-only-manufacturers.md#teledyne-dalsa) | Curated only | Unknown for each document | None | Private | No request | 4 | On hold, benchmark |
| [Teledyne e2v](curated-only-manufacturers.md#teledyne-e2v) | Curated only | Unknown for each document | None | Private | No request | 4 | On hold, benchmark |
| [EU acts](trade-policy.md#european-union) | CELLAR | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approved |
| [US Federal Register](trade-policy.md#united-states-federal-register) | Bulk files of GPO. Its own API is unknown | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approved |
| [US regulations](trade-policy.md#united-states-code-of-federal-regulations) | Bulk file | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approved |
| [UK legislation](trade-policy.md#united-kingdom) | API | Yes | Unknown, nothing kept until the licence is read | Private, licence unknown | 10 requests, 50 MiB | Policy | On hold until its licence page and `robots.txt` are read |
| [Canadian laws](trade-policy.md#canada) | GitHub repository | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approved |
| [Ukrainian laws](trade-policy.md#ukraine) | None, `robots.txt` bars KN | Yes | None | - | None | Policy | On hold |

### What rests on an inference

No text states these points. The approval accepts them.

| Sources | Inference |
| --- | --- |
| MLPerf Tiny, Canadian laws | GitHub permits the download of openly licensed files through its API for a private archive |
| CORDIS | The open licence of the bulk datasets also covers the same data from SPARQL |
| EU acts | The reuse right of EUR-Lex also covers the copy in CELLAR |
| Raspberry Pi | The Creative Commons grant prevails over a later restrictive paragraph |
| Bosch Sensortec, Sensirion, Cologne Chip, Boreas | Private copies are allowed where the text is silent, for private non-commercial use |
| All curated sources | One cited value is a fact and no copy. This is weakest for NanoXplore, whose terms also forbid "use". The terms of NXP and ams OSRAM do so for other than personal non-commercial use |

Not proposed: Melexis is blocked, and LYNRED and X-FAB are excluded by their terms. See
[sources without a dossier](blocked-sources.md).

## What a rejection removes

| Rejected | Lost result of the MVP |
| --- | --- |
| MLPerf Tiny | The benchmark source, and the only matched values for `C02` |
| CORDIS and Crossref, both | The research source, and every priority topic |
| One of CORDIS and Crossref | Projects or publications. The MVP still has a research source |
| NXP | The only source for the profiles `C03` and `C06` |
| Two or more of the manufacturers | The goal of three manufacturers, unless curated ones replace them |
| Trade policy | The market panel of `microelectronics-context`. The MVP does not need it |

## Product classes of the comparison profiles

| Profile | Classes | Open route | Curated only | Still without an open source |
| --- | --- | --- | --- | --- |
| `C01` acoustic node | Microcontroller, sensor, microphone, radio | Raspberry Pi; Bosch Sensortec for motion sensors | NXP, SPARK | Microphones, LPWAN radios |
| `C02` tiny inference | Microcontroller with accelerator | MLPerf Tiny results; Raspberry Pi without accelerator | NXP | Datasheets of microcontrollers with an accelerator |
| `C03` edge vision | Application processor | None | NXP | Application processors |
| `C04` FPGA | FPGA | Cologne Chip | NanoXplore | SoC FPGA |
| `C05` high-speed imaging | Image sensor | None | ams OSRAM, Teledyne | Image sensors |
| `C06` power | Converter, power management | None | NXP | Power management and switches |
| `C07` emerging IP | Analog IP, test chip | CORDIS and Crossref for projects and papers | Blumind | Measured values of test chips |

Sensirion and the environmental sensors of Bosch Sensortec fill `O.SENS.ENV`. No profile compares
that class yet. STMicroelectronics and Infineon would fill most gaps and wait for `supply-crawlers`.

## Priority topics

The phrases, concept references and context rules are in [watch-topics.json](watch-topics.json). A
match is a lead and confirms no tag.

| Topic | Watches | Open sources | English phrases, in short | Gap |
| --- | --- | --- | --- | --- |
| 1. Event-driven sensing | `MT1` | Crossref, CORDIS, Bosch Sensortec | acoustic wake-up, vibration monitoring, wake-on-motion, batteryless sensing | Microphones |
| 2. Inference at the sensor | `MT2` | MLPerf Tiny, Crossref, CORDIS, Cologne Chip, Raspberry Pi | in-sensor computing, near-sensor computing, TinyML, FPGA feature extraction | Datasheets of accelerators |
| 3. Intermittent coverage | `MT3` | Crossref, CORDIS | low-power mesh network, store-and-forward gateway, satellite IoT | Products |
| 4. Optical sensing | `MT4A`-`MT4E` | Crossref, CORDIS | event camera, polarimetric imaging, computational spectrometer, metasurface optics, distributed fiber sensing | Products, and a tag for the last two |

## How the approval is recorded

[Record 0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)
names the scope, budget and expiry. In the [lifecycle registry](../../seeds/source-lifecycle.yaml) a
source with a sample is `sampling_authorized`, and a curated one is `approved`. A source on hold
stays `investigating`.
