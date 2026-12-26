// ============================================================================
// Synthesizable SPI Mode-0 Debug & Configuration Slave (`spi_debug_host`)
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
// Fully synchronous to `clk` (2-FF oversampling synchronizers on SPI_SCLK,
// SPI_CS_N, SPI_MOSI -> single clock domain for clean 200 MHz STA/PnR!).
//
// 32-bit SPI Frame (MSB first, CPOL=0, CPHA=0):
//   Bit [31]    : RW (1 = Write, 0 = Read)
//   Bit [30:24] : 7-bit register address (0x00 .. 0x7F)
//   Bit [23:0]  : 24-bit payload (MOSI for write; MISO returns read data on
//                 falling SCLK edges immediately after bit 24!)
//
// Register Map:
//   0x00        : CTRL_REG
//                   [0]     sens_en (default 1)
//                   [1]     telem_sel (0=sens_code, 1=ff_code)
//                   [2]     stressor_sw_trig (WO, 1-cycle pulse)
//                   [3]     stress_arm (default 1)
//                   [4]     fifo_clear (WO, 1-cycle pulse)
//                   [5]     ape_coeff_commit (WO, 1-cycle coeff_we pulse)
//                   [6]     ff_override_en (default 0)
//                   [7]     cal_sticky_clr (WO, clears sticky cal flag)
//                   [15:8]  ff_override_val[7:0]
//                   [23:16] CHIP_ID (RO = 8'h5A)
//   0x01        : STRESS_CFG_REG
//                   [2:0]   stress_amp (default 7 = all 8 banks)
//                   [14:3]  stress_dur (default 200 cycles)
//                   [18:15] stress_ramp (default 1 cycle stagger/bank)
//   0x02        : XPP_BIAS_REG    ([15:0] signed Q4.12, default 410 = 0.10 A)
//   0x03        : APE_B0_REG      ([17:0] signed Q2.14, default 16384 = 1.0)
//   0x04        : APE_B1_REG      ([17:0] signed Q2.14, default 0)
//   0x05        : APE_B2_REG      ([17:0] signed Q2.14, default 0)
//   0x06        : APE_A1_REG      ([17:0] signed Q2.14, default 0)
//   0x07        : APE_A2_REG      ([17:0] signed Q2.14, default 0)
//   0x08        : STATUS_REG (RO) [15:0] i_load_q12, [17:16] cal_mode,
//                                 [18] cal_sticky, [19] pgood,
//                                 [20] stressor_active, [21] soc_busy
//   0x09        : XPP_PRED_REG(RO)[15:0] i_core_pred_q12, [23:16] ff_code
//   0x0A        : APE_Q_LO_REG(RO)[23:0] q_integ_out[23:0]
//   0x0B        : APE_Q_HI_REG(RO)[7:0]  q_integ_out[31:24],
//                                 [15:8] sens_code_live, [23:16] fifo_count
//   0x0C        : SENS_FIFO_POP   (RO + pop) [7:0] sens_code, [15:8] ff_snap,
//                                 [16] fifo_valid, [23:17] fifo_count[6:0]
//   0x0D        : FF_GAIN_REG     ([15:0] unsigned, default 232)
//   0x10..0x5D  : XPP_WEIGHT[0..77] ([15:0] signed Q4.12, default 48 = 11.7mA)
// ============================================================================
`timescale 1ns/1ps

module spi_debug_host #(
    parameter integer N_TD = 78
) (
    input  wire                     clk,
    input  wire                     rst_n,
    // External SPI Mode-0 pins
    input  wire                     spi_sclk,
    input  wire                     spi_cs_n,
    input  wire                     spi_mosi,
    output reg                      spi_miso,
    // xPP configuration outputs
    output reg  signed [15:0]       xpp_bias_q12,
    output wire [16*N_TD-1:0]       xpp_weights_flat_q12,
    // APE configuration outputs
    output reg                      ape_coeff_we,
    output reg  signed [17:0]       ape_b0_q14,
    output reg  signed [17:0]       ape_b1_q14,
    output reg  signed [17:0]       ape_b2_q14,
    output reg  signed [17:0]       ape_a1_q14,
    output reg  signed [17:0]       ape_a2_q14,
    output reg  [15:0]              ff_gain_q12,
    output reg                      ff_override_en,
    output reg  [7:0]               ff_override_val,
    // Stressor configuration outputs
    output reg  [2:0]               stress_amp,
    output reg  [11:0]              stress_dur,
    output reg  [3:0]               stress_ramp,
    output reg                      stress_arm,
    output reg                      stress_sw_trig,
    // Sensor / Telemetry control outputs
    output reg                      sens_en,
    output reg                      telem_sel,
    output reg                      fifo_clear,
    output reg                      fifo_pop,
    // Live telemetry / status inputs
    input  wire [15:0]              i_core_pred_q12,
    input  wire [15:0]              i_load_q12,
    input  wire [7:0]               ff_code_live,
    input  wire                     cal_trig,
    input  wire [1:0]               cal_mode,
    input  wire [31:0]              q_integ_out,
    input  wire                     pgood,
    input  wire                     stressor_active,
    input  wire                     stress_obs_in,
    input  wire                     soc_busy,
    input  wire [7:0]               sens_code_live,
    input  wire [15:0]              fifo_rdata,
    input  wire [7:0]               fifo_count,
    input  wire                     fifo_valid
);
    localparam [7:0] CHIP_ID = 8'h5A;

    // 2-FF synchronizers + edge detect into `clk` domain
    reg [2:0] sclk_sync, cs_n_sync;
    reg [1:0] mosi_sync;

    wire sclk_rise = (sclk_sync[2:1] == 2'b01);
    wire sclk_fall = (sclk_sync[2:1] == 2'b10);
    wire cs_active = ~cs_n_sync[1];
    wire cs_fall   = (cs_n_sync[2:1] == 2'b10);
    wire mosi_bit  = mosi_sync[1];

    // Shift state
    reg [5:0]  bit_cnt;
    reg        cmd_rw;
    reg [6:0]  cmd_addr;
    reg [23:0] rx_shift;
    reg [23:0] tx_shift;
    reg        cal_sticky;

    // Weight register bank (78 x 16-bit signed Q4.12)
    reg signed [15:0] weights_mem [0:N_TD-1];

    genvar g;
    generate
        for (g = 0; g < N_TD; g = g + 1) begin : gen_wflat
            assign xpp_weights_flat_q12[g*16 +: 16] = weights_mem[g];
        end
    endgenerate

    // Combinational read-mux helper
    reg [23:0] read_mux_val;
    wire [6:0] weight_idx_rd = cmd_addr - 7'h10;
    wire [6:0] next_addr_w   = {rx_shift[5:0], mosi_bit};

    // Function-free combinational read decode for `next_addr_w` (evaluated at bit 7)
    always @(*) begin
        read_mux_val = 24'd0;
        if (next_addr_w >= 7'h10 && next_addr_w < (7'h10 + N_TD)) begin
            read_mux_val = {8'd0, weights_mem[next_addr_w - 7'h10]};
        end else begin
            case (next_addr_w)
                7'h00: read_mux_val = {CHIP_ID, ff_override_val, 1'b0, ff_override_en,
                                       1'b0, 1'b0, stress_arm, 1'b0, telem_sel, sens_en};
                7'h01: read_mux_val = {5'd0, stress_ramp, stress_dur, stress_amp};
                7'h02: read_mux_val = {8'd0, xpp_bias_q12};
                7'h03: read_mux_val = {6'd0, ape_b0_q14};
                7'h04: read_mux_val = {6'd0, ape_b1_q14};
                7'h05: read_mux_val = {6'd0, ape_b2_q14};
                7'h06: read_mux_val = {6'd0, ape_a1_q14};
                7'h07: read_mux_val = {6'd0, ape_a2_q14};
                7'h08: read_mux_val = {1'b0, stress_obs_in, soc_busy, stressor_active, pgood,
                                       cal_sticky, cal_mode, i_load_q12};
                7'h09: read_mux_val = {ff_code_live, i_core_pred_q12};
                7'h0A: read_mux_val = q_integ_out[23:0];
                7'h0B: read_mux_val = {fifo_count, sens_code_live, q_integ_out[31:24]};
                7'h0C: read_mux_val = {fifo_count[6:0], fifo_valid, fifo_rdata};
                7'h0D: read_mux_val = {8'd0, ff_gain_q12};
                default: read_mux_val = 24'hDEAD00;
            endcase
        end
    end

    integer i;
    wire [23:0] wr_data = {rx_shift[22:0], mosi_bit};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sclk_sync       <= 3'b000;
            cs_n_sync       <= 3'b111;
            mosi_sync       <= 2'b00;
            spi_miso        <= 1'b0;
            bit_cnt         <= 6'd0;
            cmd_rw          <= 1'b0;
            cmd_addr        <= 7'd0;
            rx_shift        <= 24'd0;
            tx_shift        <= 24'd0;
            cal_sticky      <= 1'b0;

            xpp_bias_q12    <= 16'sd410;   // 0.10 A baseline idle
            ape_coeff_we    <= 1'b0;
            ape_b0_q14      <= 18'sd16384; // 1.0 identity default
            ape_b1_q14      <= 18'sd0;
            ape_b2_q14      <= 18'sd0;
            ape_a1_q14      <= 18'sd0;
            ape_a2_q14      <= 18'sd0;
            ff_gain_q12     <= 16'd232;    // 255 / 1.10 A
            ff_override_en  <= 1'b0;
            ff_override_val <= 8'd0;

            stress_amp      <= 3'd7;       // all 8 banks
            stress_dur      <= 12'd200;    // 2.0 us @ 100 MHz
            stress_ramp     <= 4'd1;       // ~70 ns ramp across 8 banks
            stress_arm      <= 1'b1;
            stress_sw_trig  <= 1'b0;

            sens_en         <= 1'b1;
            telem_sel       <= 1'b0;
            fifo_clear      <= 1'b0;
            fifo_pop        <= 1'b0;

            for (i = 0; i < N_TD; i = i + 1) begin
                weights_mem[i] <= 16'sd48; // ~11.7 mA per active TD default
            end
        end else begin
            // Synchronize external SPI inputs
            sclk_sync <= {sclk_sync[1:0], spi_sclk};
            cs_n_sync <= {cs_n_sync[1:0], spi_cs_n};
            mosi_sync <= {mosi_sync[0],   spi_mosi};

            // Default single-cycle pulses low
            ape_coeff_we   <= 1'b0;
            stress_sw_trig <= 1'b0;
            fifo_clear     <= 1'b0;
            fifo_pop       <= 1'b0;

            // Sticky calibration event indicator
            if (cal_trig) begin
                cal_sticky <= 1'b1;
            end

            if (!cs_active) begin
                bit_cnt  <= 6'd0;
                spi_miso <= 1'b0;
            end else begin
                if (cs_fall) begin
                    bit_cnt  <= 6'd0;
                    tx_shift <= 24'd0;
                    spi_miso <= 1'b0;
                end else if (sclk_rise) begin
                    // Sample MOSI on rising edge of SCLK (SPI Mode 0)
                    rx_shift <= {rx_shift[22:0], mosi_bit};
                    if (bit_cnt == 6'd0) begin
                        cmd_rw <= mosi_bit;
                    end else if (bit_cnt == 6'd7) begin
                        cmd_addr <= next_addr_w;
                        if (!cmd_rw) begin
                            // Latch read payload immediately for bits 8..31
                            tx_shift <= read_mux_val;
                            if (next_addr_w == 7'h0C && fifo_valid) begin
                                fifo_pop <= 1'b1;
                            end
                        end
                    end else if (bit_cnt == 6'd31) begin
                        if (cmd_rw) begin
                            // Commit 24-bit register write
                            if (cmd_addr >= 7'h10 && cmd_addr < (7'h10 + N_TD)) begin
                                weights_mem[cmd_addr - 7'h10] <= wr_data[15:0];
                            end else begin
                                case (cmd_addr)
                                    7'h00: begin
                                        sens_en         <= wr_data[0];
                                        telem_sel       <= wr_data[1];
                                        stress_sw_trig  <= wr_data[2];
                                        stress_arm      <= wr_data[3];
                                        fifo_clear      <= wr_data[4];
                                        ape_coeff_we    <= wr_data[5];
                                        ff_override_en  <= wr_data[6];
                                        if (wr_data[7]) cal_sticky <= 1'b0;
                                        ff_override_val <= wr_data[15:8];
                                    end
                                    7'h01: begin
                                        stress_amp  <= wr_data[2:0];
                                        stress_dur  <= wr_data[14:3];
                                        stress_ramp <= wr_data[18:15];
                                    end
                                    7'h02: xpp_bias_q12 <= wr_data[15:0];
                                    7'h03: ape_b0_q14   <= wr_data[17:0];
                                    7'h04: ape_b1_q14   <= wr_data[17:0];
                                    7'h05: ape_b2_q14   <= wr_data[17:0];
                                    7'h06: ape_a1_q14   <= wr_data[17:0];
                                    7'h07: ape_a2_q14   <= wr_data[17:0];
                                    7'h0D: ff_gain_q12  <= wr_data[15:0];
                                    default: ;
                                endcase
                            end
                        end
                    end
                    bit_cnt <= bit_cnt + 6'd1;
                end else if (sclk_fall) begin
                    // Drive MISO on falling edge of SCLK for read payload bits 8..31
                    if (!cmd_rw && bit_cnt >= 6'd8 && bit_cnt <= 6'd31) begin
                        spi_miso <= tx_shift[23];
                        tx_shift <= {tx_shift[22:0], 1'b0};
                    end else begin
                        spi_miso <= 1'b0;
                    end
                end
            end
        end
    end
endmodule
