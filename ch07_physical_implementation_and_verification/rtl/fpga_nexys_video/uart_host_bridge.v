// ============================================================================
// Module: uart_host_bridge.v
// Target: Digilent Nexys Video (Artix-7 XC7A200T) FPGA Bench Controller
// Purpose:
//   Full-duplex UART host bridge (115200 / 921600 baud, parameterizable) with
//   binary packet framing and CRC-8 (poly 0x07, init 0x00) integrity checking:
//     Request:  [0xAA, 0x55, CMD, LEN_L, LEN_H, PAYLOAD..., CRC8]
//     Response: [0xAA, 0x55, CMD|0x80 (or 0xFF NACK), LEN_L, LEN_H, PAYLOAD..., CRC8]
//   Commands:
//     0x01 PING              -> [0x53, 0x48, 0x01, 0x00] ("SH", v1.0)
//     0x02 SET_CTRL          -> sets {ext_load_en, ape_cal_en, ff_en, ivr_en, rst_n}, phase_sel, step_width
//     0x03 GET_STATUS        -> returns status, ctrl, phase, cap_count, ab_state
//     0x04 SPI_DUT_XFER      -> 24-bit Mode-0 SPI transfer to DUT
//     0x05 SPI_DAC_WRITE     -> 24-bit Mode-1 SPI frame to TI DAC8562
//     0x06 ARM_TRIG_SINGLE   -> phase-aligned single load-step capture
//     0x07 RUN_AB_DROOP      -> hardware A/B sweep (FF=0 Bank A -> FF=1 Bank B)
//     0x08 READ_BRAM         -> stream up to 4096 bytes from sensor capture BRAM
// ============================================================================
`timescale 1ns / 1ps

module uart_host_bridge #(
    parameter integer CLKS_PER_BIT = 108  // 100 MHz / 921600 baud ~ 108.5 (override in sim)
)(
    input  wire        clk,
    input  wire        rst_n,
    // Physical USB-UART pins (Nexys Video FT2232H)
    input  wire        uart_rx,
    output reg         uart_tx,
    // Control register outputs
    output reg         dut_rst_n,
    output reg         dut_ivr_en,
    output reg         reg_ff_en,
    output reg         dut_ape_cal_en,
    output reg         ext_load_en,
    output reg  [3:0]  phase_sel,
    output reg  [15:0] step_width_cycles,
    // Status inputs from DUT / board / sequencer
    input  wire        dut_pgood,
    input  wire        dut_soc_busy,
    input  wire        cal_seen_latch,
    input  wire        vadj_ok,
    input  wire        seq_busy,
    input  wire        seq_done,
    input  wire        cap_done,
    input  wire [2:0]  ab_state_dbg,
    input  wire [11:0] trig_addr_a,
    input  wire [11:0] trig_addr_b,
    // Dual SPI master interface
    output reg         spi_start,
    output reg         spi_target_sel,
    output reg  [23:0] spi_tx_data,
    input  wire [23:0] spi_rx_data,
    input  wire        spi_done,
    // Bench sequencer trigger interface
    output reg         seq_start_single,
    output reg         seq_start_ab,
    output reg  [11:0] seq_pre_trig,
    output reg  [11:0] seq_total_samples,
    // BRAM readback interface
    output reg  [11:0] bram_rd_addr,
    input  wire [7:0]  bram_rd_data
);

    // ========================================================================
    // CRC-8 (x^8 + x^2 + x + 1, poly = 0x07) combinational next-byte function
    // ========================================================================
    function [7:0] crc8_next;
        input [7:0] crc_in;
        input [7:0] data_in;
        reg   [7:0] c;
        integer     k;
        begin
            c = crc_in ^ data_in;
            for (k = 0; k < 8; k = k + 1) begin
                if (c[7])
                    c = {c[6:0], 1'b0} ^ 8'h07;
                else
                    c = {c[6:0], 1'b0};
            end
            crc8_next = c;
        end
    endfunction

    // ========================================================================
    // 1. UART Receiver (8N1, mid-bit sampling with 2-FF input sync)
    // ========================================================================
    reg [1:0]  rx_sync;
    reg [1:0]  rx_st;
    reg [15:0] rx_clk_cnt;
    reg [2:0]  rx_bit_idx;
    reg [7:0]  rx_shift;
    reg [7:0]  rx_byte;
    reg        rx_valid;

    localparam [1:0] RX_IDLE  = 2'd0;
    localparam [1:0] RX_START = 2'd1;
    localparam [1:0] RX_DATA  = 2'd2;
    localparam [1:0] RX_STOP  = 2'd3;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_sync    <= 2'b11;
            rx_st      <= RX_IDLE;
            rx_clk_cnt <= 16'd0;
            rx_bit_idx <= 3'd0;
            rx_shift   <= 8'd0;
            rx_byte    <= 8'd0;
            rx_valid   <= 1'b0;
        end else begin
            rx_sync  <= {rx_sync[0], uart_rx};
            rx_valid <= 1'b0;
            case (rx_st)
                RX_IDLE: begin
                    if (!rx_sync[1]) begin
                        rx_clk_cnt <= 16'd0;
                        rx_st      <= RX_START;
                    end
                end
                RX_START: begin
                    if (rx_clk_cnt == (CLKS_PER_BIT / 2) - 1) begin
                        if (!rx_sync[1]) begin
                            rx_clk_cnt <= 16'd0;
                            rx_bit_idx <= 3'd0;
                            rx_st      <= RX_DATA;
                        end else begin
                            rx_st <= RX_IDLE;
                        end
                    end else begin
                        rx_clk_cnt <= rx_clk_cnt + 16'd1;
                    end
                end
                RX_DATA: begin
                    if (rx_clk_cnt == CLKS_PER_BIT - 1) begin
                        rx_clk_cnt          <= 16'd0;
                        rx_shift[rx_bit_idx] <= rx_sync[1];
                        if (rx_bit_idx == 3'd7)
                            rx_st <= RX_STOP;
                        else
                            rx_bit_idx <= rx_bit_idx + 3'd1;
                    end else begin
                        rx_clk_cnt <= rx_clk_cnt + 16'd1;
                    end
                end
                RX_STOP: begin
                    if (rx_clk_cnt == CLKS_PER_BIT - 1) begin
                        rx_byte  <= rx_shift;
                        rx_valid <= 1'b1;
                        rx_st    <= RX_IDLE;
                    end else begin
                        rx_clk_cnt <= rx_clk_cnt + 16'd1;
                    end
                end
            endcase
        end
    end

    // ========================================================================
    // 2. UART Transmitter (8N1)
    // ========================================================================
    reg [1:0]  tx_st;
    reg [15:0] tx_clk_cnt;
    reg [2:0]  tx_bit_idx;
    reg [7:0]  tx_shift;
    reg        tx_send;
    reg [7:0]  tx_byte_in;
    wire       tx_busy = (tx_st != 2'd0);

    localparam [1:0] TX_IDLE  = 2'd0;
    localparam [1:0] TX_START = 2'd1;
    localparam [1:0] TX_DATA  = 2'd2;
    localparam [1:0] TX_STOP  = 2'd3;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_st      <= TX_IDLE;
            tx_clk_cnt <= 16'd0;
            tx_bit_idx <= 3'd0;
            tx_shift   <= 8'd0;
            uart_tx    <= 1'b1;
        end else begin
            case (tx_st)
                TX_IDLE: begin
                    uart_tx <= 1'b1;
                    if (tx_send) begin
                        tx_shift   <= tx_byte_in;
                        tx_clk_cnt <= 16'd0;
                        uart_tx    <= 1'b0; // Start bit
                        tx_st      <= TX_START;
                    end
                end
                TX_START: begin
                    if (tx_clk_cnt == CLKS_PER_BIT - 1) begin
                        tx_clk_cnt <= 16'd0;
                        tx_bit_idx <= 3'd0;
                        uart_tx    <= tx_shift[0];
                        tx_st      <= TX_DATA;
                    end else begin
                        tx_clk_cnt <= tx_clk_cnt + 16'd1;
                    end
                end
                TX_DATA: begin
                    if (tx_clk_cnt == CLKS_PER_BIT - 1) begin
                        tx_clk_cnt <= 16'd0;
                        if (tx_bit_idx == 3'd7) begin
                            uart_tx <= 1'b1; // Stop bit
                            tx_st   <= TX_STOP;
                        end else begin
                            tx_bit_idx <= tx_bit_idx + 3'd1;
                            uart_tx    <= tx_shift[tx_bit_idx + 3'd1];
                        end
                    end else begin
                        tx_clk_cnt <= tx_clk_cnt + 16'd1;
                    end
                end
                TX_STOP: begin
                    if (tx_clk_cnt == CLKS_PER_BIT - 1) begin
                        tx_st <= TX_IDLE;
                    end else begin
                        tx_clk_cnt <= tx_clk_cnt + 16'd1;
                    end
                end
            endcase
        end
    end

    // ========================================================================
    // 3. Binary Packet Parser, Command Executor & Response Framer
    // ========================================================================
    localparam [7:0] SYNC0 = 8'hAA;
    localparam [7:0] SYNC1 = 8'h55;

    localparam [7:0] CMD_PING            = 8'h01;
    localparam [7:0] CMD_SET_CTRL        = 8'h02;
    localparam [7:0] CMD_GET_STATUS      = 8'h03;
    localparam [7:0] CMD_SPI_DUT_XFER    = 8'h04;
    localparam [7:0] CMD_SPI_DAC_WRITE   = 8'h05;
    localparam [7:0] CMD_ARM_TRIG_SINGLE = 8'h06;
    localparam [7:0] CMD_RUN_AB_DROOP    = 8'h07;
    localparam [7:0] CMD_READ_BRAM       = 8'h08;
    localparam [7:0] RSP_NACK            = 8'hFF;

    localparam [3:0] PK_SYNC0     = 4'd0;
    localparam [3:0] PK_SYNC1     = 4'd1;
    localparam [3:0] PK_CMD       = 4'd2;
    localparam [3:0] PK_LEN_L     = 4'd3;
    localparam [3:0] PK_LEN_H     = 4'd4;
    localparam [3:0] PK_PAYLOAD   = 4'd5;
    localparam [3:0] PK_CRC       = 4'd6;
    localparam [3:0] PK_EXEC      = 4'd7;
    localparam [3:0] PK_WAIT_SPI  = 4'd8;
    localparam [3:0] PK_WAIT_SEQ  = 4'd9;
    localparam [3:0] PK_TX_HDR    = 4'd10;
    localparam [3:0] PK_TX_PAY    = 4'd11;
    localparam [3:0] PK_TX_BRAM_R = 4'd12;
    localparam [3:0] PK_TX_CRC    = 4'd13;
    localparam [3:0] PK_TX_WAIT   = 4'd14;

    reg [3:0]  pk_st;
    reg [3:0]  tx_ret_st;
    reg [7:0]  rx_cmd;
    reg [15:0] rx_len;
    reg [15:0] rx_cnt;
    reg [7:0]  rx_crc;
    reg [7:0]  rx_pay [0:7];

    reg [7:0]  rsp_cmd;
    reg [15:0] rsp_len;
    reg [15:0] rsp_idx;
    reg [7:0]  rsp_crc;
    reg [7:0]  rsp_buf [0:7];
    reg [2:0]  hdr_idx;
    reg        rsp_from_bram;
    reg [11:0] bram_cur_addr;
    reg [15:0] last_cap_count;
    reg        ab_done_flag;

    wire [7:0] status_byte = {1'b0, vadj_ok, ab_done_flag, cap_done, seq_busy, cal_seen_latch, dut_soc_busy, dut_pgood};
    wire [7:0] ctrl_byte   = {3'd0, ext_load_en, dut_ape_cal_en, reg_ff_en, dut_ivr_en, dut_rst_n};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pk_st             <= PK_SYNC0;
            tx_ret_st         <= PK_SYNC0;
            rx_cmd            <= 8'd0;
            rx_len            <= 16'd0;
            rx_cnt            <= 16'd0;
            rx_crc            <= 8'd0;
            rsp_cmd           <= 8'd0;
            rsp_len           <= 16'd0;
            rsp_idx           <= 16'd0;
            rsp_crc           <= 8'd0;
            hdr_idx           <= 3'd0;
            rsp_from_bram     <= 1'b0;
            bram_cur_addr     <= 12'd0;
            bram_rd_addr      <= 12'd0;
            last_cap_count    <= 16'd0;
            ab_done_flag      <= 1'b0;
            tx_send           <= 1'b0;
            tx_byte_in        <= 8'd0;
            dut_rst_n         <= 1'b1;
            dut_ivr_en        <= 1'b0;
            reg_ff_en         <= 1'b0;
            dut_ape_cal_en    <= 1'b0;
            ext_load_en       <= 1'b0;
            phase_sel         <= 4'd0;
            step_width_cycles <= 16'd16;
            spi_start         <= 1'b0;
            spi_target_sel    <= 1'b0;
            spi_tx_data       <= 24'd0;
            seq_start_single  <= 1'b0;
            seq_start_ab      <= 1'b0;
            seq_pre_trig      <= 12'd16;
            seq_total_samples <= 12'd128;
        end else begin
            tx_send          <= 1'b0;
            spi_start        <= 1'b0;
            seq_start_single <= 1'b0;
            seq_start_ab     <= 1'b0;

            case (pk_st)
                PK_SYNC0: begin
                    if (rx_valid && rx_byte == SYNC0)
                        pk_st <= PK_SYNC1;
                end

                PK_SYNC1: begin
                    if (rx_valid) begin
                        if (rx_byte == SYNC1)
                            pk_st <= PK_CMD;
                        else if (rx_byte != SYNC0)
                            pk_st <= PK_SYNC0;
                    end
                end

                PK_CMD: begin
                    if (rx_valid) begin
                        rx_cmd <= rx_byte;
                        rx_crc <= crc8_next(8'h00, rx_byte);
                        pk_st  <= PK_LEN_L;
                    end
                end

                PK_LEN_L: begin
                    if (rx_valid) begin
                        rx_len[7:0] <= rx_byte;
                        rx_crc      <= crc8_next(rx_crc, rx_byte);
                        pk_st       <= PK_LEN_H;
                    end
                end

                PK_LEN_H: begin
                    if (rx_valid) begin
                        rx_len[15:8] <= rx_byte;
                        rx_crc       <= crc8_next(rx_crc, rx_byte);
                        rx_cnt       <= 16'd0;
                        if ({rx_byte, rx_len[7:0]} == 16'd0)
                            pk_st <= PK_CRC;
                        else
                            pk_st <= PK_PAYLOAD;
                    end
                end

                PK_PAYLOAD: begin
                    if (rx_valid) begin
                        if (rx_cnt < 16'd8)
                            rx_pay[rx_cnt[2:0]] <= rx_byte;
                        rx_crc <= crc8_next(rx_crc, rx_byte);
                        if (rx_cnt + 16'd1 >= rx_len)
                            pk_st <= PK_CRC;
                        else
                            rx_cnt <= rx_cnt + 16'd1;
                    end
                end

                PK_CRC: begin
                    if (rx_valid) begin
                        if (rx_byte != rx_crc) begin
                            // CRC mismatch -> send NACK (err_code = 0x01)
                            rsp_cmd       <= RSP_NACK;
                            rsp_len       <= 16'd1;
                            rsp_buf[0]    <= 8'h01;
                            rsp_from_bram <= 1'b0;
                            hdr_idx       <= 3'd0;
                            rsp_crc       <= 8'h00;
                            pk_st         <= PK_TX_HDR;
                        end else begin
                            pk_st <= PK_EXEC;
                        end
                    end
                end

                PK_EXEC: begin
                    rsp_from_bram <= 1'b0;
                    hdr_idx       <= 3'd0;
                    rsp_crc       <= 8'h00;
                    case (rx_cmd)
                        CMD_PING: begin
                            rsp_cmd    <= CMD_PING | 8'h80;
                            rsp_len    <= 16'd4;
                            rsp_buf[0] <= 8'h53; // 'S'
                            rsp_buf[1] <= 8'h48; // 'H'
                            rsp_buf[2] <= 8'h01; // Major v1
                            rsp_buf[3] <= 8'h00; // Minor v0
                            pk_st      <= PK_TX_HDR;
                        end

                        CMD_SET_CTRL: begin
                            dut_rst_n         <= rx_pay[0][0];
                            dut_ivr_en        <= rx_pay[0][1];
                            reg_ff_en         <= rx_pay[0][2];
                            dut_ape_cal_en    <= rx_pay[0][3];
                            ext_load_en       <= rx_pay[0][4];
                            phase_sel         <= rx_pay[1][3:0];
                            step_width_cycles <= {rx_pay[3], rx_pay[2]};
                            rsp_cmd           <= CMD_SET_CTRL | 8'h80;
                            rsp_len           <= 16'd1;
                            rsp_buf[0]        <= status_byte;
                            pk_st             <= PK_TX_HDR;
                        end

                        CMD_GET_STATUS: begin
                            rsp_cmd    <= CMD_GET_STATUS | 8'h80;
                            rsp_len    <= 16'd6;
                            rsp_buf[0] <= status_byte;
                            rsp_buf[1] <= ctrl_byte;
                            rsp_buf[2] <= {4'd0, phase_sel};
                            rsp_buf[3] <= last_cap_count[7:0];
                            rsp_buf[4] <= last_cap_count[15:8];
                            rsp_buf[5] <= {5'd0, ab_state_dbg};
                            pk_st      <= PK_TX_HDR;
                        end

                        CMD_SPI_DUT_XFER: begin
                            spi_target_sel <= 1'b0;
                            spi_tx_data    <= {rx_pay[0], rx_pay[1], rx_pay[2]};
                            spi_start      <= 1'b1;
                            pk_st          <= PK_WAIT_SPI;
                        end

                        CMD_SPI_DAC_WRITE: begin
                            spi_target_sel <= 1'b1;
                            spi_tx_data    <= {rx_pay[0], rx_pay[1], rx_pay[2]};
                            spi_start      <= 1'b1;
                            pk_st          <= PK_WAIT_SPI;
                        end

                        CMD_ARM_TRIG_SINGLE: begin
                            seq_pre_trig      <= {rx_pay[1][3:0], rx_pay[0]};
                            seq_total_samples <= {rx_pay[3][3:0], rx_pay[2]};
                            last_cap_count    <= {4'd0, rx_pay[3][3:0], rx_pay[2]};
                            ab_done_flag      <= 1'b0;
                            seq_start_single  <= 1'b1;
                            pk_st             <= PK_WAIT_SEQ;
                        end

                        CMD_RUN_AB_DROOP: begin
                            seq_pre_trig      <= {rx_pay[1][3:0], rx_pay[0]};
                            seq_total_samples <= {rx_pay[3][3:0], rx_pay[2]};
                            last_cap_count    <= {4'd0, rx_pay[3][3:0], rx_pay[2]};
                            ab_done_flag      <= 1'b0;
                            seq_start_ab      <= 1'b1;
                            pk_st             <= PK_WAIT_SEQ;
                        end

                        CMD_READ_BRAM: begin
                            bram_cur_addr <= {rx_pay[1][3:0], rx_pay[0]};
                            bram_rd_addr  <= {rx_pay[1][3:0], rx_pay[0]};
                            rsp_cmd       <= CMD_READ_BRAM | 8'h80;
                            rsp_len       <= {rx_pay[3], rx_pay[2]};
                            rsp_from_bram <= 1'b1;
                            pk_st         <= PK_TX_HDR;
                        end

                        default: begin
                            rsp_cmd    <= RSP_NACK;
                            rsp_len    <= 16'd1;
                            rsp_buf[0] <= 8'h02; // UNKNOWN_CMD
                            pk_st      <= PK_TX_HDR;
                        end
                    endcase
                end

                PK_WAIT_SPI: begin
                    if (spi_done) begin
                        rsp_cmd <= rx_cmd | 8'h80;
                        if (rx_cmd == CMD_SPI_DUT_XFER) begin
                            rsp_len    <= 16'd3;
                            rsp_buf[0] <= spi_rx_data[23:16];
                            rsp_buf[1] <= spi_rx_data[15:8];
                            rsp_buf[2] <= spi_rx_data[7:0];
                        end else begin
                            rsp_len    <= 16'd1;
                            rsp_buf[0] <= 8'h00;
                        end
                        hdr_idx <= 3'd0;
                        rsp_crc <= 8'h00;
                        pk_st   <= PK_TX_HDR;
                    end
                end

                PK_WAIT_SEQ: begin
                    if (seq_done) begin
                        rsp_cmd <= rx_cmd | 8'h80;
                        if (rx_cmd == CMD_RUN_AB_DROOP) begin
                            ab_done_flag <= 1'b1;
                            rsp_len      <= 16'd4;
                            rsp_buf[0]   <= trig_addr_a[7:0];
                            rsp_buf[1]   <= {4'd0, trig_addr_a[11:8]};
                            rsp_buf[2]   <= trig_addr_b[7:0];
                            rsp_buf[3]   <= {4'd0, trig_addr_b[11:8]};
                        end else begin
                            rsp_len    <= 16'd2;
                            rsp_buf[0] <= trig_addr_a[7:0];
                            rsp_buf[1] <= {4'd0, trig_addr_a[11:8]};
                        end
                        hdr_idx <= 3'd0;
                        rsp_crc <= 8'h00;
                        pk_st   <= PK_TX_HDR;
                    end
                end

                PK_TX_HDR: begin
                    if (!tx_busy) begin
                        case (hdr_idx)
                            3'd0: begin tx_byte_in <= SYNC0;        tx_send <= 1'b1; hdr_idx <= 3'd1; tx_ret_st <= PK_TX_HDR; pk_st <= PK_TX_WAIT; end
                            3'd1: begin tx_byte_in <= SYNC1;        tx_send <= 1'b1; hdr_idx <= 3'd2; tx_ret_st <= PK_TX_HDR; pk_st <= PK_TX_WAIT; end
                            3'd2: begin tx_byte_in <= rsp_cmd;      tx_send <= 1'b1; rsp_crc <= crc8_next(8'h00, rsp_cmd); hdr_idx <= 3'd3; tx_ret_st <= PK_TX_HDR; pk_st <= PK_TX_WAIT; end
                            3'd3: begin tx_byte_in <= rsp_len[7:0]; tx_send <= 1'b1; rsp_crc <= crc8_next(rsp_crc, rsp_len[7:0]); hdr_idx <= 3'd4; tx_ret_st <= PK_TX_HDR; pk_st <= PK_TX_WAIT; end
                            3'd4: begin
                                tx_byte_in <= rsp_len[15:8];
                                tx_send    <= 1'b1;
                                rsp_crc    <= crc8_next(rsp_crc, rsp_len[15:8]);
                                rsp_idx    <= 16'd0;
                                if (rsp_len == 16'd0)
                                    tx_ret_st <= PK_TX_CRC;
                                else if (rsp_from_bram)
                                    tx_ret_st <= PK_TX_BRAM_R;
                                else
                                    tx_ret_st <= PK_TX_PAY;
                                pk_st <= PK_TX_WAIT;
                            end
                            default: pk_st <= PK_SYNC0;
                        endcase
                    end
                end

                PK_TX_PAY: begin
                    if (!tx_busy) begin
                        tx_byte_in <= rsp_buf[rsp_idx[2:0]];
                        tx_send    <= 1'b1;
                        rsp_crc    <= crc8_next(rsp_crc, rsp_buf[rsp_idx[2:0]]);
                        if (rsp_idx + 16'd1 >= rsp_len)
                            tx_ret_st <= PK_TX_CRC;
                        else begin
                            rsp_idx   <= rsp_idx + 16'd1;
                            tx_ret_st <= PK_TX_PAY;
                        end
                        pk_st <= PK_TX_WAIT;
                    end
                end

                PK_TX_BRAM_R: begin
                    // 1-cycle BRAM synchronous read setup -> transmit byte
                    if (!tx_busy) begin
                        tx_byte_in    <= bram_rd_data;
                        tx_send       <= 1'b1;
                        rsp_crc       <= crc8_next(rsp_crc, bram_rd_data);
                        bram_cur_addr <= bram_cur_addr + 12'd1;
                        bram_rd_addr  <= bram_cur_addr + 12'd1;
                        if (rsp_idx + 16'd1 >= rsp_len)
                            tx_ret_st <= PK_TX_CRC;
                        else begin
                            rsp_idx   <= rsp_idx + 16'd1;
                            tx_ret_st <= PK_TX_BRAM_R;
                        end
                        pk_st <= PK_TX_WAIT;
                    end
                end

                PK_TX_CRC: begin
                    if (!tx_busy) begin
                        tx_byte_in <= rsp_crc;
                        tx_send    <= 1'b1;
                        tx_ret_st  <= PK_SYNC0;
                        pk_st      <= PK_TX_WAIT;
                    end
                end

                PK_TX_WAIT: begin
                    // Wait 1 cycle for tx_busy to assert, then wait until byte completes
                    if (!tx_send && !tx_busy)
                        pk_st <= tx_ret_st;
                end

                default: pk_st <= PK_SYNC0;
            endcase
        end
    end

endmodule
