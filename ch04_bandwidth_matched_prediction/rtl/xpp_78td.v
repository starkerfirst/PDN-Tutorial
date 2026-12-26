// ============================================================================
// Synthesizable Single-Cycle xPU Power Predictor (xPP) — 78 Sparse TDs
// Mirrors VLSI_Shan Fig. 3 (bottom-middle "xPP Hardware"):
//   - Takes 78 selected 1-bit RTL Transition Detectors `td_sel[77:0]`
//   - ZERO multipliers! Because each TD is 1-bit binary {0, 1}, w_i * x_i is
//     just a 12-bit AND/MUX! A balanced combinational adder tree computes
//     cycle-accurate I_Core[k+1] in a SINGLE CPU clock cycle!
//   - Signed 12-bit Q4.8 fixed-point weights (1 LSB = 1/256 A = 3.906 mA)
// ============================================================================
`timescale 1ns/1ps

module xpp_78td #(
    parameter integer N_TD = 78
) (
    input  wire                   clk,
    input  wire                   rst_n,
    input  wire [N_TD-1:0]        td_sel,
    input  wire signed [15:0]     bias_q12,             // DC leakage/static baseline (Q4.12 A)
    input  wire signed [16*N_TD-1:0] weights_flat_q12,  // 78 packed signed Q4.12 weights
    output reg  [15:0]            i_core_pred_q12       // Predicted I_Core[k+1] (unsigned Q4.12 A)
);
    integer i;
    reg signed [23:0] sum_comb;
    reg signed [15:0] w_i;

    always @(*) begin
        sum_comb = {{8{bias_q12[15]}}, bias_q12};
        for (i = 0; i < N_TD; i = i + 1) begin
            w_i = weights_flat_q12[i*16 +: 16];
            if (td_sel[i]) begin
                sum_comb = sum_comb + {{8{w_i[15]}}, w_i};
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            i_core_pred_q12 <= 16'd0;
        end else begin
            // Clamp negative spikes to 0 A
            if (sum_comb < 24'sd0)
                i_core_pred_q12 <= 16'd0;
            else if (sum_comb > 24'sd65535)
                i_core_pred_q12 <= 16'hFFFF;
            else
                i_core_pred_q12 <= sum_comb[15:0];
        end
    end
endmodule
