// ============================================================================
// Module: sensor_bram_capture.v
// Target: Digilent Nexys Video (Artix-7 XC7A200T) FPGA Bench Controller
// Purpose:
//   High-speed source-synchronous 8-bit voltage sensor capture engine
//   (SENS_DATA[7:0] clocked by SENS_CLK_OUT from DUT) writing into an inferred
//   4096 x 8-bit dual-port Block RAM ring buffer with programmable pre/post
//   trigger alignment and Bank A/B partitioning for automated A/B droop sweeps.
// ============================================================================
`timescale 1ns / 1ps

module sensor_bram_capture (
    // Read / Control Clock Domain (100-MHz FPGA system clock)
    input  wire        clk_sys,
    input  wire        rst_n,
    input  wire        arm,                // Pulse to arm capture
    input  wire        bank_mode,          // 0 = full 4096 ring; 1 = 2048-sample bank mode
    input  wire        bank_sel,           // 0 = Bank A [0..2047], 1 = Bank B [2048..4095]
    input  wire [11:0] pre_trig_samples,   // Samples to keep before trigger
    input  wire [11:0] total_samples,      // Total samples to capture (<=4096 or <=2048)
    input  wire        trig_sys,           // Trigger strobe in clk_sys domain (STRESS / CAL / LOAD)
    output reg         cap_busy,
    output reg         cap_done,
    output reg  [11:0] trig_wr_addr,       // Ring write index where trigger occurred
    // BRAM host readback port (clk_sys domain)
    input  wire [11:0] rd_addr,
    output reg  [7:0]  rd_data,
    // Source-synchronous DUT telemetry write domain (FMC-LPC 1.8V)
    input  wire        sens_clk_out,       // Source-sync telemetry strobe from DUT
    input  wire [7:0]  sens_data           // 2-GS/s TDC sensor / xPP telemetry byte
);

    // Inferred 4096 x 8-bit Xilinx Artix-7 Block RAM (1x RAMB36E1)
    (* ram_style = "block" *) reg [7:0] bram [0:4095];

    // Toggle-handshake CDC from clk_sys -> sens_clk_out
    reg        arm_tog_sys;
    reg        trig_tog_sys;
    reg        cfg_bank_mode;
    reg        cfg_bank_sel;
    reg [11:0] cfg_pre_trig;
    reg [11:0] cfg_total;

    always @(posedge clk_sys or negedge rst_n) begin
        if (!rst_n) begin
            arm_tog_sys   <= 1'b0;
            trig_tog_sys  <= 1'b0;
            cfg_bank_mode <= 1'b0;
            cfg_bank_sel  <= 1'b0;
            cfg_pre_trig  <= 12'd16;
            cfg_total     <= 12'd256;
        end else begin
            if (arm) begin
                arm_tog_sys   <= ~arm_tog_sys;
                cfg_bank_mode <= bank_mode;
                cfg_bank_sel  <= bank_sel;
                cfg_pre_trig  <= pre_trig_samples;
                cfg_total     <= total_samples;
            end
            if (trig_sys) begin
                trig_tog_sys <= ~trig_tog_sys;
            end
        end
    end

    // Synchronize toggles into sens_clk_out domain
    reg [2:0] arm_sync;
    reg [2:0] trig_sync;
    wire      arm_pulse_s  = arm_sync[2] ^ arm_sync[1];
    wire      trig_pulse_s = trig_sync[2] ^ trig_sync[1];

    // Write-domain capture FSM
    localparam [1:0] WS_IDLE = 2'd0;
    localparam [1:0] WS_PRE  = 2'd1;
    localparam [1:0] WS_POST = 2'd2;

    reg [1:0]  wstate;
    reg [11:0] wr_ptr;
    reg [11:0] pre_cnt;
    reg [11:0] post_rem;
    reg        trig_seen_early;
    reg [11:0] trig_addr_s;
    reg        done_tog_s;
    reg        busy_s;

    wire [11:0] ptr_mask = cfg_bank_mode ? 12'h7FF : 12'hFFF;
    wire [11:0] bank_off = (cfg_bank_mode && cfg_bank_sel) ? 12'h800 : 12'h000;
    wire [11:0] phys_wr  = bank_off | (wr_ptr & ptr_mask);

    always @(posedge sens_clk_out or negedge rst_n) begin
        if (!rst_n) begin
            arm_sync        <= 3'd0;
            trig_sync       <= 3'd0;
            wstate          <= WS_IDLE;
            wr_ptr          <= 12'd0;
            pre_cnt         <= 12'd0;
            post_rem        <= 12'd0;
            trig_seen_early <= 1'b0;
            trig_addr_s     <= 12'd0;
            done_tog_s      <= 1'b0;
            busy_s          <= 1'b0;
        end else begin
            arm_sync  <= {arm_sync[1:0], arm_tog_sys};
            trig_sync <= {trig_sync[1:0], trig_tog_sys};

            if (arm_pulse_s) begin
                wstate          <= WS_PRE;
                wr_ptr          <= 12'd0;
                pre_cnt         <= 12'd0;
                trig_seen_early <= 1'b0;
                busy_s          <= 1'b1;
            end else begin
                case (wstate)
                    WS_IDLE: begin
                        busy_s <= 1'b0;
                    end

                    WS_PRE: begin
                        bram[phys_wr] <= sens_data;
                        wr_ptr        <= (wr_ptr + 12'd1) & ptr_mask;
                        if (pre_cnt < cfg_pre_trig)
                            pre_cnt <= pre_cnt + 12'd1;
                        if (trig_pulse_s)
                            trig_seen_early <= 1'b1;
                        if ((trig_pulse_s || trig_seen_early) && (pre_cnt >= cfg_pre_trig)) begin
                            trig_addr_s <= phys_wr;
                            if (cfg_total > cfg_pre_trig + 12'd1) begin
                                post_rem <= cfg_total - cfg_pre_trig - 12'd1;
                                wstate   <= WS_POST;
                            end else begin
                                wstate     <= WS_IDLE;
                                busy_s     <= 1'b0;
                                done_tog_s <= ~done_tog_s;
                            end
                        end
                    end

                    WS_POST: begin
                        bram[phys_wr] <= sens_data;
                        wr_ptr        <= (wr_ptr + 12'd1) & ptr_mask;
                        if (post_rem <= 12'd1) begin
                            wstate     <= WS_IDLE;
                            busy_s     <= 1'b0;
                            done_tog_s <= ~done_tog_s;
                        end else begin
                            post_rem <= post_rem - 12'd1;
                        end
                    end

                    default: wstate <= WS_IDLE;
                endcase
            end
        end
    end

    // Synchronize completion status back into clk_sys domain + synchronous BRAM read
    reg [2:0] done_sync_sys;
    reg [1:0] busy_sync_sys;

    always @(posedge clk_sys or negedge rst_n) begin
        if (!rst_n) begin
            done_sync_sys <= 3'd0;
            busy_sync_sys <= 2'd0;
            cap_busy      <= 1'b0;
            cap_done      <= 1'b0;
            trig_wr_addr  <= 12'd0;
            rd_data       <= 8'd0;
        end else begin
            done_sync_sys <= {done_sync_sys[1:0], done_tog_s};
            busy_sync_sys <= {busy_sync_sys[0], busy_s};
            rd_data       <= bram[rd_addr];

            if (arm) begin
                cap_busy <= 1'b1;
                cap_done <= 1'b0;
            end else if (done_sync_sys[2] ^ done_sync_sys[1]) begin
                cap_busy     <= 1'b0;
                cap_done     <= 1'b1;
                trig_wr_addr <= trig_addr_s;
            end else begin
                cap_busy <= busy_sync_sys[1] | cap_busy;
            end
        end
    end

endmodule
