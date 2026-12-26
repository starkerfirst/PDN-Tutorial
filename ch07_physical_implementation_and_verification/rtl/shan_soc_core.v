// ============================================================================
// Top-Level Integrated Digital SoC Core (`shan_soc_core`)
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
// Integrates:
//   1. Real Chipyard AI SoC (`DigitalTop` elaborated from `ShanAISoCConfig`):
//        - 1x RV64IMAC Rocket core (4 KiB I$ + 4 KiB D$, hard TSMC 28nm SRAMs)
//        - 1x 8x8 INT8 Weight-Stationary Gemmini systolic array
//          (32 KiB 4-bank SP scratchpad + 16 KiB 2-bank DP accumulator)
//        - 32 KiB MBUS System SRAM (0x8000_0000), BootROM, CLINT, PLIC,
//          JTAG Debug Transport Module, UART
//   2. 78 real synthesizable microarchitectural Transition Detectors (`td_sel[77:0]`):
//        - [23: 0] Gemmini 8x8 systolic mesh & ExecuteController (24 TDs)
//        - [39:24] Gemmini scratchpad banks, DMA & reservation station (16 TDs)
//        - [59:40] Rocket RV64 pipeline, L1 I$/D$, RoCC interface (20 TDs)
//        - [69:60] System SRAM, TileLink bus, BootROM, UART, Debug (10 TDs)
//        - [77:70] 8-bank Programmable di/dt Load Stressor (8 TDs)
//   3. Single-Cycle 78-TD xPU Power Predictor (`xpp_78td`)
//   4. 2nd-Order Q2.14 Adaptive PDN Emulator + Event Calibration FSM (`ape_iir_cal`)
//   5. SPI Mode-0 Debug & Configuration Host (`spi_debug_host`)
//   6. 8-Bank Edge-Shaped Programmable Load Stressor (`programmable_load_stressor`)
//   7. 2-GS/s Ring-Oscillator TDC Sensor FIFO & Source-Sync Bridge (`sens_telemetry_bridge`)
//
// Exact port interface locked to INTERFACE_CONTRACT.md Sections 2 & 3.
// ============================================================================
`timescale 1ns/1ps

module shan_soc_core (
    // Clocks & Active-Low Reset (East/North IO Pads)
    input  wire        clk_100m_in,      // 100 MHz nominal SoC/xPP/APE clk (STA @ 200 MHz)
    input  wire        clk_10m_in,       // 10 MHz IVR switching clock (1:10 locked)
    input  wire        rst_n,            // Active-low async reset

    // External Control & Status IO Pads (East/North)
    input  wire        ivr_en_in,        // IVR enable pad
    input  wire        ff_en_in,         // Proactive feedforward enable pad (A/B test)
    input  wire        ape_cal_en_in,    // APE calibration enable pad
    output wire        pgood_out,        // Buffered power-good status pad
    input  wire        stress_trig_in,   // Cycle-accurate external stressor trigger

    // SPI Mode-0 Debug Host Interface (North IO Pads)
    input  wire        spi_sclk,
    input  wire        spi_cs_n,
    input  wire        spi_mosi,
    output wire        spi_miso,

    // Chipyard JTAG & UART Interface (North IO Pads)
    input  wire        jtag_tck,
    input  wire        jtag_tms,
    input  wire        jtag_tdi,
    output wire        jtag_tdo,
    output wire        uart_tx,
    input  wire        uart_rx,

    // High-Speed Telemetry & Status Outputs (West IO Pads)
    output wire [7:0]  sens_data_out,    // Source-sync voltage sensor / ff_code bus
    output wire        sens_clk_out,     // Source-sync telemetry clock (f_clk / 2)
    output wire        cal_trig_out,     // APE calibration event trigger pulse
    output wire        pwm_mon_out,      // Buffered 10 MHz PWM digital monitor
    output wire        soc_busy_out,     // Gemmini / Rocket / Stressor active marker

    // Custom IVR Macro (`shan_ivr_macro`) 0.9V Digital Interface (Contract Sec. 2)
    output wire        ivr_clk_10m,      // -> shan_ivr_macro.clk_10m
    output wire        ivr_en,           // -> shan_ivr_macro.ivr_en
    output wire        ivr_ff_en,        // -> shan_ivr_macro.ff_en
    output wire [7:0]  ff_code,          // -> shan_ivr_macro.ff_code[7:0]
    output wire        sens_en,          // -> shan_ivr_macro.sens_en
    output wire        sens_clk_ref,     // -> shan_ivr_macro.sens_clk_ref
    input  wire        ov_flag,          // <- shan_ivr_macro.ov_flag
    input  wire        uv_flag,          // <- shan_ivr_macro.uv_flag
    input  wire        fast_slope,       // <- shan_ivr_macro.fast_slope
    input  wire        pwm_mon,          // <- shan_ivr_macro.pwm_mon
    input  wire        pgood,            // <- shan_ivr_macro.pgood
    input  wire [7:0]  sens_code         // <- shan_ivr_macro.sens_code[7:0]
);
    // ------------------------------------------------------------------------
    // 1. Reset Synchronization (Active-High Reset for Chipyard DigitalTop)
    // ------------------------------------------------------------------------
    reg [2:0] rst_sync_chain;
    always @(posedge clk_100m_in or negedge rst_n) begin
        if (!rst_n) rst_sync_chain <= 3'b111;
        else        rst_sync_chain <= {rst_sync_chain[1:0], 1'b0};
    end
    wire soc_rst_hi = rst_sync_chain[2];

    // Synchronize analog comparator flags and mode inputs into clk_100m_in
    reg [1:0] ov_sync, uv_sync, fslope_sync, pgood_sync, ape_cal_sync;
    reg [7:0] sens_code_cap;
    reg       dmactive_ack_q;
    wire      soc_dmactive;

    always @(posedge clk_100m_in or negedge rst_n) begin
        if (!rst_n) begin
            ov_sync        <= 2'b00;
            uv_sync        <= 2'b00;
            fslope_sync    <= 2'b00;
            pgood_sync     <= 2'b00;
            ape_cal_sync   <= 2'b00;
            sens_code_cap  <= 8'd0;
            dmactive_ack_q <= 1'b0;
        end else begin
            ov_sync        <= {ov_sync[0],      ov_flag};
            uv_sync        <= {uv_sync[0],      uv_flag};
            fslope_sync    <= {fslope_sync[0],  fast_slope};
            pgood_sync     <= {pgood_sync[0],   pgood};
            ape_cal_sync   <= {ape_cal_sync[0], ape_cal_en_in};
            sens_code_cap  <= sens_code;
            dmactive_ack_q <= soc_dmactive;
        end
    end

    // Direct / buffered IVR control & monitor passthroughs
    assign ivr_clk_10m  = clk_10m_in;
    assign ivr_en       = ivr_en_in;
    assign ivr_ff_en    = ff_en_in;
    assign sens_clk_ref = clk_100m_in;
    assign pgood_out    = pgood;
    assign pwm_mon_out  = pwm_mon;

    // ------------------------------------------------------------------------
    // 2. Elaborated Chipyard AI SoC (`DigitalTop`: Rocket + 8x8 INT8 Gemmini)
    // ------------------------------------------------------------------------
    wire        cbus_clk_unused;
    wire        cbus_rst_out;
    wire        clock_tap_unused;
    wire [69:0] soc_td_raw;

    DigitalTop u_chipyard_soc (
        .auto_chipyard_prcictrl_domain_reset_setter_clock_in_member_allClocks_uncore_clock (clk_100m_in),
        .auto_chipyard_prcictrl_domain_reset_setter_clock_in_member_allClocks_uncore_reset (soc_rst_hi),
        .auto_cbus_fixedClockNode_anon_out_clock                                           (cbus_clk_unused),
        .auto_cbus_fixedClockNode_anon_out_reset                                           (cbus_rst_out),
        .resetctrl_hartIsInReset_0                                                         (cbus_rst_out),
        .debug_clock                                                                       (clk_100m_in),
        .debug_reset                                                                       (soc_rst_hi),
        .debug_systemjtag_jtag_TCK                                                         (jtag_tck),
        .debug_systemjtag_jtag_TMS                                                         (jtag_tms),
        .debug_systemjtag_jtag_TDI                                                         (jtag_tdi),
        .debug_systemjtag_jtag_TDO_data                                                    (jtag_tdo),
        .debug_systemjtag_reset                                                            (soc_rst_hi),
        .debug_dmactive                                                                    (soc_dmactive),
        .debug_dmactiveAck                                                                 (dmactive_ack_q),
        .custom_boot                                                                       (1'b1),
        .uart_0_txd                                                                        (uart_tx),
        .uart_0_rxd                                                                        (uart_rx),
        .clock_tap                                                                         (clock_tap_unused),
        .shan_td_raw                                                                       (soc_td_raw)
    );

    // ------------------------------------------------------------------------
    // 3. 78-TD Microarchitectural Transition Detector Array
    // ------------------------------------------------------------------------
    reg  [69:0] soc_td_d1;
    wire [7:0]  stressor_bank_td;
    wire [7:0]  stressor_bank_en_mask;
    wire        stressor_active;
    wire        stress_obs_out;
    reg         stress_obs_q;

    always @(posedge clk_100m_in or negedge rst_n) begin
        if (!rst_n) begin
            soc_td_d1    <= 70'd0;
            stress_obs_q <= 1'b0;
        end else begin
            soc_td_d1    <= soc_td_raw;
            stress_obs_q <= stress_obs_out;
        end
    end

    // Real 1-bit transition detectors across Rocket/Gemmini/SRAM/TileLink [69:0]
    // plus 8 active-bank stressor indicators [77:70]
    wire [69:0] soc_td_edge = soc_td_raw ^ soc_td_d1;
    wire [77:0] td_sel      = {stressor_bank_td, soc_td_edge};

    // Active workload marker (reset-clean Gemmini busy, stressor, or Rocket fetch/dmem/SRAM)
    wire gemmini_busy = soc_td_raw[23] | soc_td_raw[57];
    reg  soc_busy_q;
    always @(posedge clk_100m_in or negedge rst_n) begin
        if (!rst_n) soc_busy_q <= 1'b0;
        else        soc_busy_q <= gemmini_busy | stressor_active | soc_td_raw[40] | soc_td_raw[48] | soc_td_raw[60];
    end
    assign soc_busy_out = soc_busy_q;

    // ------------------------------------------------------------------------
    // 4. SPI Mode-0 Debug & Configuration Host
    // ------------------------------------------------------------------------
    wire signed [15:0]  xpp_bias_q12;
    wire [16*78-1:0]    xpp_weights_flat_q12;
    wire                ape_coeff_we;
    wire signed [17:0]  ape_b0_q14, ape_b1_q14, ape_b2_q14, ape_a1_q14, ape_a2_q14;
    wire [15:0]         ff_gain_q12;
    wire                ff_override_en;
    wire [7:0]          ff_override_val;
    wire [2:0]          stress_amp;
    wire [11:0]         stress_dur;
    wire [3:0]          stress_ramp;
    wire                stress_arm;
    wire                stress_sw_trig;
    wire                telem_sel;
    wire                fifo_clear;
    wire                fifo_pop;
    wire [15:0]         fifo_rdata;
    wire [7:0]          fifo_count;
    wire                fifo_valid;
    wire [15:0]         i_core_pred_q12;
    wire [15:0]         i_load_q12;
    wire [7:0]          ape_ff_code;
    wire                ape_cal_trig;
    wire [1:0]          ape_cal_mode;
    wire [31:0]         ape_q_integ;

    assign ff_code      = ff_override_en ? ff_override_val : ape_ff_code;
    assign cal_trig_out = ape_cal_trig;

    spi_debug_host #(.N_TD(78)) u_spi_host (
        .clk                  (clk_100m_in),
        .rst_n                (rst_n),
        .spi_sclk             (spi_sclk),
        .spi_cs_n             (spi_cs_n),
        .spi_mosi             (spi_mosi),
        .spi_miso             (spi_miso),
        .xpp_bias_q12         (xpp_bias_q12),
        .xpp_weights_flat_q12 (xpp_weights_flat_q12),
        .ape_coeff_we         (ape_coeff_we),
        .ape_b0_q14           (ape_b0_q14),
        .ape_b1_q14           (ape_b1_q14),
        .ape_b2_q14           (ape_b2_q14),
        .ape_a1_q14           (ape_a1_q14),
        .ape_a2_q14           (ape_a2_q14),
        .ff_gain_q12          (ff_gain_q12),
        .ff_override_en       (ff_override_en),
        .ff_override_val      (ff_override_val),
        .stress_amp           (stress_amp),
        .stress_dur           (stress_dur),
        .stress_ramp          (stress_ramp),
        .stress_arm           (stress_arm),
        .stress_sw_trig       (stress_sw_trig),
        .sens_en              (sens_en),
        .telem_sel            (telem_sel),
        .fifo_clear           (fifo_clear),
        .fifo_pop             (fifo_pop),
        .i_core_pred_q12      (i_core_pred_q12),
        .i_load_q12           (i_load_q12),
        .ff_code_live         (ff_code),
        .cal_trig             (ape_cal_trig),
        .cal_mode             (ape_cal_mode),
        .q_integ_out          (ape_q_integ),
        .pgood                (pgood_sync[1]),
        .stressor_active      (stressor_active),
        .stress_obs_in        (stress_obs_q),
        .soc_busy             (soc_busy_q),
        .sens_code_live       (sens_code_cap),
        .fifo_rdata           (fifo_rdata),
        .fifo_count           (fifo_count),
        .fifo_valid           (fifo_valid)
    );

    // ------------------------------------------------------------------------
    // 5. Single-Cycle 78-TD xPU Power Predictor (`xpp_78td`)
    // ------------------------------------------------------------------------
    xpp_78td #(.N_TD(78)) u_xpp (
        .clk              (clk_100m_in),
        .rst_n            (rst_n),
        .td_sel           (td_sel),
        .bias_q12         (xpp_bias_q12),
        .weights_flat_q12 (xpp_weights_flat_q12),
        .i_core_pred_q12  (i_core_pred_q12)
    );

    // ------------------------------------------------------------------------
    // 6. Adaptive PDN Emulator + Event Calibration FSM (`ape_iir_cal`)
    // ------------------------------------------------------------------------
    ape_iir_cal u_ape (
        .clk          (clk_100m_in),
        .rst_n        (rst_n),
        .ape_cal_en   (ape_cal_sync[1]),
        .i_core_q12   (i_core_pred_q12),
        .coeff_we     (ape_coeff_we),
        .b0_q14_in    (ape_b0_q14),
        .b1_q14_in    (ape_b1_q14),
        .b2_q14_in    (ape_b2_q14),
        .a1_q14_in    (ape_a1_q14),
        .a2_q14_in    (ape_a2_q14),
        .ff_gain_q12  (ff_gain_q12),
        .ov_flag      (ov_sync[1]),
        .uv_flag      (uv_sync[1]),
        .fast_slope   (fslope_sync[1]),
        .i_load_q12   (i_load_q12),
        .ff_code      (ape_ff_code),
        .cal_trig     (ape_cal_trig),
        .cal_mode     (ape_cal_mode),
        .q_integ_out  (ape_q_integ)
    );

    // ------------------------------------------------------------------------
    // 7. 8-Bank Edge-Shaped Programmable Load Stressor
    // ------------------------------------------------------------------------
    programmable_load_stressor u_stressor (
        .clk             (clk_100m_in),
        .rst_n           (rst_n),
        .stress_trig_in  (stress_trig_in),
        .stress_arm      (stress_arm),
        .stress_sw_trig  (stress_sw_trig),
        .stress_amp      (stress_amp),
        .stress_dur      (stress_dur),
        .stress_ramp     (stress_ramp),
        .stressor_active (stressor_active),
        .bank_en_mask    (stressor_bank_en_mask),
        .bank_td         (stressor_bank_td),
        .stress_obs_out  (stress_obs_out)
    );

    // ------------------------------------------------------------------------
    // 8. 2-GS/s Voltage Sensor FIFO & Source-Sync Telemetry Bridge
    // ------------------------------------------------------------------------
    sens_telemetry_bridge #(.DEPTH(64)) u_sens_bridge (
        .clk           (clk_100m_in),
        .rst_n         (rst_n),
        .sens_en       (sens_en),
        .telem_sel     (telem_sel),
        .capture_en    (stressor_active | gemmini_busy | ape_cal_trig),
        .sens_code_in  (sens_code_cap),
        .ff_code_in    (ff_code),
        .fifo_clear    (fifo_clear),
        .fifo_pop      (fifo_pop),
        .fifo_rdata    (fifo_rdata),
        .fifo_count    (fifo_count),
        .fifo_valid    (fifo_valid),
        .sens_data_out (sens_data_out),
        .sens_clk_out  (sens_clk_out)
    );
endmodule
