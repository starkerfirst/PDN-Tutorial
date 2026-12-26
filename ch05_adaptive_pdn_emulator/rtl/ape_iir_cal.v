// ============================================================================
// Synthesizable Adaptive PDN Emulator (APE): 2nd-Order Q14 IIR + Event FSM
// Mirrors VLSI_Shan Fig. 5 (IIR Filter Approximation) & Fig. 6/7 (APE FSM):
//
//   1. Real-time IIR datapath (100 MHz clock, Ts = 10 ns):
//        I_Load[n] = b0*I_Core[n] + b1*I_Core[n-1] + b2*I_Core[n-2]
//                    - a1*I_Load[n-1] - a2*I_Load[n-2]
//      Coefficients (b0,b1,b2,a1,a2) are signed Q2.14 fixed-point (scale=16384),
//      dynamically reloadable whenever in-situ calibration updates (C_O, R_C)!
//
//   2. Event-driven Calibration FSM:
//      Monitors Window Comparator flags (`ov_flag`: V_O > V_H, `uv_flag`: V_O < V_L)
//      and Slope Classifier flag (`fast_slope`: 1 = R_C-dominated, 0 = C_O-dominated).
//      Tracks charge integral `q_accum = sum(|I_Load - I_base|)` during each load
//      transient and emits a calibration trigger + classified mismatch code
//      (`cal_event_code`) for parameter update!
// ============================================================================
`timescale 1ns/1ps

module ape_iir_cal (
    input  wire                clk,
    input  wire                rst_n,
    // Input predicted core current from xPP (unsigned Q4.12 A, 1 LSB = 0.244 mA)
    input  wire [15:0]         i_core_q12,
    // Programmable signed Q2.14 IIR coefficients (reloaded on calibration update)
    input  wire                coeff_we,
    input  wire signed [17:0]  b0_q14_in,
    input  wire signed [17:0]  b1_q14_in,
    input  wire signed [17:0]  b2_q14_in,
    input  wire signed [17:0]  a1_q14_in,
    input  wire signed [17:0]  a2_q14_in,
    // Analog Window Comparator & Slope Classifier inputs (from on-die/off-chip V_O monitor)
    input  wire                ov_flag,        // 1 when V_O > V_H (Overshoot)
    input  wire                uv_flag,        // 1 when V_O < V_L (Undershoot)
    input  wire                fast_slope,     // 1 = Fast variation (Rc), 0 = Slow variation (Co)
    // Outputs to Proactive Feedforward DAC & Calibration Engine
    output reg  [15:0]         i_load_q12,     // Filtered load-current envelope I'_Load[n] (Q4.12 A)
    output reg                 cal_trig,       // 1-cycle pulse when a calibration event locks
    output reg  [1:0]          cal_mode,       // 00:Co_up, 01:Co_down, 10:Rc_up, 11:Rc_down
    output reg  [31:0]         q_integ_out     // Integrated transient current sum at trigger instant
);
    // Active IIR coefficients (Q2.14)
    reg signed [17:0] b0, b1, b2, a1, a2;

    // Delay lines: keep 8 extra fractional guard bits on y1, y2 (Q4.20 internal state!)
    // Essential in high-oversampling IIR filters (f_p << f_s) to prevent limit-cycle / truncation drift!
    reg signed [27:0] x1, x2;
    reg signed [27:0] y1, y2;

    wire signed [27:0] x0 = {4'b0, i_core_q12, 8'b0};

    // Full-precision MAC: (28b * 18b = 46b) with symmetric rounding (+8192) -> >>> 14
    wire signed [47:0] mac_full =
          (x0 * b0) + (x1 * b1) + (x2 * b2)
        - (y1 * a1) - (y2 * a2) + 48'sd8192;
    wire signed [33:0] y0_shifted = mac_full >>> 14;
    wire signed [27:0] y0_clamped = (y0_shifted < 34'sd0) ? 28'sd0 :
                                    (y0_shifted > 34'sd16777215) ? 28'sd16777215 :
                                    y0_shifted[27:0];
    wire [15:0] y0_out_q12 = y0_clamped[23:8];

    // Event-driven Calibration FSM states
    localparam [1:0] S_IDLE     = 2'd0;
    localparam [1:0] S_TRACK    = 2'd1;
    localparam [1:0] S_COOLDOWN = 2'd2;

    reg [1:0]  fsm_state;
    reg [15:0] i_base_q12;
    reg [31:0] q_acc;
    reg [7:0]  cooldown_cnt;
    wire [15:0] delta_i_abs = (i_core_q12 >= i_base_q12) ? (i_core_q12 - i_base_q12)
                                                         : (i_base_q12 - i_core_q12);
    wire [15:0] delta_il_abs = (y0_out_q12 >= i_base_q12) ? (y0_out_q12 - i_base_q12)
                                                          : (i_base_q12 - y0_out_q12);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            // Safe identity default until coefficients are loaded
            b0 <= 18'sd16384; b1 <= 18'sd0; b2 <= 18'sd0;
            a1 <= 18'sd0;     a2 <= 18'sd0;
            x1 <= 28'sd0; x2 <= 28'sd0;
            y1 <= 28'sd0; y2 <= 28'sd0;
            i_load_q12  <= 16'd0;
            fsm_state   <= S_IDLE;
            i_base_q12  <= 16'd0;
            q_acc       <= 32'd0;
            cooldown_cnt <= 8'd0;
            cal_trig    <= 1'b0;
            cal_mode    <= 2'd0;
            q_integ_out <= 32'd0;
        end else begin
            // Coefficient reload port
            if (coeff_we) begin
                b0 <= b0_q14_in; b1 <= b1_q14_in; b2 <= b2_q14_in;
                a1 <= a1_q14_in; a2 <= a2_q14_in;
            end

            // Update IIR state every clock cycle
            x2 <= x1;
            x1 <= x0;
            y2 <= y1;
            y1 <= y0_clamped;
            i_load_q12 <= y0_out_q12;

            // Event-driven Calibration FSM (matches Fig. 6 classification table!)
            cal_trig <= 1'b0;
            case (fsm_state)
                S_IDLE: begin
                    // Detect significant transient onset (|Delta I_Core| > 125 mA -> 512 LSB)
                    if (delta_i_abs > 16'd512) begin
                        fsm_state <= S_TRACK;
                        q_acc     <= {16'd0, delta_il_abs};
                    end else begin
                        // Slowly track baseline current while idle
                        i_base_q12 <= i_core_q12;
                        q_acc      <= 32'd0;
                    end
                end

                S_TRACK: begin
                    q_acc <= q_acc + {16'd0, delta_il_abs};
                    if (ov_flag || uv_flag) begin
                        cal_trig    <= 1'b1;
                        q_integ_out <= q_acc + {16'd0, delta_il_abs};
                        // Fig. 6 Classification:
                        //   Overshoot + Slow -> Co too small -> Co_up   (00)
                        //   Undershoot + Slow -> Co too large -> Co_down (01)
                        //   Undershoot + Fast -> Rc too small -> Rc_up   (10)
                        //   Overshoot + Fast  -> Rc too large -> Rc_down (11)
                        if (!fast_slope && ov_flag)      cal_mode <= 2'b00;
                        else if (!fast_slope && uv_flag) cal_mode <= 2'b01;
                        else if (fast_slope && uv_flag)  cal_mode <= 2'b10;
                        else                             cal_mode <= 2'b11;

                        fsm_state    <= S_COOLDOWN;
                        cooldown_cnt <= 8'd120; // Wait 1.2 us for transient to settle
                    end else if (q_acc > 32'd2000000) begin
                        // Transient settled inside comparator window -> no calibration needed!
                        fsm_state <= S_IDLE;
                    end
                end

                S_COOLDOWN: begin
                    if (cooldown_cnt == 8'd0) begin
                        fsm_state  <= S_IDLE;
                        i_base_q12 <= i_core_q12;
                    end else begin
                        cooldown_cnt <= cooldown_cnt - 8'd1;
                    end
                end

                default: fsm_state <= S_IDLE;
            endcase
        end
    end
endmodule
