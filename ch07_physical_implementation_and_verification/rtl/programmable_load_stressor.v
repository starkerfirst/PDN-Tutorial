// ============================================================================
// Synthesizable Programmable On-Die di/dt Load Stressor (8-Bank LFSR Array)
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
// Generates repeatable, cycle-accurate step-load bursts (target 0.1A -> 0.91A,
// 0.81 A / 66 ns edge-shaped ramp) to benchmark Proactive IVR vs Reactive IVR
// droop on silicon and in PrimePower/Voltus!
//
// Architecture:
//   - 8 hierarchical `stressor_bank` instances (256 high-fanout toggling flops +
//     combinational XOR/MUX switching cone per bank -> 2,048 active toggle FFs)
//   - Preserve `stressor_bank` instances in DC (`set_dont_touch` / `set_size_only`)
//     so switching load capacitance is not pruned during optimization.
//   - Edge-shaping FSM staggers bank activation by `stress_ramp` cycles/bank
//     (at 100 MHz, ramp=1 activates 8 banks over 70 ns ~ 66 ns!).
//   - Exposes 8 per-bank real toggle bits (`bank_td[7:0]`) to `xpp_78td`.
// ============================================================================
`timescale 1ns/1ps

module stressor_bank #(
    parameter [63:0] SEED = 64'hACE1_5A3C_F0E1_89AB
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        bank_en,
    output wire        td_out,
    output wire [3:0]  obs_xor
);
    // 4 x 64-bit = 256 toggling FFs + multi-level XOR switching fabric
    reg [63:0] lfsr0, lfsr1, lfsr2, lfsr3;

    wire fb0 = lfsr0[63] ^ lfsr0[62] ^ lfsr0[60] ^ lfsr0[59];
    wire fb1 = lfsr1[63] ^ lfsr1[61] ^ lfsr1[58] ^ lfsr1[55];
    wire fb2 = lfsr2[63] ^ lfsr2[60] ^ lfsr2[57] ^ lfsr2[53];
    wire fb3 = lfsr3[63] ^ lfsr3[59] ^ lfsr3[56] ^ lfsr3[51];

    // High-activity combinational toggle cone (inverts & mixes across lanes)
    wire [63:0] mix0 = ~({lfsr0[62:0], fb0} ^ {lfsr1[31:0], lfsr1[63:32]});
    wire [63:0] mix1 = ~({lfsr1[62:0], fb1} ^ {lfsr2[47:0], lfsr2[63:48]});
    wire [63:0] mix2 = ~({lfsr2[62:0], fb2} ^ {lfsr3[15:0], lfsr3[63:16]});
    wire [63:0] mix3 = ~({lfsr3[62:0], fb3} ^ {lfsr0[39:0], lfsr0[63:40]});

    // Secondary switching parity load (kept alive via observable XOR output)
    wire [63:0] cone_a = mix0 ^ mix2;
    wire [63:0] cone_b = mix1 ^ mix3;
    wire [63:0] cone_c = (cone_a & ~cone_b) | (~cone_a & cone_b);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            lfsr0 <= SEED;
            lfsr1 <= ~SEED ^ 64'h1357_2468_9BDF_ECA0;
            lfsr2 <= {SEED[31:0], SEED[63:32]} ^ 64'h55AA_33CC_0F0F_F0F0;
            lfsr3 <= {SEED[47:0], SEED[63:48]} ^ 64'hA5A5_5A5A_C3C3_3C3C;
        end else if (bank_en) begin
            lfsr0 <= mix0;
            lfsr1 <= mix1;
            lfsr2 <= mix2;
            lfsr3 <= mix3;
        end
    end

    assign obs_xor = {^cone_c[63:48], ^cone_c[47:32], ^cone_c[31:16], ^cone_c[15:0]};
    // Active-bank toggle indicator: high on every cycle this 256-FF bank is switching
    assign td_out  = bank_en;
endmodule

module programmable_load_stressor (
    input  wire        clk,
    input  wire        rst_n,
    // External trigger from Nexys Video FPGA + SPI software trigger
    input  wire        stress_trig_in,
    input  wire        stress_arm,
    input  wire        stress_sw_trig,
    // Programmable step profile
    input  wire [2:0]  stress_amp,      // 0..7 -> 1..8 active banks
    input  wire [11:0] stress_dur,      // active plateau duration in clk cycles
    input  wire [3:0]  stress_ramp,     // stagger interval (cycles/bank)
    // Status & TD taps
    output wire        stressor_active,
    output reg  [7:0]  bank_en_mask,
    output wire [7:0]  bank_td,
    output wire        stress_obs_out
);
    // Synchronize external trigger pin
    reg [2:0] trig_sync;
    wire ext_trig_rise = stress_arm && (trig_sync[2:1] == 2'b01);
    wire start_pulse   = ext_trig_rise || stress_sw_trig;

    localparam [1:0] ST_IDLE     = 2'd0;
    localparam [1:0] ST_RAMP_UP  = 2'd1;
    localparam [1:0] ST_HOLD     = 2'd2;
    localparam [1:0] ST_RAMP_DN  = 2'd3;

    reg [1:0]  state;
    reg [2:0]  target_banks;   // 0..7 -> max active index
    reg [3:0]  active_cnt;     // 0..8 number of enabled banks
    reg [3:0]  ramp_cnt;
    reg [11:0] dur_cnt;

    integer b;
    always @(*) begin
        for (b = 0; b < 8; b = b + 1) begin
            bank_en_mask[b] = (b < active_cnt);
        end
    end

    assign stressor_active = (state != ST_IDLE);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            trig_sync    <= 3'b000;
            state        <= ST_IDLE;
            target_banks <= 3'd7;
            active_cnt   <= 4'd0;
            ramp_cnt     <= 4'd0;
            dur_cnt      <= 12'd0;
        end else begin
            trig_sync <= {trig_sync[1:0], stress_trig_in};

            case (state)
                ST_IDLE: begin
                    active_cnt <= 4'd0;
                    if (start_pulse) begin
                        target_banks <= stress_amp;
                        dur_cnt      <= (stress_dur == 12'd0) ? 12'd1 : stress_dur;
                        ramp_cnt     <= stress_ramp;
                        active_cnt   <= 4'd1;
                        if (stress_amp == 3'd0)
                            state <= ST_HOLD;
                        else
                            state <= ST_RAMP_UP;
                    end
                end

                ST_RAMP_UP: begin
                    if (ramp_cnt == 4'd0) begin
                        ramp_cnt <= stress_ramp;
                        if (active_cnt >= {1'b0, target_banks} + 4'd1) begin
                            state <= ST_HOLD;
                        end else begin
                            active_cnt <= active_cnt + 4'd1;
                            if (active_cnt + 4'd1 >= {1'b0, target_banks} + 4'd1)
                                state <= ST_HOLD;
                        end
                    end else begin
                        ramp_cnt <= ramp_cnt - 4'd1;
                    end
                end

                ST_HOLD: begin
                    if (dur_cnt <= 12'd1) begin
                        ramp_cnt <= stress_ramp;
                        state    <= ST_RAMP_DN;
                    end else begin
                        dur_cnt <= dur_cnt - 12'd1;
                    end
                end

                ST_RAMP_DN: begin
                    if (ramp_cnt == 4'd0) begin
                        ramp_cnt <= stress_ramp;
                        if (active_cnt <= 4'd1) begin
                            active_cnt <= 4'd0;
                            state      <= ST_IDLE;
                        end else begin
                            active_cnt <= active_cnt - 4'd1;
                        end
                    end else begin
                        ramp_cnt <= ramp_cnt - 4'd1;
                    end
                end

                default: state <= ST_IDLE;
            endcase
        end
    end

    // Instantiate 8 preserved load stressor banks with distinct LFSR seeds
    wire [3:0] obs0, obs1, obs2, obs3, obs4, obs5, obs6, obs7;

    stressor_bank #(.SEED(64'hACE1_5A3C_F0E1_89AB)) u_bank_0 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[0]), .td_out(bank_td[0]), .obs_xor(obs0)
    );
    stressor_bank #(.SEED(64'h3C9A_7E15_D24B_60F8)) u_bank_1 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[1]), .td_out(bank_td[1]), .obs_xor(obs1)
    );
    stressor_bank #(.SEED(64'h81E4_B372_95C6_2A0D)) u_bank_2 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[2]), .td_out(bank_td[2]), .obs_xor(obs2)
    );
    stressor_bank #(.SEED(64'hF729_48D1_63A0_E5B4)) u_bank_3 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[3]), .td_out(bank_td[3]), .obs_xor(obs3)
    );
    stressor_bank #(.SEED(64'h5D0B_C4E2_1987_3F6A)) u_bank_4 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[4]), .td_out(bank_td[4]), .obs_xor(obs4)
    );
    stressor_bank #(.SEED(64'h92A6_0F58_E173_C4BD)) u_bank_5 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[5]), .td_out(bank_td[5]), .obs_xor(obs5)
    );
    stressor_bank #(.SEED(64'hC831_6B94_4D2E_70A5)) u_bank_6 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[6]), .td_out(bank_td[6]), .obs_xor(obs6)
    );
    stressor_bank #(.SEED(64'h2E74_D1A8_B609_F3C1)) u_bank_7 (
        .clk(clk), .rst_n(rst_n), .bank_en(bank_en_mask[7]), .td_out(bank_td[7]), .obs_xor(obs7)
    );

    assign stress_obs_out = ^{obs0, obs1, obs2, obs3, obs4, obs5, obs6, obs7};
endmodule
