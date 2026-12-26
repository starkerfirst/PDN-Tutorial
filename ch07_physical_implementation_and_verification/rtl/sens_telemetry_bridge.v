// ============================================================================
// Synthesizable Voltage-Sensor FIFO & Source-Synchronous Telemetry Bridge
// VLSI_Shan 28nm AI SoC + Proactive IVR Tapeout (Chapter 07)
//
//   - Captures 8-bit 2-GS/s Ring-Oscillator TDC `sens_code[7:0]` alongside
//     8-bit `ff_code[7:0]` into a 64-entry on-chip circular FIFO (readable
//     via SPI `SENS_FIFO_POP_REG` at 0x0C).
//   - Drives source-synchronous off-chip FMC-LPC telemetry bus:
//       * `sens_data_out[7:0]` (muxed between live `sens_code` and `ff_code`)
//       * `sens_clk_out` (clean 50 MHz divide-by-2 SDR clock; data updates on
//         falling edge phase so FPGA captures on rising edge with full margin).
// ============================================================================
`timescale 1ns/1ps

module sens_telemetry_bridge #(
    parameter integer DEPTH = 64
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        sens_en,
    input  wire        telem_sel,       // 0 = sens_code[7:0], 1 = ff_code[7:0]
    input  wire        capture_en,      // high when capturing into FIFO (e.g. stressor/cal/sens_en)
    input  wire [7:0]  sens_code_in,
    input  wire [7:0]  ff_code_in,
    // SPI FIFO interface
    input  wire        fifo_clear,
    input  wire        fifo_pop,
    output wire [15:0] fifo_rdata,
    output reg  [7:0]  fifo_count,
    output wire        fifo_valid,
    // Source-synchronous off-chip telemetry pads
    output reg  [7:0]  sens_data_out,
    output reg         sens_clk_out
);
    localparam integer AW = 6; // log2(64)

    reg [15:0] mem [0:DEPTH-1];
    reg [AW-1:0] wr_ptr;
    reg [AW-1:0] rd_ptr;

    assign fifo_valid = (fifo_count != 8'd0);
    assign fifo_rdata = fifo_valid ? mem[rd_ptr] : 16'd0;

    wire do_push = sens_en && capture_en && (fifo_count < DEPTH[7:0]);
    wire do_pop  = fifo_pop && fifo_valid;

    integer i;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr_ptr        <= {AW{1'b0}};
            rd_ptr        <= {AW{1'b0}};
            fifo_count    <= 8'd0;
            sens_clk_out  <= 1'b0;
            sens_data_out <= 8'd0;
            for (i = 0; i < DEPTH; i = i + 1) begin
                mem[i] <= 16'd0;
            end
        end else begin
            // Source-sync divide-by-2 telemetry clock & data launch
            sens_clk_out <= ~sens_clk_out;
            if (sens_clk_out == 1'b1) begin
                // Update data as sens_clk_out transitions 1->0 so next 0->1
                // rising edge at FPGA has half-period setup and hold margin
                sens_data_out <= telem_sel ? ff_code_in : sens_code_in;
            end

            // Circular FIFO management
            if (fifo_clear) begin
                wr_ptr     <= {AW{1'b0}};
                rd_ptr     <= {AW{1'b0}};
                fifo_count <= 8'd0;
            end else begin
                if (do_push) begin
                    mem[wr_ptr] <= {ff_code_in, sens_code_in};
                    wr_ptr      <= wr_ptr + {{(AW-1){1'b0}}, 1'b1};
                end
                if (do_pop) begin
                    rd_ptr <= rd_ptr + {{(AW-1){1'b0}}, 1'b1};
                end

                case ({do_push, do_pop})
                    2'b10: fifo_count <= fifo_count + 8'd1;
                    2'b01: fifo_count <= fifo_count - 8'd1;
                    default: fifo_count <= fifo_count;
                endcase
            end
        end
    end
endmodule
