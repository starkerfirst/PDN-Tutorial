// ============================================================================
// Module: spi_master_dual.v
// Target: Digilent Nexys Video (Artix-7 XC7A200T) FPGA Bench Controller
// Purpose:
//   Dual chip-select 24-bit full-duplex SPI master controlling:
//     - target_sel = 0 -> DUT SPI (SPI_CS_N, Mode 0: CPOL=0, CPHA=0)
//     - target_sel = 1 -> TI DAC8562 (DAC_CS_N, Mode 1: CPOL=0, CPHA=1,
//                         data latched by DAC8562 on SCLK falling edge)
// ============================================================================
`timescale 1ns / 1ps

module spi_master_dual #(
    parameter integer SCLK_HALF_DIV = 4  // 100 MHz / (2*4) = 12.5 MHz SCLK
)(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,
    input  wire        target_sel,   // 0 = DUT (Mode 0), 1 = DAC8562 (Mode 1)
    input  wire [23:0] tx_data,
    output reg  [23:0] rx_data,
    output reg         busy,
    output reg         done,
    // Physical SPI bus (FMC-LPC 1.8V)
    output reg         spi_sclk,
    output reg         spi_cs_n,
    output reg         dac_cs_n,
    output reg         spi_mosi,
    input  wire        spi_miso
);

    localparam [1:0] ST_IDLE  = 2'd0;
    localparam [1:0] ST_LEAD  = 2'd1;
    localparam [1:0] ST_SHIFT = 2'd2;
    localparam [1:0] ST_TRAIL = 2'd3;

    reg [1:0]  state;
    reg        latched_target;
    reg [23:0] tx_shift;
    reg [23:0] rx_shift;
    reg [4:0]  bit_idx;
    reg [7:0]  div_cnt;
    reg        phase_hi;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state          <= ST_IDLE;
            latched_target <= 1'b0;
            tx_shift       <= 24'd0;
            rx_shift       <= 24'd0;
            rx_data        <= 24'd0;
            bit_idx        <= 5'd0;
            div_cnt        <= 8'd0;
            phase_hi       <= 1'b0;
            busy           <= 1'b0;
            done           <= 1'b0;
            spi_sclk       <= 1'b0;
            spi_cs_n       <= 1'b1;
            dac_cs_n       <= 1'b1;
            spi_mosi       <= 1'b0;
        end else begin
            done <= 1'b0;
            case (state)
                ST_IDLE: begin
                    spi_sclk <= 1'b0;
                    spi_cs_n <= 1'b1;
                    dac_cs_n <= 1'b1;
                    busy     <= 1'b0;
                    if (start) begin
                        latched_target <= target_sel;
                        tx_shift       <= tx_data;
                        rx_shift       <= 24'd0;
                        bit_idx        <= 5'd23;
                        div_cnt        <= 8'd0;
                        phase_hi       <= 1'b0;
                        busy           <= 1'b1;
                        spi_cs_n       <= target_sel ? 1'b1 : 1'b0;
                        dac_cs_n       <= target_sel ? 1'b0 : 1'b1;
                        spi_mosi       <= tx_data[23];
                        state          <= ST_LEAD;
                    end
                end

                ST_LEAD: begin
                    if (div_cnt == SCLK_HALF_DIV - 1) begin
                        div_cnt  <= 8'd0;
                        phase_hi <= 1'b0;
                        state    <= ST_SHIFT;
                    end else begin
                        div_cnt <= div_cnt + 8'd1;
                    end
                end

                ST_SHIFT: begin
                    if (div_cnt == SCLK_HALF_DIV - 1) begin
                        div_cnt <= 8'd0;
                        if (!phase_hi) begin
                            // Rising edge of SCLK
                            spi_sclk <= 1'b1;
                            phase_hi <= 1'b1;
                            if (!latched_target) begin
                                // Mode 0 (DUT): sample MISO on SCLK rising edge
                                rx_shift <= {rx_shift[22:0], spi_miso};
                            end else begin
                                // Mode 1 (DAC8562): drive MOSI on SCLK rising edge
                                spi_mosi <= tx_shift[bit_idx];
                            end
                        end else begin
                            // Falling edge of SCLK
                            spi_sclk <= 1'b0;
                            phase_hi <= 1'b0;
                            if (latched_target) begin
                                // Mode 1 (DAC8562): DAC latches MOSI on falling edge
                                rx_shift <= {rx_shift[22:0], spi_miso};
                            end
                            if (bit_idx == 5'd0) begin
                                state <= ST_TRAIL;
                            end else begin
                                bit_idx <= bit_idx - 5'd1;
                                if (!latched_target) begin
                                    // Mode 0 (DUT): update MOSI on SCLK falling edge
                                    spi_mosi <= tx_shift[bit_idx - 5'd1];
                                end
                            end
                        end
                    end else begin
                        div_cnt <= div_cnt + 8'd1;
                    end
                end

                ST_TRAIL: begin
                    if (div_cnt == SCLK_HALF_DIV - 1) begin
                        div_cnt  <= 8'd0;
                        spi_cs_n <= 1'b1;
                        dac_cs_n <= 1'b1;
                        rx_data  <= rx_shift;
                        busy     <= 1'b0;
                        done     <= 1'b1;
                        state    <= ST_IDLE;
                    end else begin
                        div_cnt <= div_cnt + 8'd1;
                    end
                end

                default: state <= ST_IDLE;
            endcase
        end
    end

endmodule
