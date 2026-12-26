// ============================================================================
// Module: nexys_video_top.v
// Target: Digilent Nexys Video (Xilinx Artix-7 XC7A200T-1SBG484C)
// Purpose:
//   Top-level FPGA bench controller mating directly via VITA 57.1 FMC-LPC
//   (VADJ = 1.8V LVCMOS18) to the 6-layer QFN-64 28nm AI SoC + Proactive IVR
//   evaluation PCB. Integrates:
//     - Safe Nexys Video VADJ = 1.8V power-up sequencer (set_vadj=2'b01)
//     - Phase-locked 100-MHz + 10-MHz clock generator (clk_sync_gen)
//     - Binary CRC-8 USB-UART host bridge (uart_host_bridge)
//     - Dual-CS SPI master for DUT + TI DAC8562 DVFS DAC (spi_master_dual)
//     - 4096 x 8-bit source-sync sensor capture BRAM (sensor_bram_capture)
//     - Hardware single-shot & A/B droop sweep sequencer (bench_sequencer)
// ============================================================================
`timescale 1ns / 1ps

module nexys_video_top #(
    parameter integer UART_CLKS_PER_BIT = 108,  // 100 MHz / 921600 baud (override in sim)
    parameter integer SPI_HALF_DIV      = 4,    // 12.5 MHz SCLK
    parameter integer AB_SETTLE_CYCLES  = 2000, // Settling delay between A/B phases
    parameter integer VADJ_WAIT_CYCLES  = 1000  // Safe delay before enabling VADJ=1.8V
)(
    // Nexys Video Baseboard Clocks, Reset, UART, VADJ & Status LEDs
    input  wire       sysclk_100m,
    input  wire       cpu_resetn,
    input  wire       uart_tx_in,       // Host PC TX -> FPGA RX (Pin V18)
    output wire       uart_rx_out,      // FPGA TX -> Host PC RX (Pin AA19)
    output reg  [1:0] set_vadj,         // 2'b01 = 1.8 V for Banks 15/16 FMC-LPC
    output reg        vadj_en,          // VADJ regulator enable
    output wire [7:0] led,              // Onboard diagnostic LEDs

    // FMC-LPC 1.8V Interface to 6-Layer QFN-64 DUT Board (Banks 15 & 16)
    output wire       fmc_clk_100m_out,
    output wire       fmc_clk_10m_out,
    output wire       fmc_rst_n_out,
    output wire       fmc_ivr_en_out,
    output wire       fmc_ff_en_out,
    output wire       fmc_ape_cal_en_out,
    input  wire       fmc_pgood_in,
    output wire       fmc_spi_sclk,
    output wire       fmc_spi_cs_n,
    output wire       fmc_dac_cs_n,
    output wire       fmc_spi_mosi,
    input  wire       fmc_spi_miso,
    output wire       fmc_stress_trig_out,
    output wire       fmc_load_step_trig_out,
    output wire       fmc_trig_out_sync,
    input  wire [7:0] fmc_sens_data_in,
    input  wire       fmc_sens_clk_in,
    input  wire       fmc_cal_trig_in,
    input  wire       fmc_pwm_mon_in,
    input  wire       fmc_soc_busy_in
);

    // ========================================================================
    // 1. Safe VADJ = 1.8V Startup Sequencer (Per Digilent Nexys Video Manual)
    //    Pull vadj_en LOW -> drive set_vadj = 2'b01 -> wait -> pull vadj_en HIGH
    // ========================================================================
    reg [15:0] vadj_cnt;
    reg        vadj_ok;

    always @(posedge sysclk_100m or negedge cpu_resetn) begin
        if (!cpu_resetn) begin
            set_vadj <= 2'b01; // 1.8 V
            vadj_en  <= 1'b0;
            vadj_cnt <= 16'd0;
            vadj_ok  <= 1'b0;
        end else begin
            set_vadj <= 2'b01;
            if (vadj_cnt < VADJ_WAIT_CYCLES[15:0]) begin
                vadj_cnt <= vadj_cnt + 16'd1;
                vadj_en  <= 1'b0;
                vadj_ok  <= 1'b0;
            end else begin
                vadj_en <= 1'b1;
                vadj_ok <= 1'b1;
            end
        end
    end

    // Synchronize asynchronous DUT status inputs into sysclk_100m domain
    reg [1:0] pgood_sync, busy_sync, cal_sync;
    reg       cal_seen_latch;

    always @(posedge sysclk_100m or negedge cpu_resetn) begin
        if (!cpu_resetn) begin
            pgood_sync     <= 2'd0;
            busy_sync      <= 2'd0;
            cal_sync       <= 2'd0;
            cal_seen_latch <= 1'b0;
        end else begin
            pgood_sync <= {pgood_sync[0], fmc_pgood_in};
            busy_sync  <= {busy_sync[0],  fmc_soc_busy_in};
            cal_sync   <= {cal_sync[0],   fmc_cal_trig_in};
            if (cal_sync[1])
                cal_seen_latch <= 1'b1;
        end
    end

    // ========================================================================
    // 2. Internal Interconnect Wires
    // ========================================================================
    wire        clk_10m_rise;
    wire [3:0]  div_cnt;
    wire        reg_ff_en;
    wire        ext_load_en;
    wire [3:0]  phase_sel;
    wire [15:0] step_width_cycles;

    wire        spi_start, spi_target_sel, spi_busy, spi_done;
    wire [23:0] spi_tx_data, spi_rx_data;

    wire        seq_start_single, seq_start_ab, seq_busy, seq_done;
    wire [11:0] seq_pre_trig, seq_total_samples;
    wire [2:0]  ab_state_dbg;
    wire [11:0] trig_addr_a, trig_addr_b;

    wire        cap_arm, cap_bank_mode, cap_bank_sel, cap_trig;
    wire [11:0] cap_pre_trig, cap_total, cap_trig_addr;
    wire        cap_busy, cap_done;
    wire [11:0] bram_rd_addr;
    wire [7:0]  bram_rd_data;

    // ========================================================================
    // 3. Submodule Instantiations
    // ========================================================================
    clk_sync_gen u_clk_sync (
        .clk_100m_in  (sysclk_100m),
        .rst_n        (cpu_resetn),
        .phase_sel    (phase_sel),
        .clk_100m_dut (fmc_clk_100m_out),
        .clk_10m_dut  (fmc_clk_10m_out),
        .clk_10m_rise (clk_10m_rise),
        .div_cnt      (div_cnt)
    );

    uart_host_bridge #(
        .CLKS_PER_BIT (UART_CLKS_PER_BIT)
    ) u_uart_bridge (
        .clk               (sysclk_100m),
        .rst_n             (cpu_resetn),
        .uart_rx           (uart_tx_in),
        .uart_tx           (uart_rx_out),
        .dut_rst_n         (fmc_rst_n_out),
        .dut_ivr_en        (fmc_ivr_en_out),
        .reg_ff_en         (reg_ff_en),
        .dut_ape_cal_en    (fmc_ape_cal_en_out),
        .ext_load_en       (ext_load_en),
        .phase_sel         (phase_sel),
        .step_width_cycles (step_width_cycles),
        .dut_pgood         (pgood_sync[1]),
        .dut_soc_busy      (busy_sync[1]),
        .cal_seen_latch    (cal_seen_latch),
        .vadj_ok           (vadj_ok),
        .seq_busy          (seq_busy),
        .seq_done          (seq_done),
        .cap_done          (cap_done),
        .ab_state_dbg      (ab_state_dbg),
        .trig_addr_a       (trig_addr_a),
        .trig_addr_b       (trig_addr_b),
        .spi_start         (spi_start),
        .spi_target_sel    (spi_target_sel),
        .spi_tx_data       (spi_tx_data),
        .spi_rx_data       (spi_rx_data),
        .spi_done          (spi_done),
        .seq_start_single  (seq_start_single),
        .seq_start_ab      (seq_start_ab),
        .seq_pre_trig      (seq_pre_trig),
        .seq_total_samples (seq_total_samples),
        .bram_rd_addr      (bram_rd_addr),
        .bram_rd_data      (bram_rd_data)
    );

    spi_master_dual #(
        .SCLK_HALF_DIV (SPI_HALF_DIV)
    ) u_spi_dual (
        .clk        (sysclk_100m),
        .rst_n      (cpu_resetn),
        .start      (spi_start),
        .target_sel (spi_target_sel),
        .tx_data    (spi_tx_data),
        .rx_data    (spi_rx_data),
        .busy       (spi_busy),
        .done       (spi_done),
        .spi_sclk   (fmc_spi_sclk),
        .spi_cs_n   (fmc_spi_cs_n),
        .dac_cs_n   (fmc_dac_cs_n),
        .spi_mosi   (fmc_spi_mosi),
        .spi_miso   (fmc_spi_miso)
    );

    sensor_bram_capture u_bram_cap (
        .clk_sys          (sysclk_100m),
        .rst_n            (cpu_resetn),
        .arm              (cap_arm),
        .bank_mode        (cap_bank_mode),
        .bank_sel         (cap_bank_sel),
        .pre_trig_samples (cap_pre_trig),
        .total_samples    (cap_total),
        .trig_sys         (cap_trig),
        .cap_busy         (cap_busy),
        .cap_done         (cap_done),
        .trig_wr_addr     (cap_trig_addr),
        .rd_addr          (bram_rd_addr),
        .rd_data          (bram_rd_data),
        .sens_clk_out     (fmc_sens_clk_in),
        .sens_data        (fmc_sens_data_in)
    );

    bench_sequencer #(
        .SETTLE_CYCLES (AB_SETTLE_CYCLES)
    ) u_sequencer (
        .clk                (sysclk_100m),
        .rst_n              (cpu_resetn),
        .clk_10m_rise       (clk_10m_rise),
        .start_single       (seq_start_single),
        .start_ab           (seq_start_ab),
        .reg_ff_en          (reg_ff_en),
        .ext_load_en        (ext_load_en),
        .step_width_cycles  (step_width_cycles),
        .pre_trig_samples   (seq_pre_trig),
        .total_samples      (seq_total_samples),
        .seq_busy           (seq_busy),
        .seq_done           (seq_done),
        .ab_state_dbg       (ab_state_dbg),
        .trig_addr_a        (trig_addr_a),
        .trig_addr_b        (trig_addr_b),
        .cap_arm            (cap_arm),
        .cap_bank_mode      (cap_bank_mode),
        .cap_bank_sel       (cap_bank_sel),
        .cap_pre_trig       (cap_pre_trig),
        .cap_total          (cap_total),
        .cap_trig           (cap_trig),
        .cap_done           (cap_done),
        .cap_trig_addr      (cap_trig_addr),
        .dut_ff_en          (fmc_ff_en_out),
        .stress_trig_out    (fmc_stress_trig_out),
        .load_step_trig_out (fmc_load_step_trig_out),
        .trig_out_sync      (fmc_trig_out_sync)
    );

    // Diagnostic LEDs (Bank 13 LVCMOS25)
    assign led[0] = vadj_ok;
    assign led[1] = pgood_sync[1];
    assign led[2] = fmc_ivr_en_out;
    assign led[3] = fmc_ff_en_out;
    assign led[4] = fmc_ape_cal_en_out;
    assign led[5] = seq_busy | spi_busy;
    assign led[6] = cap_done;
    assign led[7] = cal_seen_latch | fmc_pwm_mon_in;

endmodule
