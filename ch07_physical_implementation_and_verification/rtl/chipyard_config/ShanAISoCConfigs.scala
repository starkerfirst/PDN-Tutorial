package chipyard

import chisel3._
import org.chipsalliance.cde.config.{Config, Parameters}
import freechips.rocketchip.diplomacy.{LazyModule, ValName}
import freechips.rocketchip.tile.{BuildRoCC, OpcodeSet}
import gemmini._
import gemmini.Arithmetic.SIntArithmetic

/** Compact 28nm AI SoC configuration for the VLSI_Shan-class 2.0 x 2.0 mm die:
  *   - 1x RV64IMAC Rocket core (4 KiB L1 I$ + 4 KiB L1 D$, Sv39 VM, no FPU/BTB)
  *   - 1x 8x8 INT8 Weight-Stationary Gemmini systolic array:
  *       * 32 KiB single-port scratchpad (4 banks x 1024 x 64b)
  *       * 16 KiB true dual-port accumulator (2 banks x 256 x 256b)
  *   - 32 KiB on-chip MBUS System SRAM (0x8000_0000), BootROM, CLINT, PLIC,
  *     JTAG DTM, and UART
  *   - Coherent BroadcastManager (no large L2 InclusiveCache), no off-chip
  *     AXI4 DRAM or SerialTL pins, matching QFN-64 packaging budget
  */
object ShanGemminiConfig {
  val int8x8: GemminiArrayConfig[SInt, Bool, UInt] = GemminiArrayConfig[SInt, Bool, UInt](
    opcodes = OpcodeSet.custom3,
    inputType = SInt(8.W),
    weightType = SInt(8.W),
    accType = SInt(32.W),
    spatialArrayInputType = SInt(8.W),
    spatialArrayWeightType = SInt(8.W),
    spatialArrayOutputType = SInt(20.W),
    dataflow = Dataflow.WS,
    tileRows = 1,
    tileColumns = 1,
    meshRows = 8,
    meshColumns = 8,
    ld_queue_length = 4,
    st_queue_length = 4,
    ex_queue_length = 4,
    reservation_station_entries_ld = 4,
    reservation_station_entries_st = 4,
    reservation_station_entries_ex = 8,
    sp_banks = 4,
    sp_singleported = true,
    sp_capacity = CapacityInKilobytes(32),
    spad_read_delay = 1,
    acc_banks = 2,
    acc_singleported = false,
    acc_capacity = CapacityInKilobytes(16),
    acc_latency = 2,
    dma_maxbytes = 64,
    dma_buswidth = 64,
    shifter_banks = 1,
    aligned_to = 1,
    mvin_scale_args = None,
    mvin_scale_acc_args = None,
    mvin_scale_shared = false,
    acc_scale_args = Some(ScaleArguments(
      (t: SInt, u: UInt) => {
        val point_five = Mux(u === 0.U, 0.U, t(u - 1.U))
        val zeros = Mux(u <= 1.U, 0.U, t.asUInt & ((1.U << (u - 1.U)).asUInt - 1.U)) =/= 0.U
        val ones_digit = t(u)
        val r = (point_five & (zeros | ones_digit)).asBool
        (t >> u).asSInt + Mux(r, 1.S, 0.S)
      }, 1, UInt(8.W), -1
    )),
    acc_read_full_width = false,
    acc_read_small_width = true,
    use_dedicated_tl_port = true,
    tlb_size = 4,
    use_tlb_register_filter = true,
    max_in_flight_mem_reqs = 8,
    ex_read_from_spad = true,
    ex_read_from_acc = false,
    ex_write_to_spad = false,
    ex_write_to_acc = true,
    hardcode_d_to_garbage_addr = true,
    use_shared_tlb = true,
    tile_latency = 0,
    mesh_output_delay = 1,
    num_counter = 4,
    has_training_convs = false,
    has_max_pool = false,
    has_nonlinear_activations = true,
    has_dw_convs = false,
    has_normalizations = false,
    has_first_layer_optimizations = false,
    has_loop_conv = false,
    use_shared_ext_mem = false,
    clock_gate = false,
    headerFileName = "gemmini_params_shan8x8.h"
  )
}

class WithShanINT8Gemmini8x8 extends Config((site, here, up) => {
  case BuildRoCC => up(BuildRoCC) ++ Seq(
    (p: Parameters) => {
      implicit val q = p
      implicit val v = implicitly[ValName]
      LazyModule(new Gemmini(ShanGemminiConfig.int8x8))
    }
  )
})

class ShanAISoCConfig extends Config(
  new WithShanINT8Gemmini8x8 ++
  new freechips.rocketchip.rocket.WithNMedCores(1) ++
  new chipyard.config.WithSystemBusWidth(64) ++
  new chipyard.config.WithTileFrequency(100.0) ++
  new chipyard.config.WithUniformBusFrequencies(100.0) ++
  new chipyard.config.WithBroadcastManager ++
  new testchipip.serdes.WithNoSerialTL ++
  new testchipip.soc.WithNoScratchpadMonitors ++
  new testchipip.soc.WithMbusScratchpad(base = 0x80000000L, size = 32 * 1024, banks = 1) ++
  new testchipip.soc.WithNoScratchpads ++
  new freechips.rocketchip.subsystem.WithNoMemPort ++
  new freechips.rocketchip.subsystem.WithoutTLMonitors ++
  new chipyard.config.AbstractConfig
)
