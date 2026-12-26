// ============================================================================
// Module: clk_sync_gen.v
// Target: Digilent Nexys Video (Artix-7 XC7A200T) FPGA Bench Controller
// Purpose:
//   Generates exact phase-locked 100-MHz SoC/xPP/APE clock and 10-MHz IVR
//   switching clock (exact 10:1 integer ratio) with programmable 10-ns step
//   phase offset (phase_sel = 0..9 -> 0..90 ns) for proactive feedforward
//   lead-time characterization on silicon.
// ============================================================================
`timescale 1ns / 1ps

module clk_sync_gen (
    input  wire       clk_100m_in,     // 100-MHz oscillator / MMCM base clock
    input  wire       rst_n,           // Active-low synchronous reset
    input  wire [3:0] phase_sel,       // 0..9 -> 10-MHz phase offset in 10-ns steps
    output wire       clk_100m_dut,    // 100-MHz clock to DUT (FMC LA00_CC_P)
    output reg        clk_10m_dut,     // 10-MHz IVR switching clock (FMC LA00_CC_N)
    output reg        clk_10m_rise,    // 1-cycle 100-MHz strobe on 10-MHz rising edge
    output reg  [3:0] div_cnt          // Current 0..9 phase counter (for trigger alignment)
);

    wire [3:0] phase_clamped = (phase_sel > 4'd9) ? 4'd9 : phase_sel;
    wire [3:0] fall_phase    = (phase_clamped >= 4'd5) ? (phase_clamped - 4'd5) : (phase_clamped + 4'd5);

`ifdef SYNTHESIS
    // On Xilinx Artix-7, forward clk_100m_dut cleanly via ODDR to minimize skew
    ODDR #(
        .DDR_CLK_EDGE("SAME_EDGE"),
        .INIT(1'b0),
        .SRTYPE("SYNC")
    ) u_oddr_clk100 (
        .Q  (clk_100m_dut),
        .C  (clk_100m_in),
        .CE (1'b1),
        .D1 (1'b1),
        .D2 (1'b0),
        .R  (~rst_n),
        .S  (1'b0)
    );
`else
    assign clk_100m_dut = rst_n ? clk_100m_in : 1'b0;
`endif

    always @(posedge clk_100m_in or negedge rst_n) begin
        if (!rst_n) begin
            div_cnt      <= 4'd0;
            clk_10m_dut  <= 1'b0;
            clk_10m_rise <= 1'b0;
        end else begin
            if (div_cnt == 4'd9)
                div_cnt <= 4'd0;
            else
                div_cnt <= div_cnt + 4'd1;

            if (div_cnt == phase_clamped) begin
                clk_10m_dut  <= 1'b1;
                clk_10m_rise <= 1'b1;
            end else if (div_cnt == fall_phase) begin
                clk_10m_dut  <= 1'b0;
                clk_10m_rise <= 1'b0;
            end else begin
                clk_10m_rise <= 1'b0;
            end
        end
    end

endmodule
