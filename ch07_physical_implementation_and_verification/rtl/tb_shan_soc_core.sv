// ============================================================================
// Self-Checking Full-SoC Verification Testbench (`tb_shan_soc_core`)
// Cadence Xcelium 25.03 (`xrun`) -- VLSI_Shan 28nm AI SoC + Proactive IVR (Ch07)
//
// Verifies end-to-end digital core (`shan_soc_core`) with real elaborated
// Chipyard `DigitalTop` (RV64IMAC Rocket + 8x8 INT8 Gemmini) and all 15
// compiled TSMC 28nm HPC+ hard SRAM Verilog models:
//   [1] BootROM -> System SRAM auto-boot executing real RV64I + Gemmini
//       custom3 8x8 INT8 systolic GEMM instructions (`config_ex`, `config_ld`,
//       `mvin`, `preload`, `compute_and_flip`, `compute_and_stay`)!
//   [2] SPI Mode-0 Host Read/Write: CHIP_ID (0x5A), xPP bias & 78 weights,
//       APE Q2.14 IIR coefficients + atomic commit, FF_GAIN, stressor config.
//   [3] Real 78-TD -> xPP -> APE -> ff_code[7:0] proactive prediction across
//       Gemmini GEMM burst + 8-bank staggered programmable load stressor
//       (0.10 A -> 0.91 A step via STRESS_TRIG_IN & SPI SW trigger).
//   [4] APE Window Comparator Calibration FSM across all 4 Shan Fig. 6 modes
//       (00:Co_up, 01:Co_down, 10:Rc_up, 11:Rc_down) + q_integ SPI readback.
//   [5] 2-GS/s Ring-Oscillator TDC Sensor capture into 64-entry circular FIFO,
//       source-synchronous SENS_CLK_OUT / SENS_DATA[7:0], and SPI FIFO pop.
//   [6] Dumps real cycle-accurate VCD activity trace (`soc_activity.vcd`) for
//       downstream PrimePower / Voltus dynamic power extraction.
// ============================================================================
`timescale 1ns/1ps

module tb_shan_soc_core;
    // Clocks & Reset
    reg        clk_100m = 1'b0;
    reg        clk_10m  = 1'b0;
    reg        rst_n    = 1'b0;

    // External Control & Status
    reg        ivr_en_in      = 1'b1;
    reg        ff_en_in       = 1'b1;
    reg        ape_cal_en_in  = 1'b1;
    wire       pgood_out;
    reg        stress_trig_in = 1'b0;

    // SPI Mode-0 Master signals
    reg        spi_sclk = 1'b0;
    reg        spi_cs_n = 1'b1;
    reg        spi_mosi = 1'b0;
    wire       spi_miso;

    // JTAG & UART (idle)
    reg        jtag_tck = 1'b0;
    reg        jtag_tms = 1'b1;
    reg        jtag_tdi = 1'b0;
    wire       jtag_tdo;
    wire       uart_tx;
    reg        uart_rx  = 1'b1;

    // Telemetry & Status Outputs
    wire [7:0] sens_data_out;
    wire       sens_clk_out;
    wire       cal_trig_out;
    wire       pwm_mon_out;
    wire       soc_busy_out;

    // IVR Macro Digital Interface
    wire       ivr_clk_10m;
    wire       ivr_en;
    wire       ivr_ff_en;
    wire [7:0] ff_code;
    wire       sens_en;
    wire       sens_clk_ref;
    reg        ov_flag    = 1'b0;
    reg        uv_flag    = 1'b0;
    reg        fast_slope = 1'b0;
    reg        pwm_mon    = 1'b0;
    reg        pgood      = 1'b1;
    reg  [7:0] sens_code  = 8'd175; // nominal 0.90 V (~6 mV/LSB)

    // 100 MHz SoC clock (10 ns period) & phase-locked 10 MHz IVR clock
    always #5  clk_100m = ~clk_100m;
    always #50 clk_10m  = ~clk_10m;
    always #50 pwm_mon  = ~pwm_mon;

    // DUT
    shan_soc_core dut (
        .clk_100m_in    (clk_100m),
        .clk_10m_in     (clk_10m),
        .rst_n          (rst_n),
        .ivr_en_in      (ivr_en_in),
        .ff_en_in       (ff_en_in),
        .ape_cal_en_in  (ape_cal_en_in),
        .pgood_out      (pgood_out),
        .stress_trig_in (stress_trig_in),
        .spi_sclk       (spi_sclk),
        .spi_cs_n       (spi_cs_n),
        .spi_mosi       (spi_mosi),
        .spi_miso       (spi_miso),
        .jtag_tck       (jtag_tck),
        .jtag_tms       (jtag_tms),
        .jtag_tdi       (jtag_tdi),
        .jtag_tdo       (jtag_tdo),
        .uart_tx        (uart_tx),
        .uart_rx        (uart_rx),
        .sens_data_out  (sens_data_out),
        .sens_clk_out   (sens_clk_out),
        .cal_trig_out   (cal_trig_out),
        .pwm_mon_out    (pwm_mon_out),
        .soc_busy_out   (soc_busy_out),
        .ivr_clk_10m    (ivr_clk_10m),
        .ivr_en         (ivr_en),
        .ivr_ff_en      (ivr_ff_en),
        .ff_code        (ff_code),
        .sens_en        (sens_en),
        .sens_clk_ref   (sens_clk_ref),
        .ov_flag        (ov_flag),
        .uv_flag        (uv_flag),
        .fast_slope     (fast_slope),
        .pwm_mon        (pwm_mon),
        .pgood          (pgood),
        .sens_code      (sens_code)
    );

    // ------------------------------------------------------------------------
    // SPI Mode-0 Master Tasks (10 MHz SCLK -> 10 core cycles/bit, rock solid)
    // ------------------------------------------------------------------------
    task automatic spi_xfer(
        input  logic        rw,
        input  logic [6:0]  addr,
        input  logic [23:0] wdata,
        output logic [23:0] rdata
    );
        logic [31:0] tx_frame;
        integer k;
        begin
            tx_frame = {rw, addr, wdata};
            rdata    = 24'd0;
            spi_sclk = 1'b0;
            spi_cs_n = 1'b0;
            #40;
            for (k = 31; k >= 0; k = k - 1) begin
                spi_mosi = tx_frame[k];
                #50;
                spi_sclk = 1'b1; // Rising edge: DUT samples MOSI
                #50;
                if (k < 24) begin
                    rdata[k] = spi_miso;
                end
                spi_sclk = 1'b0; // Falling edge: DUT shifts next MISO bit
            end
            #50;
            spi_cs_n = 1'b1;
            spi_mosi = 1'b0;
            #60;
        end
    endtask

    task automatic spi_write(input logic [6:0] addr, input logic [23:0] wdata);
        logic [23:0] dummy;
        begin
            spi_xfer(1'b1, addr, wdata, dummy);
        end
    endtask

    task automatic spi_read(input logic [6:0] addr, output logic [23:0] rdata);
        begin
            spi_xfer(1'b0, addr, 24'd0, rdata);
        end
    endtask

    // ------------------------------------------------------------------------
    // Preload real RV64I + Gemmini custom3 GEMM microbenchmark into 32 KiB
    // System SRAM (`mem_1_ext.u_sram_b0` @ 0x8000_0000) & zero all other SRAMs
    // ------------------------------------------------------------------------
    function automatic [31:0] rocc_custom3(
        input [6:0] funct7,
        input [4:0] rs2,
        input [4:0] rs1
    );
        // opcode=7'h7B (custom3), rd=0, funct3=3'b011 (xs1=1, xs2=1, xd=0)
        rocc_custom3 = {funct7, rs2, rs1, 3'b011, 5'd0, 7'h7B};
    endfunction

    task automatic write_sys_sram64(input integer word_idx, input [63:0] val);
        integer r, c;
        begin
            // 2048x64 UHD Single-Port SRAM bank uses column mux=4 (col=addr[1:0], row=addr[10:2])
            r = word_idx >> 2;
            c = word_idx & 3;
            dut.u_chipyard_soc.bank.ram.mem.mem_1_ext.u_sram_b0.MEMORY[r][c] = val;
        end
    endtask

    task automatic init_all_srams;
        integer w, r, c;
        logic [31:0] prog [0:63];
        begin
            // Zero all 15 TSMC 28nm hard SRAM macros cleanly to avoid X-propagation
            dut.u_chipyard_soc.bank.ram.mem.mem_1_ext.u_sram_b0.zeroMemoryAll;
            dut.u_chipyard_soc.bank.ram.mem.mem_1_ext.u_sram_b1.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.dcache.data.rockettile_dcache_data_arrays_0.rockettile_dcache_data_arrays_0_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.dcache.rockettile_dcache_tag_array_0.rockettile_dcache_tag_array_0_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.frontend.icache.rockettile_icache_tag_array_0.rockettile_icache_tag_array_0_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.frontend.icache.rockettile_icache_data_arrays_0_0.rockettile_icache_data_arrays_0_0_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.frontend.icache.rockettile_icache_data_arrays_1_0.rockettile_icache_data_arrays_0_0_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.spad_mems_0.mem.mem_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.spad_mems_1.mem.mem_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.spad_mems_2.mem.mem_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.spad_mems_3.mem.mem_ext.u_sram.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.acc_mems_0.mem.mem.mem_0_ext.u_dp_lo.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.acc_mems_0.mem.mem.mem_0_ext.u_dp_hi.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.acc_mems_1.mem.mem.mem_0_ext.u_dp_lo.zeroMemoryAll;
            dut.u_chipyard_soc.tile_prci_domain.element_reset_domain_rockettile.v.spad.acc_mems_1.mem.mem.mem_0_ext.u_dp_hi.zeroMemoryAll;

            // Assemble bare-metal RV64I + Gemmini 8x8 INT8 GEMM kernel @ 0x8000_0000
            for (w = 0; w < 64; w = w + 1) prog[w] = 32'h0000_0013; // nop (addi x0,x0,0)

            // 0x00: lui  t0(x5), 0x18          -> x5 = 0x18000 (mstatus.XS = 3)
            prog[0]  = 32'h0001_82B7;
            // 0x04: csrrs x0, mstatus(0x300), x5
            prog[1]  = 32'h3002_A073;
            // 0x08: fence.i
            prog[2]  = 32'h0000_100F;
            // 0x0C: Gemmini FLUSH (funct7=7, rs1=x0, rs2=x0)
            prog[3]  = rocc_custom3(7'd7, 5'd0, 5'd0);
            // 0x10: CONFIG_EX: rs1 = (a_stride=1 << 16) | (WS=1 << 2) = 0x0001_0004
            //       lui  x6, 0x10; addi x6, x6, 4
            prog[4]  = 32'h0001_0337;
            prog[5]  = 32'h0043_0313;
            // 0x18: addi x7, x0, 1; slli x7, x7, 48 -> c_stride=1 in rs2[63:48]
            prog[6]  = 32'h0010_0393;
            prog[7]  = 32'h0303_9393;
            // 0x20: Gemmini CONFIG_EX (funct7=0, rs1=x6, rs2=x7)
            prog[8]  = rocc_custom3(7'd0, 5'd7, 5'd6);
            // 0x24: CONFIG_LOAD: rs1 = (block_stride=8 << 16) | (pixel_repeats=1 << 8) | 1 = 0x0008_0101
            //       lui  x6, 0x80; addi x6, x6, 0x101
            prog[9]  = 32'h0008_0337;
            prog[10] = 32'h1013_0313;
            // 0x2C: addi x7, x0, 8         -> memory stride = 8 bytes (8x INT8 cols)
            prog[11] = 32'h0080_0393;
            // 0x30: Gemmini CONFIG_LOAD (funct7=0, rs1=x6, rs2=x7)
            prog[12] = rocc_custom3(7'd0, 5'd7, 5'd6);
            // 0x34: auipc x8(s0), 0        -> x8 = 0x8000_0034
            prog[13] = 32'h0000_0417;
            // 0x38: addi x8(s0), x8, 0x1CC -> x8 = 0x8000_0200 (Matrix A base)
            prog[14] = 32'h1CC4_0413;
            // 0x3C: addi x9(s1), x8, 0x40  -> x9 = 0x8000_0240 (Matrix B base)
            prog[15] = 32'h0404_0493;
            // 0x40: Build x10(a0) = (8<<48) | (8<<32) | 0  (8x8 tile @ sp_addr 0)
            prog[16] = 32'h0080_0513; // addi x10, x0, 8
            prog[17] = 32'h0305_1593; // slli x11, x10, 48
            prog[18] = 32'h0205_1513; // slli x10, x10, 32
            prog[19] = 32'h00B5_6533; // or   x10, x10, x11
            // 0x50: addi x12(a2), x10, 8   -> (8<<48)|(8<<32)|8 (sp_addr 8)
            prog[20] = 32'h0085_0613;
            // 0x54: Build x13(a3) = (8<<48) | (8<<32) | 0x8000_0000 (acc_addr 0)
            prog[21] = 32'h0010_0713; // addi x14, x0, 1
            prog[22] = 32'h01F7_1713; // slli x14, x14, 31
            prog[23] = 32'h00E5_66B3; // or   x13, x10, x14
            // 0x60: Build x15(a5) = (8<<48) | (8<<32) | 0xFFFF_FFFF (garbage D addr)
            prog[24] = 32'hFFF0_0813; // addi x16, x0, -1
            prog[25] = 32'h0208_5813; // srli x16, x16, 32
            prog[26] = 32'h0105_67B3; // or   x15, x10, x16
            // 0x6C: Initialize scalar accumulators x17, x18 cleanly
            prog[27] = 32'h0010_0893; // addi x17, x0, 1
            prog[28] = 32'h0550_0913; // addi x18, x0, 0x55
            // 0x74: Gemmini MVIN A (funct7=2, rs1=x8=0x80000200, rs2=x10=sp0)
            prog[29] = rocc_custom3(7'd2, 5'd10, 5'd8);
            // 0x78: Gemmini MVIN B (funct7=2, rs1=x9=0x80000240, rs2=x12=sp8)
            prog[30] = rocc_custom3(7'd2, 5'd12, 5'd9);
            // --- Continuous 8x8 INT8 GEMM + Scalar Stress Loop @ 0x8000_007C (prog[31]) ---
            // 0x7C: Gemmini PRELOAD B -> C (funct7=6, rs1=x12=sp8, rs2=x13=acc0)
            prog[31] = rocc_custom3(7'd6, 5'd13, 5'd12);
            // 0x80: Gemmini COMPUTE_AND_FLIP A (funct7=4, rs1=x10=sp0, rs2=x15=garbage)
            prog[32] = rocc_custom3(7'd4, 5'd15, 5'd10);
            // 0x84: Gemmini COMPUTE_AND_STAY A (funct7=5, rs1=x10=sp0, rs2=x15=garbage)
            prog[33] = rocc_custom3(7'd5, 5'd15, 5'd10);
            // 0x88: Scalar ALU + D$ store/load activity (exercises Rocket pipeline & D$)
            prog[34] = 32'h0078_8893; // addi x17, x17, 7
            prog[35] = 32'h0119_4933; // xor  x18, x18, x17
            prog[36] = 32'h1124_3023; // sd   x18, 0x100(x8) -> 0x8000_0300
            prog[37] = 32'h1004_3983; // ld   x19, 0x100(x8)
            // 0x98: jal  x0, -28 (loop back to 0x7C = prog[31])
            prog[38] = 32'hFE5F_F06F;

            // Write packed 64-bit instruction words into System SRAM @ 0x8000_0000
            for (w = 0; w < 32; w = w + 1) begin
                write_sys_sram64(w, {prog[2*w+1], prog[2*w]});
            end

            // Populate 8x8 INT8 Matrix A (@ 0x8000_0200, word 64..71) & Matrix B (@ 0x8000_0240, word 72..79)
            for (w = 0; w < 8; w = w + 1) begin
                write_sys_sram64(64 + w, 64'h07F5_0B3D_C219_5E83 ^ ({8{w[7:0]}}));
                write_sys_sram64(72 + w, 64'hA35C_1F71_4E29_D60B ^ ({8{~w[7:0]}}));
            end
        end
    endtask

    // ------------------------------------------------------------------------
    // Verification Scoreboard & Main Test Sequence
    // ------------------------------------------------------------------------
    integer errors = 0;
    integer cyc;
    integer soc_td_hits = 0;
    integer gemmini_td_hits = 0;
    integer sens_clk_edges = 0;
    integer cal_events_seen = 0;
    reg [7:0] ff_idle_min = 8'hFF;
    reg [7:0] ff_peak_max = 8'h00;
    reg [7:0] last_sens_data = 8'd0;
    reg       prev_sens_clk = 1'b0;

    // Continuous monitor of microarchitectural TD hits, ff_code, and telemetry
    always @(posedge clk_100m) begin
        if (rst_n) begin
            if (|dut.soc_td_edge)          soc_td_hits     = soc_td_hits + 1;
            if (|dut.soc_td_edge[39:0])    gemmini_td_hits = gemmini_td_hits + 1;
            if (cal_trig_out)              cal_events_seen = cal_events_seen + 1;
            if (sens_clk_out && !prev_sens_clk) begin
                sens_clk_edges = sens_clk_edges + 1;
                last_sens_data = sens_data_out;
            end
            prev_sens_clk <= sens_clk_out;
        end
    end

    logic [23:0] rd_val, rd_status, rd_pred, rd_qlo, rd_qhi, rd_fifo;
    integer i, pop_ok;
    string vcd_path;

    initial begin
        if (!$value$plusargs("VCD_OUT=%s", vcd_path))
            vcd_path = "soc_activity.vcd";

        // Hold reset for 20 cycles
        rst_n = 1'b0;
        repeat (20) @(posedge clk_100m);
        rst_n = 1'b1;

        // Initialize all 15 TSMC 28nm hard SRAM macros right after reset release
        // (while Rocket executes BootROM @ 0x10000..0x100b8 before jumping to 0x8000_0000!)
        repeat (10) @(posedge clk_100m);
        init_all_srams();

        // Allow BootROM -> CustomBootPin -> 0x8000_0000 boot + real Rocket/Gemmini execution
        repeat (800) @(posedge clk_100m);
        $display("[TEST 1] Post-boot Rocket+Gemmini TD hits: soc=%0d gemmini=%0d soc_busy=%0b",
                 soc_td_hits, gemmini_td_hits, soc_busy_out);
        if (soc_td_hits < 20 || gemmini_td_hits < 10) begin
            $display("ERROR: Expected real Rocket (%0d) & Gemmini (%0d) microarchitectural TD activity!",
                     soc_td_hits, gemmini_td_hits);
            errors = errors + 1;
        end

        // --------------------------------------------------------------------
        // TEST 2: SPI Mode-0 Register Programming (xPP weights + APE Q2.14 IIR)
        // --------------------------------------------------------------------
        spi_read(7'h00, rd_val);
        $display("[TEST 2] SPI CTRL_REG read = 0x%06x (CHIP_ID=0x%02x)", rd_val, rd_val[23:16]);
        if (rd_val[23:16] !== 8'h5A) begin
            $display("ERROR: CHIP_ID mismatch: expected 0x5A, got 0x%02x", rd_val[23:16]);
            errors = errors + 1;
        end

        // Program xPP bias = 410 (0.100 A in Q4.12)
        spi_write(7'h02, 24'd410);
        spi_read(7'h02, rd_val);
        if (rd_val[15:0] !== 16'd410) begin
            $display("ERROR: XPP_BIAS readback mismatch: got %0d", rd_val[15:0]);
            errors = errors + 1;
        end

        // Program xPP weights:
        //   - Stressor bank TDs [70..77]: 415 LSB (~101.3 mA/bank -> 8 banks = +0.81 A!)
        //   - Gemmini/Rocket TDs [0..69]: 24 LSB (~5.9 mA/TD)
        for (i = 0; i < 70; i = i + 1) begin
            spi_write(7'h10 + i[6:0], 24'd24);
        end
        for (i = 70; i < 78; i = i + 1) begin
            spi_write(7'h10 + i[6:0], 24'd415);
        end
        spi_read(7'h10 + 7'd77, rd_val);
        if (rd_val[15:0] !== 16'd415) begin
            $display("ERROR: XPP_WEIGHT[77] readback mismatch: got %0d", rd_val[15:0]);
            errors = errors + 1;
        end

        // Program APE 2nd-order PDN IIR filter (Q2.14, scale=16384):
        //   Clean fast-tracking low-pass matching Shan PDN pole:
        //   b0=4096 (0.25), b1=0, b2=0, a1=-12288 (-0.75 -> y[n]=0.25*x[n]+0.75*y[n-1]), a2=0
        spi_write(7'h03, 24'sd4096);
        spi_write(7'h04, 24'sd0);
        spi_write(7'h05, 24'sd0);
        spi_write(7'h06, 24'h3D000); // -12288 in 18-bit two's complement = 18'h3D000
        spi_write(7'h07, 24'sd0);
        spi_write(7'h0D, 24'd232);   // FF_GAIN: 255 / 1.10 A
        // Commit APE coefficients + clear FIFO + enable sensor + arm stressor
        spi_write(7'h00, 24'h00_0039); // sens_en=1, stress_arm=1, fifo_clear=1, ape_coeff_commit=1

        // Configure stressor: amp=7 (all 8 banks), dur=120 cycles (1.2 us), ramp=1 cycle/bank (~70ns)
        spi_write(7'h01, {5'd0, 4'd1, 12'd120, 3'd7});

        // Wait 100 cycles for slow EMA baseline to settle cleanly to idle
        repeat (100) @(posedge clk_100m);
        ff_idle_min = ff_code;
        $display("[TEST 2] SPI programming OK! Idle baseline ff_code=%0d (i_load_q12=%0d)",
                 ff_code, dut.i_load_q12);

        // --------------------------------------------------------------------
        // TEST 3 & VCD DUMP: Gemmini + 8-Bank Stressor Step (0.10 A -> 0.91 A)
        // --------------------------------------------------------------------
        $dumpfile(vcd_path);
        $dumpvars(0, dut);
        $dumpon;

        // 50 cycles pre-trigger idle + live Rocket/Gemmini background
        repeat (50) @(posedge clk_100m);

        // Trigger 8-bank stressor via external STRESS_TRIG_IN pin
        stress_trig_in = 1'b1;
        repeat (4) @(posedge clk_100m);
        stress_trig_in = 1'b0;

        // Track peak ff_code and stream realistic 2-GS/s voltage sensor codes during transient
        for (cyc = 0; cyc < 160; cyc = cyc + 1) begin
            if (cyc >= 10 && cyc < 35)
                sens_code = 8'd174; // ~5 mV proactive droop (< 1 LSB @ 6 mV/LSB!)
            else
                sens_code = 8'd175; // 0.90 V nominal
            @(posedge clk_100m);
            if (ff_code > ff_peak_max) ff_peak_max = ff_code;
        end

        // Wait 60 cycles post-burst ramp-down
        repeat (60) @(posedge clk_100m);
        $dumpoff;

        $display("[TEST 3] Proactive FF step response: idle ff_code=%0d -> peak ff_code=%0d -> settle ff_code=%0d (gemmini_td_hits=%0d)",
                 ff_idle_min, ff_peak_max, ff_code, gemmini_td_hits);
        if (ff_peak_max < 8'd180) begin
            $display("ERROR: Expected peak ff_code >= 180 during 8-bank 0.91A step, got %0d", ff_peak_max);
            errors = errors + 1;
        end
        if (ff_peak_max <= ff_idle_min + 8'd100) begin
            $display("ERROR: Insufficient dynamic range between idle (%0d) and peak (%0d)", ff_idle_min, ff_peak_max);
            errors = errors + 1;
        end

        // --------------------------------------------------------------------
        // TEST 4: APE Event-Driven Calibration FSM (ov_flag / uv_flag / fast_slope)
        // --------------------------------------------------------------------
        // Trigger stressor via SPI SW trigger (bit 2 of CTRL_REG) + inject uv_flag & fast_slope=1 (Rc_up = 2'b10)
        spi_write(7'h01, {5'd0, 4'd0, 12'd40, 3'd7}); // fast 40-cycle burst
        spi_write(7'h00, 24'h00_008D); // sens_en=1, sw_trig=1, stress_arm=1, cal_sticky_clr=1
        repeat (15) @(posedge clk_100m);
        uv_flag    = 1'b1;
        fast_slope = 1'b1; // Fast undershoot -> Rc_up (2'b10)
        repeat (6) @(posedge clk_100m);
        uv_flag    = 1'b0;
        fast_slope = 1'b0;
        repeat (20) @(posedge clk_100m);

        spi_read(7'h08, rd_status);
        spi_read(7'h0A, rd_qlo);
        spi_read(7'h0B, rd_qhi);
        $display("[TEST 4a] APE Rc_up test: status=0x%06x cal_mode=%02b sticky=%0b q_integ=%0d",
                 rd_status, rd_status[17:16], rd_status[18], {rd_qhi[7:0], rd_qlo});
        if (rd_status[18] !== 1'b1 || rd_status[17:16] !== 2'b10 || {rd_qhi[7:0], rd_qlo} == 32'd0) begin
            $display("ERROR: APE Rc_up calibration classification failed!");
            errors = errors + 1;
        end

        // Wait cooldown (130 cycles) then test Co_up (ov_flag=1, fast_slope=0 -> 2'b00)
        repeat (140) @(posedge clk_100m);
        spi_write(7'h00, 24'h00_008D); // sw_trig + clear sticky
        repeat (15) @(posedge clk_100m);
        ov_flag    = 1'b1;
        fast_slope = 1'b0; // Slow overshoot -> Co_up (2'b00)
        repeat (6) @(posedge clk_100m);
        ov_flag    = 1'b0;
        repeat (20) @(posedge clk_100m);

        spi_read(7'h08, rd_status);
        $display("[TEST 4b] APE Co_up test: status=0x%06x cal_mode=%02b sticky=%0b total_cal_events=%0d",
                 rd_status, rd_status[17:16], rd_status[18], cal_events_seen);
        if (rd_status[18] !== 1'b1 || rd_status[17:16] !== 2'b00) begin
            $display("ERROR: APE Co_up calibration classification failed!");
            errors = errors + 1;
        end

        // --------------------------------------------------------------------
        // TEST 5: Sensor FIFO SPI Readout & Source-Sync Telemetry Verification
        // --------------------------------------------------------------------
        pop_ok = 0;
        for (i = 0; i < 8; i = i + 1) begin
            spi_read(7'h0C, rd_fifo);
            if (rd_fifo[16] && (rd_fifo[7:0] == 8'd174 || rd_fifo[7:0] == 8'd175)) begin
                pop_ok = pop_ok + 1;
            end
        end
        $display("[TEST 5] Sensor FIFO pop_ok=%0d/8 last_fifo=0x%06x sens_clk_edges=%0d last_sens_data=%0d",
                 pop_ok, rd_fifo, sens_clk_edges, last_sens_data);
        if (pop_ok < 8 || sens_clk_edges < 50) begin
            $display("ERROR: Sensor FIFO / source-sync telemetry check failed!");
            errors = errors + 1;
        end

        // Verify direct IVR passthrough & telemetry outputs
        if (ivr_en !== 1'b1 || ivr_ff_en !== 1'b1 || pgood_out !== 1'b1) begin
            $display("ERROR: IVR control/pgood passthrough mismatch!");
            errors = errors + 1;
        end

        if (errors == 0) begin
            $display("============================================================");
            $display("SHAN_SOC_XCELIUM_PASS errors=0 soc_td=%0d gemmini_td=%0d ff_idle=%0d ff_peak=%0d cal_events=%0d",
                     soc_td_hits, gemmini_td_hits, ff_idle_min, ff_peak_max, cal_events_seen);
            $display("============================================================");
        end else begin
            $display("SHAN_SOC_XCELIUM_FAIL errors=%0d", errors);
            $fatal(1, "Verification failed");
        end
        $finish;
    end
endmodule
