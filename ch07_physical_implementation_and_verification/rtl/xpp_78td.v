// ============================================================================
// Synthesizable Single-Cycle xPU Power Predictor (xPP) -- 78 Sparse TDs
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
// Architecture:
//   - Accepts 78 selected 1-bit microarchitectural Transition Detectors
//     `td_sel[77:0]` tapped across Rocket, 8x8 INT8 Gemmini, and stressor banks.
//   - Zero hardware multipliers: each 1-bit TD gates a signed Q4.12 weight
//     (1 LSB = 1/4096 A = 0.244 mA) into a balanced combinational adder tree.
//   - Single-cycle registered output `i_core_pred_q12` clamped to [0, 15.999 A],
//     signed off cleanly at 200 MHz (5.0 ns) in TSMC 28nm HPC+.
// ============================================================================
`timescale 1ns/1ps

module xpp_78td #(
    parameter integer N_TD = 78
) (
    input  wire                      clk,
    input  wire                      rst_n,
    input  wire [N_TD-1:0]           td_sel,
    input  wire signed [15:0]        bias_q12,
    input  wire [16*N_TD-1:0]        weights_flat_q12,
    output reg  [15:0]               i_core_pred_q12
);
    // Balanced 2-stage combinational reduction (4 groups of ~20 weights + bias)
    // to give Design Compiler clean balanced adder-tree structure for 200 MHz.
    integer i;
    reg signed [23:0] grp0, grp1, grp2, grp3;
    reg signed [15:0] w_i;
    wire signed [23:0] sum_comb;

    always @(*) begin
        grp0 = {{8{bias_q12[15]}}, bias_q12};
        for (i = 0; i < 20; i = i + 1) begin
            w_i = weights_flat_q12[i*16 +: 16];
            if (td_sel[i]) grp0 = grp0 + {{8{w_i[15]}}, w_i};
        end

        grp1 = 24'sd0;
        for (i = 20; i < 40; i = i + 1) begin
            w_i = weights_flat_q12[i*16 +: 16];
            if (td_sel[i]) grp1 = grp1 + {{8{w_i[15]}}, w_i};
        end

        grp2 = 24'sd0;
        for (i = 40; i < 60; i = i + 1) begin
            w_i = weights_flat_q12[i*16 +: 16];
            if (td_sel[i]) grp2 = grp2 + {{8{w_i[15]}}, w_i};
        end

        grp3 = 24'sd0;
        for (i = 60; i < N_TD; i = i + 1) begin
            w_i = weights_flat_q12[i*16 +: 16];
            if (td_sel[i]) grp3 = grp3 + {{8{w_i[15]}}, w_i};
        end
    end

    assign sum_comb = (grp0 + grp1) + (grp2 + grp3);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            i_core_pred_q12 <= 16'd0;
        end else begin
            if (sum_comb < 24'sd0)
                i_core_pred_q12 <= 16'd0;
            else if (sum_comb > 24'sd65535)
                i_core_pred_q12 <= 16'hFFFF;
            else
                i_core_pred_q12 <= sum_comb[15:0];
        end
    end
endmodule
