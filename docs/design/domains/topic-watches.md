# Technology topics to follow

What has appeared or changed since the last review that could help a sensor collect, process or
deliver useful information on limited power? This question guides the technology watch in the
[microelectronics MVP](../spec.md#microelectronics-mvp).

Use the existing product, project, publication and benchmark classes. A watch selects records across
those classes. It can combine technology, application and search terms without changing the primary
class of a product. A field sensor with a satellite modem can appear under both sensing and
connectivity with the same identity.

## First topics to review

Start with the component decisions closest to low-power electronics and embedded computing. The
order below guides review when source coverage or the request budget is limited. The codes refer to
the [microelectronics vocabulary](microelectronics.md#classification-axes) and the
[proposed watches](../../../domains/microelectronics/seeds/proposals/data_sources_v1/04_prospective_signals.json).
Each row lists alternative ways to find evidence. A record need not carry every tag.

| Priority topic | Gap in the proposed watch | Terms to try and tags to reuse |
| --- | --- | --- |
| 1. Event-driven sensing for equipment and the environment | `W01` covers low power, events and harvesting but misses the sensing method. | Look for acoustic wake-up, vibration monitoring, wake-on-motion and batteryless sensing. Pair `T.EVENT`, `T.ULP` or `T.HARV` with the relevant `T.ACO`, `T.IMU`, `T.MEMS` or `T.AFE`. Filter by industry (`APP.33`), agriculture and natural resources (`APP.35`) or sensor networks (`APP.X2`). |
| 2. Inference and data reduction at the sensor | `W02` covers accelerator technologies and `W04` covers FPGA designs. Neither singles out processing at the sensor. | Look for in-sensor computing, near-sensor inference, TinyML and FPGA feature extraction. Include microcontrollers (`T.MCU`) alongside `T.FPGA`, `T.NPU`, `T.AIMC`, `T.CIM` and `T.NEURO`. Use `APP.X6` for edge compute. |
| 3. Connectivity for sites with intermittent coverage | `W05` groups radios by link technology. The use case spans local mesh and satellite IoT. | Look for low-power mesh, store-and-forward sensor gateways and satellite IoT modules. Use `T.LPWAN` or `T.NTN` with `APP.X2` or `APP.X4`. Keep the module distinct from a network service. |
| 4. Optical sensing for inspection | `W03` covers imagers and optics broadly. A single tag cannot distinguish these methods. | Keep separate searches for event cameras, polarimetric imaging, spectral reconstruction, metasurface optics and distributed fiber sensing. Use `T.EVENT`, `T.CIS`, `T.VISION`, `T.IR` or `T.PIC` where supported. Use `APP.X3` for inspection or `APP.35` for agricultural use. |

Retain the existing proposals for power conversion and storage (`W06`) and memory and integration
(`W07`). For example, power management (`T.PM`) and battery sensing (`T.BAT`) can refine the first
watch.

## How to use the terms

Keep the watch name, parent watch, search phrases, applicable concept IDs and source scope in
reviewed data. Use the full domain and scheme when resolving a short code. Review English and
Ukrainian search phrases for each supported source. A matching phrase supplies a lead. Only evidence
about the record can support a tag assignment.

For example, search for "distributed acoustic sensing" or "distributed fibre sensing" with optical
context. The acronym "DAS" alone also finds direct-attached storage. A fiber sensor need not contain
an integrated photonic circuit, so do not assign `T.PIC` on that phrase alone. Keep a useful phrase
without an exact tag searchable. Propose a new concept through vocabulary review only when records
need that distinction for classification.

## What to read each period

- **Weekly reading.** Review new or revised publication metadata from the approved open index (`D14`
  or `D15`). Include new benchmark releases from MLPerf Tiny (`D16`) when relevant to the topic.
- **Monthly reading.** Review projects and updates in CORDIS (`D04`), newly listed components and
  dated datasheet revisions from approved manufacturers. Keep project funding, reported results and
  product availability distinct.

These are suggested reading intervals. The [first wave](microelectronics.md#sources) uses
operator-started collection within approved budgets. Changing a filter or reopening a period uses
the data already collected. A later schedule needs its own approval.

Use the first archived observation of each record or source revision to place it in a review period.
Show the source date separately, so an older paper first seen this week keeps its original date. A
repeat capture of unchanged content, a new tag or an archive rebuild adds no news. Show all matching
topics on one entry and link to the evidence.

Show the [last confirmed fetch](../../impl/current/source-management.md#source-health-and-freshness)
and any missing, stale or incomplete source coverage alongside the results. A period with no matches
is meaningful only within the coverage shown.

## Related topics in the other domains

These are later views of related evidence. The MVP can follow the components independently.
Distributed edge and robotics codes below are still proposals.

| Domain | Topics and existing vocabulary |
| --- | --- |
| [Distributed edge](distedge.md#domain-boundary) | Follow disconnected operation (`DW07`), local data reduction (`DT.DATA.REDUCE`), intermittent networks (`DT.NET.DIL`), mesh (`DT.NET.MESH`) and non-terrestrial links (`DT.NET.NTN`) for industrial and environmental sensing (`DAPP.IIOT`, `DAPP.SCI`). Use published system descriptions only. |
| [AI and robotics](roboai.md#classification-axes) | Follow on-device inference (`RW04`), sensor fusion (`RT.PER.FUS`) and fleet management (`RT.FLEET`) in inspection, logistics and agriculture (`RAPP.INSP`, `RAPP.LOG`, `RAPP.AGRI`). Remote supervision is a service (`RS04`). `RT.LRN.TELE` describes collecting training data. |
| [Space](space-technology.md#schemes) | Follow spectral Earth observation (`OBS.SPECTRAL`, `SENSING.HYPERSPECTRAL`), onboard inference (`COMPUTE.EDGE_AI`), optical ground links (`COMM.OPTICAL_GROUND`) and direct-to-device services (`COMM.D2D`). Keep the payload, spacecraft and service distinct from their components. |
| [GDELT](gdelt.md) | Later, use approved space and microelectronics media watches for leads about organizations, investment and procurement (`APP.SCOUT`, `APP.INVEST`, `APP.PROCURE`). Verify awards, releases and deployments against primary records. |
