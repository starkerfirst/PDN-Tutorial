// ============================================================================
// Synthesizable Miniature 8xRISC-V + NPU SoC RTL with 200 Candidate TDs
// Mirrors VLSI_Shan Fig. 3 & Fig. 4:
//   - 200 monitored RTL registers across 4 architectural categories:
//       [ 39:  0] Memory & Interconnect (SRAM banks, AXI, DMA)   : 15 actionable + 25 HF
//       [119: 40] Data Payloads (NPU MAC lanes, vector buses)    : 30 actionable + 50 HF
//       [159:120] Complex Logic States (FPU / Activation stages) : 15 actionable + 25 HF
//       [199:160] Pipeline Control (8xCore issue/flush/clk-gate) : 18 actionable + 22 HF
//   - 78 actionable sub-units have independent macro clock-gating enables
//     (`act_en[77:0]`), generating realistic 0.1-3 MHz power envelopes.
//   - 122 local high-frequency nodes toggle in rapid alternating 25-50 MHz
//     packets (strong instantaneous switching spikes in I_Core, heavily
//     attenuated by H_PDN!).
// ============================================================================
`timescale 1ns/1ps

module mini_xpu_npu (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [4:0]   workload_id,
    input  wire [77:0]  act_en,          // 78 independent macro sub-unit enables
    input  wire         branch_flush,
    input  wire [31:0]  data_seed,
    output reg  [199:0] td_toggles,      // 200 candidate 1-bit RTL Transition Detectors
    output reg  [15:0]  npu_acc_out
);
    reg [31:0] lfsr0, lfsr1, lfsr2, lfsr3;
    wire [31:0] lfsr0_n = {lfsr0[30:0], lfsr0[31] ^ lfsr0[21] ^ lfsr0[1] ^ lfsr0[0]};
    wire [31:0] lfsr1_n = {lfsr1[30:0], lfsr1[31] ^ lfsr1[27] ^ lfsr1[6] ^ lfsr1[0]};
    wire [31:0] lfsr2_n = {lfsr2[30:0], lfsr2[31] ^ lfsr2[25] ^ lfsr2[9] ^ lfsr2[0]};
    wire [31:0] lfsr3_n = {lfsr3[30:0], lfsr3[31] ^ lfsr3[23] ^ lfsr3[4] ^ lfsr3[0]};

    // Pipeline look-ahead (IF -> ID -> EX/NPU)
    reg [77:0] pipe_id, pipe_ex;
    reg [7:0]  cyc_cnt;
    reg [121:0] hf_phase;

    reg [199:0] state_reg, next_state;
    integer i, grp;
    reg en_bit, act_tog, hf_bit;

    always @(*) begin
        next_state = state_reg;

        // ---- 1) Memory & Interconnect: [14:0] = 15 actionable TDs (act_en[14:0]) ----
        for (i = 0; i < 15; i = i + 1) begin
            en_bit  = pipe_ex[i];
            act_tog = (lfsr0[i % 32] || lfsr1[(i + 7) % 32] || lfsr2[(i + 13) % 32]); // ~87.5% toggle when active
            if (en_bit && act_tog) next_state[i] = ~state_reg[i];
        end

        // ---- 2) Data Payloads: [69:40] = 30 actionable TDs (act_en[44:15]) ----
        for (i = 0; i < 30; i = i + 1) begin
            en_bit  = pipe_ex[15 + i];
            act_tog = (lfsr1[i % 32] || lfsr2[(i + 5) % 32] || lfsr3[(i + 11) % 32]);
            if (en_bit && act_tog) next_state[40 + i] = ~state_reg[40 + i];
        end

        // ---- 3) Complex Logic States: [134:120] = 15 actionable TDs (act_en[59:45]) ----
        for (i = 0; i < 15; i = i + 1) begin
            en_bit  = pipe_ex[45 + i];
            act_tog = (lfsr2[i % 32] || lfsr3[(i + 3) % 32] || lfsr0[(i + 9) % 32]);
            if (en_bit && act_tog) next_state[120 + i] = ~state_reg[120 + i];
        end

        // ---- 4) Pipeline Control: [177:160] = 18 actionable TDs (act_en[77:60]) ----
        for (i = 0; i < 18; i = i + 1) begin
            en_bit  = (!branch_flush) && pipe_id[60 + i];
            act_tog = (lfsr3[i % 32] || lfsr0[(i + 11) % 32] || lfsr1[(i + 17) % 32]);
            if (en_bit && act_tog) next_state[160 + i] = ~state_reg[160 + i];
        end

        // ---- 5) 122 High-Frequency Non-Actionable Nodes (strictly 25-50 MHz alternating) ----
        grp = 0;
        for (i = 15; i < 40; i = i + 1) begin
            hf_bit = (cyc_cnt[0] ^ hf_phase[grp]);
            if (hf_bit) next_state[i] = ~state_reg[i];
            grp = grp + 1;
        end
        for (i = 70; i < 120; i = i + 1) begin
            hf_bit = (cyc_cnt[0] ^ ((grp % 2) ? cyc_cnt[1] : 1'b0) ^ hf_phase[grp]);
            if (hf_bit) next_state[i] = ~state_reg[i];
            grp = grp + 1;
        end
        for (i = 135; i < 160; i = i + 1) begin
            hf_bit = (cyc_cnt[0] ^ hf_phase[grp]);
            if (hf_bit) next_state[i] = ~state_reg[i];
            grp = grp + 1;
        end
        for (i = 178; i < 200; i = i + 1) begin
            hf_bit = (cyc_cnt[0] ^ branch_flush ^ hf_phase[grp]);
            if (hf_bit) next_state[i] = ~state_reg[i];
            grp = grp + 1;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            lfsr0       <= 32'hACE1_1234 ^ data_seed;
            lfsr1       <= 32'h5A3C_9876 ^ {data_seed[15:0], data_seed[31:16]};
            lfsr2       <= 32'hF0E1_D2C3 ^ (data_seed + 32'h1357_2468);
            lfsr3       <= 32'h89AB_CDEF ^ (data_seed + 32'h9ABC_DEF0);
            pipe_id     <= 78'd0;
            pipe_ex     <= 78'd0;
            cyc_cnt     <= 8'd0;
            hf_phase    <= 122'd0;
            state_reg   <= 200'd0;
            td_toggles  <= 200'd0;
            npu_acc_out <= 16'd0;
        end else begin
            lfsr0   <= lfsr0_n ^ {27'd0, workload_id};
            lfsr1   <= lfsr1_n ^ {22'd0, workload_id, 5'd0};
            lfsr2   <= lfsr2_n ^ {17'd0, workload_id, 10'd0};
            lfsr3   <= lfsr3_n ^ {12'd0, workload_id, 15'd0};
            cyc_cnt <= cyc_cnt + 8'd1;
            // Randomize HF phase every 2 cycles -> strict zero-mean 25-50 MHz packets!
            if (cyc_cnt[0] == 1'b0) begin
                hf_phase <= {lfsr3[25:0], lfsr2, lfsr1, lfsr0};
            end

            pipe_id <= act_en;
            pipe_ex <= branch_flush ? 78'd0 : pipe_id;

            state_reg   <= next_state;
            td_toggles  <= next_state ^ state_reg;
            npu_acc_out <= npu_acc_out + next_state[55:40];
        end
    end
endmodule
