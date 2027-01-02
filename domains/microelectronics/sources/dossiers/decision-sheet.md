# Decision sheet for the open microelectronics sources

Prepared by an agent on 2027-01-02 for `authorize-microelectronics-sources`. The group audit checks
it first. Nothing here is approved. No data endpoint was called for it.

The owner approves, narrows or rejects each line. A missing answer means no collection.

## Questions for the owner

1. **Is the use of KN private and non-commercial?** The terms of Bosch Sensortec and ams OSRAM turn
   on it, and the silence of Sensirion and Cologne Chip is acceptable only for private copies.
   - Yes (recommended if it is true): KN keeps their pages and datasheets in the private archive.
   - No or not sure: these manufacturers move to curated observations, and ams OSRAM is excluded.
     The MVP then has one manufacturer with archived documents, Raspberry Pi. The others count
     through cited pages.
2. **May KN request author names from Crossref?** The institutes of authors stand only in the author
   field.
   - No (recommended): no personal data is stored. Publications show publisher and funders, not institutes.
   - Yes: the private archive holds names. The database keeps only the institutes.
3. **Do the Ukrainian phrases in [watch-topics.json](watch-topics.json) match your usage?** An agent
   proposed them. Read them with `python3 -m json.tool --no-ensure-ascii <file>`.

## Sources to decide

| Source | Route | No account | Raw data kept | Export | Sample budget | Topics | Proposal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [MLPerf Tiny](mlperf-tiny.md) | Archive of each round | Yes | Dataset 3,650 days | Permitted | 6 requests, 300 MiB | 2 | Approve |
| [CORDIS](cordis.md) | SPARQL queries | Yes | Dataset 3,650 days | Permitted | 20 requests, 50 MiB | 1-4 | Approve |
| [Crossref](crossref.md) | API without names and abstracts | Yes | Dataset 3,650 days | Permitted | 40 requests, 20 MiB | 1-4 | Approve |
| [arXiv](arxiv.md) | OAI-PMH, reserve | Yes | Dataset 3,650 days | Permitted | None now | 1-4 | Hold |
| [Raspberry Pi](raspberry-pi.md) | Datasheet files | Yes | Documents 3,650 days | Private | 10 requests, 60 MiB | 2 | Approve |
| [Bosch Sensortec](bosch-sensortec.md) | Pages and datasheets | Yes, ten datasheets excepted | Pages and documents 1,095 days | Private | 25 requests, 80 MiB | 1 | Approve if question 1 is yes |
| [Sensirion](sensirion.md) | Pages and datasheets | Yes | Pages and documents 1,095 days | Private | 25 requests, 80 MiB | None | Approve if question 1 is yes |
| [Cologne Chip](cologne-chip.md) | Pages and datasheets | Pages yes, documents unknown | Pages and documents 1,095 days | Private | 15 requests, 60 MiB | 2 | Approve if question 1 is yes |
| [Boreas](boreas.md) | Pages | Pages yes, documents unknown | Pages and documents 1,095 days | Private | 10 requests, 20 MiB | None | Hold |
| [NXP](nxp.md) | Curated only | Yes, some documents excepted | None | Private | No request | 2 | Approve as curated |
| [ams OSRAM](curated-only-manufacturers.md#ams-osram) | Curated only | Unknown for each document | None | Private | No request | 4 | Approve if question 1 is yes |
| [NanoXplore](curated-only-manufacturers.md#nanoxplore) | Curated only | Unknown for each document | None | Private | No request | 2 | Approve as curated |
| [Blumind](curated-only-manufacturers.md#blumind) | Curated only | Unknown for each document | None | Private | No request | 2 | Approve as curated |
| [SPARK](curated-only-manufacturers.md#spark-microsystems) | Curated only | Unknown for each document | None | Private | No request | None | Approve as curated |
| [Teledyne DALSA](curated-only-manufacturers.md#teledyne-dalsa) | Curated only | Unknown for each document | None | Private | No request | 4 | Hold, benchmark |
| [Teledyne e2v](curated-only-manufacturers.md#teledyne-e2v) | Curated only | Unknown for each document | None | Private | No request | 4 | Hold, benchmark |
| [EU acts](trade-policy.md#european-union) | CELLAR | Yes | Texts 3,650 days | Private until confirmed | 10 requests, 50 MiB | Policy | Approve |
| [US Federal Register](trade-policy.md#united-states-federal-register) | API | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approve |
| [US regulations](trade-policy.md#united-states-code-of-federal-regulations) | Bulk file | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approve |
| [UK legislation](trade-policy.md#united-kingdom) | API | Yes | Texts 3,650 days | Private until confirmed | 10 requests, 50 MiB | Policy | Approve after the licence page is read |
| [Canadian laws](trade-policy.md#canada) | GitHub repository | Yes | Texts 3,650 days | Permitted | 10 requests, 50 MiB | Policy | Approve |
| [Ukrainian laws](trade-policy.md#ukraine) | None, `robots.txt` bars KN | Yes | None | - | None | Policy | Hold |

Not proposed: Melexis is blocked, and LYNRED and X-FAB are excluded by their terms. See
[sources without a dossier](blocked-sources.md).

## What a rejection removes

| Rejected | Lost result of the MVP |
| --- | --- |
| MLPerf Tiny | The benchmark source, and the only matched values for `C02` |
| CORDIS and Crossref, both | The research source, and every priority topic |
| One of CORDIS and Crossref | Projects or publications. The MVP still has a research source |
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

## How an approval is recorded

For each approved line the record names the approver, a decision reference, the scope, the budget
and the expiry. An agent then adds `sampling_authorized` to the
[lifecycle registry](../../seeds/source-lifecycle.yaml). Curated sources go to `approved`.
