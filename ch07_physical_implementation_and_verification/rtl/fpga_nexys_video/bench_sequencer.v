// ============================================================================
// Module: bench_sequencer.v
// Target: Digilent Nexys Video (Artix-7 XC7A200T) FPGA Bench Controller
// Purpose:
//   Hardware-timed silicon bench sequencer executing:
//     1. Single-shot synchronized load-step capture aligned to 10-MHz IVR phase
//     2. Automated A/B proactive feedforward droop comparison (FF_EN=0 -> Bank A,
//        settle, FF_EN=1 -> Bank B) with oscilloscope SMA trigger sync (J5)
// ============================================================================
`timescale 1ns / 1ps

module bench_sequencer #(
    parameter integer SETTLE_CYCLES = 200  // Cycles to settle between A/B phases (override for HW)
)(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clk_10m_rise,       // 10-MHz switching cycle phase alignment strobe
    // Commands from uart_host_bridge
    input  wire        start_single,
    input  wire        start_ab,
    input  wire        reg_ff_en,          // User-configured FF_EN register
    input  wire        ext_load_en,        // Also fire onboard GaN LOAD_STEP_TRIG
    input  wire [15:0] step_width_cycles,  // Trigger pulse width in 10-ns cycles
    input  wire [11:0] pre_trig_samples,
    input  wire [11:0] total_samples,      // Full count (single) or half count (A/B)
    // Status to uart_host_bridge
    output reg         seq_busy,
    output reg         seq_done,
    output reg  [2:0]  ab_state_dbg,
    output reg  [11:0] trig_addr_a,
    output reg  [11:0] trig_addr_b,
    // Interface to sensor_bram_capture
    output reg         cap_arm,
    output reg         cap_bank_mode,
    output reg         cap_bank_sel,
    output reg  [11:0] cap_pre_trig,
    output reg  [11:0] cap_total,
    output reg         cap_trig,
    input  wire        cap_done,
    input  wire [11:0] cap_trig_addr,
    // Driven hardware outputs to DUT & Board
    output wire        dut_ff_en,
    output reg         stress_trig_out,
    output reg         load_step_trig_out,
    output reg         trig_out_sync
);

    localparam [3:0] SQ_IDLE       = 4'd0;
    localparam [3:0] SQ_ARM        = 4'd1;
    localparam [3:0] SQ_PREFILL    = 4'd2;
    localparam [3:0] SQ_WAIT_10M   = 4'd3;
    localparam [3:0] SQ_PULSE      = 4'd4;
    localparam [3:0] SQ_WAIT_CAP   = 4'd5;
    localparam [3:0] SQ_AB_SETTLE  = 4'd6;

    reg [3:0]  state;
    reg        ab_active;
    reg        ab_phase_b;      // 0 = Phase A (FF_EN=0), 1 = Phase B (FF_EN=1)
    reg        ff_override_en;
    reg        ff_override_val;
    reg [15:0] timer_cnt;
    reg [15:0] latched_width;
    reg [11:0] latched_pre;
    reg [11:0] latched_total;

    assign dut_ff_en = ff_override_en ? ff_override_val : reg_ff_en;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state              <= SQ_IDLE;
            ab_active          <= 1'b0;
            ab_phase_b         <= 1'b0;
            ff_override_en     <= 1'b0;
            ff_override_val    <= 1'b0;
            timer_cnt          <= 16'd0;
            latched_width      <= 16'd16;
            latched_pre        <= 12'd16;
            latched_total      <= 12'd128;
            seq_busy           <= 1'b0;
            seq_done           <= 1'b0;
            ab_state_dbg       <= 3'd0;
            trig_addr_a        <= 12'd0;
            trig_addr_b        <= 12'd0;
            cap_arm            <= 1'b0;
            cap_bank_mode      <= 1'b0;
            cap_bank_sel       <= 1'b0;
            cap_pre_trig       <= 12'd16;
            cap_total          <= 12'd128;
            cap_trig           <= 1'b0;
            stress_trig_out    <= 1'b0;
            load_step_trig_out <= 1'b0;
            trig_out_sync      <= 1'b0;
        end else begin
            cap_arm  <= 1'b0;
            cap_trig <= 1'b0;
            seq_done <= 1'b0;

            case (state)
                SQ_IDLE: begin
                    seq_busy           <= 1'b0;
                    ff_override_en     <= 1'b0;
                    stress_trig_out    <= 1'b0;
                    load_step_trig_out <= 1'b0;
                    trig_out_sync      <= 1'b0;
                    ab_state_dbg       <= 3'd0;
                    if (start_single || start_ab) begin
                        seq_busy      <= 1'b1;
                        ab_active     <= start_ab;
                        ab_phase_b    <= 1'b0;
                        latched_width <= (step_width_cycles == 16'd0) ? 16'd8 : step_width_cycles;
                        latched_pre   <= pre_trig_samples;
                        latched_total <= total_samples;
                        if (start_ab) begin
                            ff_override_en  <= 1'b1;
                            ff_override_val <= 1'b0; // Phase A: Proactive FF OFF
                            ab_state_dbg    <= 3'd1;
                            timer_cnt       <= SETTLE_CYCLES[15:0];
                            state           <= SQ_AB_SETTLE;
                        end else begin
                            ff_override_en <= 1'b0;
                            state          <= SQ_ARM;
                        end
                    end
                end

                SQ_AB_SETTLE: begin
                    if (timer_cnt == 16'd0) begin
                        state <= SQ_ARM;
                    end else begin
                        timer_cnt <= timer_cnt - 16'd1;
                    end
                end

                SQ_ARM: begin
                    cap_arm       <= 1'b1;
                    cap_bank_mode <= ab_active;
                    cap_bank_sel  <= ab_phase_b;
                    cap_pre_trig  <= latched_pre;
                    cap_total     <= latched_total;
                    // Allow pre-trigger ring to fill before triggering (2x pre_trig + CDC margin)
                    timer_cnt     <= {3'd0, latched_pre, 1'b0} + 16'd24;
                    ab_state_dbg  <= ab_active ? (ab_phase_b ? 3'd4 : 3'd2) : 3'd1;
                    state         <= SQ_PREFILL;
                end

                SQ_PREFILL: begin
                    if (timer_cnt == 16'd0) begin
                        state <= SQ_WAIT_10M;
                    end else begin
                        timer_cnt <= timer_cnt - 16'd1;
                    end
                end

                SQ_WAIT_10M: begin
                    if (clk_10m_rise) begin
                        cap_trig           <= 1'b1;
                        stress_trig_out    <= 1'b1;
                        load_step_trig_out <= ext_load_en;
                        trig_out_sync      <= 1'b1;
                        timer_cnt          <= latched_width;
                        state              <= SQ_PULSE;
                    end
                end

                SQ_PULSE: begin
                    if (timer_cnt <= 16'd1) begin
                        stress_trig_out    <= 1'b0;
                        load_step_trig_out <= 1'b0;
                        trig_out_sync      <= 1'b0;
                        state              <= SQ_WAIT_CAP;
                    end else begin
                        timer_cnt <= timer_cnt - 16'd1;
                    end
                end

                SQ_WAIT_CAP: begin
                    if (cap_done) begin
                        if (!ab_active) begin
                            trig_addr_a <= cap_trig_addr;
                            seq_busy    <= 1'b0;
                            seq_done    <= 1'b1;
                            state       <= SQ_IDLE;
                        end else if (!ab_phase_b) begin
                            // Phase A complete -> switch to Phase B (FF_EN = 1) and settle!
                            trig_addr_a     <= cap_trig_addr;
                            ab_phase_b      <= 1'b1;
                            ff_override_en  <= 1'b1;
                            ff_override_val <= 1'b1;
                            ab_state_dbg    <= 3'd3;
                            timer_cnt       <= SETTLE_CYCLES[15:0];
                            state           <= SQ_AB_SETTLE;
                        end else begin
                            // Phase B complete -> restore FF_EN and finish!
                            trig_addr_b    <= cap_trig_addr;
                            ff_override_en <= 1'b0;
                            seq_busy       <= 1'b0;
                            seq_done       <= 1'b1;
                            ab_state_dbg   <= 3'd5;
                            state          <= SQ_IDLE;
                        end
                    end
                end

                default: state <= SQ_IDLE;
            endcase
        end
    end

endmodule
