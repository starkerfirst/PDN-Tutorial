// ============================================================================
// Synthesizable Adaptive PDN Emulator (APE): 2nd-Order Q2.14 IIR + Event FSM
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
//   1. Real-time 2nd-order IIR PDN emulator (nominal 100 MHz, STA 200 MHz):
//        I'_Load[n] = b0*I_Core[n] + b1*I_Core[n-1] + b2*I_Core[n-2]
//                     - a1*I'_Load[n-1] - a2*I'_Load[n-2]
//      Internal state retains 8 extra fractional guard bits (Q4.20) to
//      prevent limit-cycle drift when f_pole << f_s.
//      Note: x0,x1,x2 have zero lower 8 bits, so numerator products use exact
//      17bx18b multiplies shifted left by 8 (bit-exact with full 28bx18b MAC
//      and ~35% faster for 200 MHz signoff!).
//
//   2. Event-driven Calibration FSM (gated by `ape_cal_en`):
//      Monitors analog window comparator (`ov_flag`, `uv_flag`) and fast-slope
//      classifier (`fast_slope`) from `shan_ivr_macro`, integrates transient
//      charge `q_integ_out`, and classifies mismatch mode:
//        00: Co_up   (slow + overshoot)
//        01: Co_down (slow + undershoot)
//        10: Rc_up   (fast + undershoot)
//        11: Rc_down (fast + overshoot)
// ============================================================================
`timescale 1ns/1ps

module ape_iir_cal (
    input  wire                clk,
    input  wire                rst_n,
    input  wire                ape_cal_en,
    // Input predicted core current from xPP (unsigned Q4.12 A, 1 LSB = 0.244 mA)
    input  wire [15:0]         i_core_q12,
    // Programmable signed Q2.14 IIR coefficients (reloaded atomically on coeff_we)
    input  wire                coeff_we,
    input  wire signed [17:0]  b0_q14_in,
    input  wire signed [17:0]  b1_q14_in,
    input  wire signed [17:0]  b2_q14_in,
    input  wire signed [17:0]  a1_q14_in,
    input  wire signed [17:0]  a2_q14_in,
    // Feedforward DAC gain scaling (default 232 -> 1.10 A maps to ff_code=255)
    input  wire [15:0]         ff_gain_q12,
    // Analog Window Comparator & Slope Classifier inputs from shan_ivr_macro
    input  wire                ov_flag,
    input  wire                uv_flag,
    input  wire                fast_slope,
    // Outputs to Proactive Feedforward DAC & Telemetry/Calibration Engine
    output reg  [15:0]         i_load_q12,
    output reg  [7:0]          ff_code,
    output reg                 cal_trig,
    output reg  [1:0]          cal_mode,
    output reg  [31:0]         q_integ_out
);
    // Active IIR coefficients (signed Q2.14, scale = 16384)
    reg signed [17:0] b0, b1, b2, a1, a2;

    // Delay lines: x1, x2 are unsigned Q4.12 (16b); y1, y2 are unsigned Q4.20 (24b)
    reg [15:0] x1_u16, x2_u16;
    reg [23:0] y1_u24, y2_u24;

    wire signed [16:0] x0_s = {1'b0, i_core_q12};
    wire signed [16:0] x1_s = {1'b0, x1_u16};
    wire signed [16:0] x2_s = {1'b0, x2_u16};
    wire signed [24:0] y1_s = {1'b0, y1_u24};
    wire signed [24:0] y2_s = {1'b0, y2_u24};

    // Exact bit-accurate products (numerator products scaled by 2^8 to match Q4.20)
    wire signed [34:0] px0 = x0_s * b0;
    wire signed [34:0] px1 = x1_s * b1;
    wire signed [34:0] px2 = x2_s * b2;
    wire signed [42:0] py1 = y1_s * a1;
    wire signed [42:0] py2 = y2_s * a2;

    wire signed [45:0] num_sum = ({{3{px0[34]}}, px0, 8'd0})
                               + ({{3{px1[34]}}, px1, 8'd0})
                               + ({{3{px2[34]}}, px2, 8'd0});
    wire signed [45:0] den_sum = ({{3{py1[42]}}, py1})
                               + ({{3{py2[42]}}, py2});
    wire signed [45:0] mac_full = num_sum - den_sum + 46'sd8192;

    wire signed [31:0] y0_shifted = mac_full >>> 14;
    wire [23:0] y0_clamped = (y0_shifted < 32'sd0)        ? 24'd0 :
                             (y0_shifted > 32'sd16777215) ? 24'hFFFFFF :
                                                            y0_shifted[23:0];
    wire [15:0] y0_out_q12 = y0_clamped[23:8];

    // Feedforward 8-bit unsigned code mapping from previous cycle i_load_q12
    // Registered pipeline stage breaks multiplier path from IIR MAC for 200 MHz!
    wire [31:0] ff_prod = (i_load_q12 * ff_gain_q12) + 32'd2048;
    wire [19:0] ff_scaled = ff_prod[31:12];
    wire [7:0]  ff_clamped = (ff_scaled > 20'd255) ? 8'hFF : ff_scaled[7:0];

    // Event-driven Calibration FSM
    localparam [1:0] S_IDLE     = 2'd0;
    localparam [1:0] S_TRACK    = 2'd1;
    localparam [1:0] S_COOLDOWN = 2'd2;

    reg [1:0]  fsm_state;
    reg [20:0] i_base_q17;     // Slow EMA baseline tracker (Q4.17, tau = 32 cycles = 320 ns)
    wire [15:0] i_base_q12 = i_base_q17[20:5];
    reg [31:0] q_acc;
    reg [7:0]  cooldown_cnt;
    reg [6:0]  settle_cnt;

    wire signed [21:0] base_err = {1'b0, i_core_q12, 5'd0} - {1'b0, i_base_q17};
    wire signed [21:0] base_next_s = {1'b0, i_base_q17} + (base_err >>> 5);
    wire [20:0] i_base_next = (base_next_s < 22'sd0) ? 21'd0 : base_next_s[20:0];

    wire [15:0] delta_i_abs  = (i_core_q12 >= i_base_q12) ? (i_core_q12 - i_base_q12)
                                                          : (i_base_q12 - i_core_q12);
    wire [15:0] delta_il_abs = (i_load_q12 >= i_base_q12) ? (i_load_q12 - i_base_q12)
                                                          : (i_base_q12 - i_load_q12);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            // Safe identity default until calibrated Q2.14 coefficients are loaded
            b0 <= 18'sd16384; b1 <= 18'sd0; b2 <= 18'sd0;
            a1 <= 18'sd0;     a2 <= 18'sd0;
            x1_u16 <= 16'd0;  x2_u16 <= 16'd0;
            y1_u24 <= 24'd0;  y2_u24 <= 24'd0;
            i_load_q12   <= 16'd0;
            ff_code      <= 8'd0;
            fsm_state    <= S_IDLE;
            i_base_q17   <= 21'd0;
            q_acc        <= 32'd0;
            cooldown_cnt <= 8'd0;
            settle_cnt   <= 7'd0;
            cal_trig     <= 1'b0;
            cal_mode     <= 2'd0;
            q_integ_out  <= 32'd0;
        end else begin
            if (coeff_we) begin
                b0 <= b0_q14_in; b1 <= b1_q14_in; b2 <= b2_q14_in;
                a1 <= a1_q14_in; a2 <= a2_q14_in;
            end

            // Update IIR state & feedforward code
            x2_u16     <= x1_u16;
            x1_u16     <= i_core_q12;
            y2_u24     <= y1_u24;
            y1_u24     <= y0_clamped;
            i_load_q12 <= y0_out_q12;
            ff_code    <= ff_clamped;

            // Event-driven Calibration FSM
            cal_trig <= 1'b0;
            if (!ape_cal_en) begin
                fsm_state    <= S_IDLE;
                q_acc        <= 32'd0;
                cooldown_cnt <= 8'd0;
                settle_cnt   <= 7'd0;
                i_base_q17   <= {i_core_q12, 5'd0};
            end else begin
                case (fsm_state)
                    S_IDLE: begin
                        // Detect significant transient onset (|Delta I_Core| > 125 mA -> 512 LSB)
                        // against slow 32-cycle EMA baseline so smooth 66 ns ramps trigger cleanly!
                        if (delta_i_abs > 16'd512) begin
                            fsm_state  <= S_TRACK;
                            q_acc      <= {16'd0, delta_il_abs};
                            settle_cnt <= 7'd0;
                        end else begin
                            i_base_q17 <= i_base_next;
                            q_acc      <= 32'd0;
                            settle_cnt <= 7'd0;
                        end
                    end

                    S_TRACK: begin
                        q_acc <= q_acc + {16'd0, delta_il_abs};
                        if (ov_flag || uv_flag) begin
                            cal_trig    <= 1'b1;
                            q_integ_out <= q_acc + {16'd0, delta_il_abs};
                            if (!fast_slope && ov_flag)      cal_mode <= 2'b00; // Co_up
                            else if (!fast_slope && uv_flag) cal_mode <= 2'b01; // Co_down
                            else if (fast_slope && uv_flag)  cal_mode <= 2'b10; // Rc_up
                            else                             cal_mode <= 2'b11; // Rc_down

                            fsm_state    <= S_COOLDOWN;
                            cooldown_cnt <= 8'd120;
                            settle_cnt   <= 7'd0;
                        end else if (delta_i_abs < 16'd128) begin
                            if (settle_cnt >= 7'd32) begin
                                // Transient returned cleanly inside comparator window
                                fsm_state  <= S_IDLE;
                                i_base_q17 <= {i_core_q12, 5'd0};
                            end else begin
                                settle_cnt <= settle_cnt + 7'd1;
                            end
                        end else if (q_acc > 32'd2000000) begin
                            fsm_state  <= S_IDLE;
                            i_base_q17 <= {i_core_q12, 5'd0};
                        end else begin
                            settle_cnt <= 7'd0;
                        end
                    end

                    S_COOLDOWN: begin
                        if (cooldown_cnt == 8'd0) begin
                            fsm_state  <= S_IDLE;
                            i_base_q17 <= {i_core_q12, 5'd0};
                        end else begin
                            cooldown_cnt <= cooldown_cnt - 8'd1;
                        end
                    end

                    default: fsm_state <= S_IDLE;
                endcase
            end
        end
    end
endmodule
