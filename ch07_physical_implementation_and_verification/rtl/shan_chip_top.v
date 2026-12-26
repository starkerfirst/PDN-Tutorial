// ============================================================================
// Top-Level Chip Assembly: shan_chip_top (2.0 x 2.0 mm QFN-64, 28nm HPC+)
// Integrates:
//   - shan_soc_core   : RV64IMAC Rocket + 8x8 INT8 Gemmini + 15 Hard SRAMs
//                       + xPP (78-TD) + APE (Q2.14 IIR + Cal FSM) + 8-Bank Stressor
//   - shan_ivr_macro  : Custom 1380 x 700 um 10-MHz Proactive IVR + 2-GS/s TDC Sensor
//   - 64 QFN-64 IOs   : 1.8V/0.9V Hybrid Digital & Analog IO Ring + 2x Domain Cuts
// ============================================================================
`timescale 1ns/1ps

module shan_chip_top (
    // Analog & IVR Power-Stage Signal Pads (South & East Analog Domain)
    inout        SW_DIE,          // Pins 5-8  (4x paralleled IVR switching node)
    inout        VO_FB_K,         // Pin  15   (Kelvin remote sense of V_O at C_O)
    inout        VREF_IN,         // Pin  21   (0.7-1.3V DVFS reference input)
    inout        IBIAS_IN,        // Pin  22   (20 uA master bias reference)
    inout        VC_MON,          // Pin  25   (Type-II OTA compensation monitor)
    inout        VFF_EXT_OVR,     // Pin  26   (External analog FF override)

    // East Edge Digital Clocks & IVR/APE Control (Pins 27-32)
    input        CLK_10M_IN,      // Pin  27   (10 MHz IVR switching clock)
    input        CLK_100M_IN,     // Pin  28   (100 MHz nom / 200 MHz signoff SoC clock)
    input        IVR_EN,          // Pin  29   (IVR enable)
    input        FF_EN,           // Pin  30   (Proactive feedforward enable)
    input        APE_CAL_EN,      // Pin  31   (APE calibration enable)
    output       PGOOD_OUT,       // Pin  32   (Power-good status output)

    // North Edge Host Control & Debug (Pins 37-48, FMC-LPC 1.8V)
    input        RST_N,           // Pin  37   (Active-low asynchronous reset)
    input        SPI_SCLK,        // Pin  38   (SPI Mode-0 clock)
    input        SPI_CS_N,        // Pin  39   (SPI chip-select active-low)
    input        SPI_MOSI,        // Pin  40   (SPI master-out slave-in)
    output       SPI_MISO,        // Pin  41   (SPI master-in slave-out)
    input        JTAG_TCK,        // Pin  42   (JTAG clock)
    input        JTAG_TMS,        // Pin  43   (JTAG mode select)
    input        JTAG_TDI,        // Pin  44   (JTAG data in)
    output       JTAG_TDO,        // Pin  45   (JTAG data out)
    output       UART_TX,         // Pin  46   (UART transmit)
    input        UART_RX,         // Pin  47   (UART receive)
    input        STRESS_TRIG_IN,  // Pin  48   (External 8-bank stressor trigger)

    // West Edge High-Speed Source-Sync Telemetry (Pins 53-64, FMC-LPC 1.8V)
    output [7:0] SENS_DATA,       // Pins 53-60 (8-bit voltage sensor / xPP telemetry)
    output       SENS_CLK_OUT,    // Pin  61   (Source-synchronous telemetry clock)
    output       CAL_TRIG_OUT,    // Pin  62   (APE calibration trigger pulse)
    output       PWM_MON_OUT,     // Pin  63   (10-MHz IVR PWM monitor output)
    output       SOC_BUSY_OUT     // Pin  64   (Rocket/Gemmini active burst marker)
);

    wire       clk_100m_core, clk_10m_core, rst_n_core;
    wire       ivr_en_core, ff_en_core, ape_cal_en_core, pgood_out_core;
    wire       stress_trig_core;
    wire       spi_sclk_core, spi_cs_n_core, spi_mosi_core, spi_miso_core;
    wire       jtag_tck_core, jtag_tms_core, jtag_tdi_core, jtag_tdo_core;
    wire       uart_tx_core, uart_rx_core;
    wire [7:0] sens_data_core;
    wire       sens_clk_core, cal_trig_core, pwm_mon_out_core, soc_busy_core;

    wire       ivr_clk_10m, ivr_en, ivr_ff_en;
    wire [7:0] ivr_ff_code;
    wire       ivr_sens_en, ivr_sens_clk_ref;
    wire       ivr_ov_flag, ivr_uv_flag, ivr_fast_slope, ivr_pwm_mon, ivr_pgood;
    wire [7:0] ivr_sens_code;

    shan_soc_core u_soc_core (
        .clk_100m_in    (clk_100m_core),
        .clk_10m_in     (clk_10m_core),
        .rst_n          (rst_n_core),
        .ivr_en_in      (ivr_en_core),
        .ff_en_in       (ff_en_core),
        .ape_cal_en_in  (ape_cal_en_core),
        .pgood_out      (pgood_out_core),
        .stress_trig_in (stress_trig_core),
        .spi_sclk       (spi_sclk_core),
        .spi_cs_n       (spi_cs_n_core),
        .spi_mosi       (spi_mosi_core),
        .spi_miso       (spi_miso_core),
        .jtag_tck       (jtag_tck_core),
        .jtag_tms       (jtag_tms_core),
        .jtag_tdi       (jtag_tdi_core),
        .jtag_tdo       (jtag_tdo_core),
        .uart_tx        (uart_tx_core),
        .uart_rx        (uart_rx_core),
        .sens_data_out  (sens_data_core),
        .sens_clk_out   (sens_clk_core),
        .cal_trig_out   (cal_trig_core),
        .pwm_mon_out    (pwm_mon_out_core),
        .soc_busy_out   (soc_busy_core),
        .ivr_clk_10m    (ivr_clk_10m),
        .ivr_en         (ivr_en),
        .ivr_ff_en      (ivr_ff_en),
        .ff_code        (ivr_ff_code),
        .sens_en        (ivr_sens_en),
        .sens_clk_ref   (ivr_sens_clk_ref),
        .ov_flag        (ivr_ov_flag),
        .uv_flag        (ivr_uv_flag),
        .fast_slope     (ivr_fast_slope),
        .pwm_mon        (ivr_pwm_mon),
        .pgood          (ivr_pgood),
        .sens_code      (ivr_sens_code)
    );

    shan_ivr_macro u_ivr_macro (
        .SW_DIE       (SW_DIE),
        .VO_FB_K      (VO_FB_K),
        .VREF_IN      (VREF_IN),
        .IBIAS_IN     (IBIAS_IN),
        .VC_MON       (VC_MON),
        .VFF_EXT_OVR  (VFF_EXT_OVR),
        .CLK_10M      (ivr_clk_10m),
        .IVR_EN       (ivr_en),
        .FF_EN        (ivr_ff_en),
        .FF0          (ivr_ff_code[0]),
        .FF1          (ivr_ff_code[1]),
        .FF2          (ivr_ff_code[2]),
        .FF3          (ivr_ff_code[3]),
        .FF4          (ivr_ff_code[4]),
        .FF5          (ivr_ff_code[5]),
        .FF6          (ivr_ff_code[6]),
        .FF7          (ivr_ff_code[7]),
        .SENS_EN      (ivr_sens_en),
        .SENS_CLK_REF (ivr_sens_clk_ref),
        .OV_FLAG      (ivr_ov_flag),
        .UV_FLAG      (ivr_uv_flag),
        .FAST_SLOPE   (ivr_fast_slope),
        .PWM_MON      (ivr_pwm_mon),
        .PGOOD        (ivr_pgood),
        .OSC_OUT      (),
        .SC0          (ivr_sens_code[0]),
        .SC1          (ivr_sens_code[1]),
        .SC2          (ivr_sens_code[2]),
        .SC3          (ivr_sens_code[3]),
        .SC4          (ivr_sens_code[4]),
        .SC5          (ivr_sens_code[5]),
        .SC6          (ivr_sens_code[6]),
        .SC7          (ivr_sens_code[7])
    );

    // ------------------------------------------------------------------------
    // 64 QFN-64 Perimeter IO Ring (NDA-Safe Generic 28nm 1.8V/0.9V IO Template)
    // In local foundry tapeout ($TAPEOUT_WORK/pnr/), each generic IO cell maps
    // 1-to-1 to the site's 28nm 1.8V/0.9V analog/digital IO library cell.
    // ------------------------------------------------------------------------
    // South Edge (Pins 1-16, Analog/Power Domain)
    IO_PWR_IVR_V  u_pad_pvdd18_0 ();
    IO_PWR_IVR_V  u_pad_pvdd18_1 ();
    IO_PWR_IVR_V  u_pad_pvdd18_2 ();
    IO_PWR_IVR_V  u_pad_pvdd18_3 ();
    IO_ANA_BOND_V u_pad_sw_0 (.AIO(SW_DIE));
    IO_ANA_BOND_V u_pad_sw_1 (.AIO(SW_DIE));
    IO_ANA_BOND_V u_pad_sw_2 (.AIO(SW_DIE));
    IO_ANA_BOND_V u_pad_sw_3 (.AIO(SW_DIE));
    IO_GND_IVR_V  u_pad_pgnd_0 ();
    IO_GND_IVR_V  u_pad_pgnd_1 ();
    IO_GND_IVR_V  u_pad_pgnd_2 ();
    IO_GND_IVR_V  u_pad_pgnd_3 ();
    IO_PWR_IVR_V  u_pad_vdd_core_ext_0 ();
    IO_PWR_IVR_V  u_pad_vdd_core_ext_1 ();
    IO_ANA_BOND_V u_pad_vo_fb_k (.AIO(VO_FB_K));
    IO_GND_IVR_V  u_pad_pgnd_k ();

    // East Edge (Pins 17-26 Analog | Domain Cut | Pins 27-32 Digital)
    IO_PWR_ANA18_H u_pad_avdd18 ();
    IO_GND_ANA18_H u_pad_avss18 ();
    IO_PWR_ANA09_H u_pad_avdd09 ();
    IO_GND_ANA09_H u_pad_avss09 ();
    IO_ANA_BOND_H  u_pad_vref_in (.AIO(VREF_IN));
    IO_ANA_BOND_H  u_pad_ibias_in (.AIO(IBIAS_IN));
    IO_PWR_ANA09_H u_pad_v_core_sns_k ();
    IO_GND_ANA09_H u_pad_vss_core_sns_k ();
    IO_ANA_BOND_H  u_pad_vc_mon (.AIO(VC_MON));
    IO_ANA_BOND_H  u_pad_vff_ext_ovr (.AIO(VFF_EXT_OVR));
    IO_DOMAIN_CUT  u_prcut_east ();
    IO_DIG18_PD_H  u_pad_clk_10m_in   (.I(1'b0), .OEN(1'b1), .REN(1'b1), .PAD(CLK_10M_IN),  .C(clk_10m_core));
    IO_DIG18_PD_H  u_pad_clk_100m_in  (.I(1'b0), .OEN(1'b1), .REN(1'b1), .PAD(CLK_100M_IN), .C(clk_100m_core));
    IO_DIG18_PD_H  u_pad_ivr_en       (.I(1'b0), .OEN(1'b1), .REN(1'b0), .PAD(IVR_EN),      .C(ivr_en_core));
    IO_DIG18_PD_H  u_pad_ff_en        (.I(1'b0), .OEN(1'b1), .REN(1'b0), .PAD(FF_EN),       .C(ff_en_core));
    IO_DIG18_PD_H  u_pad_ape_cal_en   (.I(1'b0), .OEN(1'b1), .REN(1'b0), .PAD(APE_CAL_EN),  .C(ape_cal_en_core));
    IO_DIG18_PD_H  u_pad_pgood_out    (.I(pgood_out_core), .OEN(1'b0), .REN(1'b1), .PAD(PGOOD_OUT), .C());

    // North Edge (Pins 33-48 Digital)
    IO_PWR_CORE_V   u_pad_vdd_core_n ();
    IO_GND_CORE_V   u_pad_vss_core_n ();
    IO_PWR_IO18_POC u_pad_vddio_18_n ();
    IO_GND_IO18_V   u_pad_vssio_n    ();
    IO_DIG18_PU_SMT u_pad_rst_n          (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(RST_N),          .C(rst_n_core));
    IO_DIG18_PD_SMT u_pad_spi_sclk       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(SPI_SCLK),       .C(spi_sclk_core));
    IO_DIG18_PU_V   u_pad_spi_cs_n       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(SPI_CS_N),       .C(spi_cs_n_core));
    IO_DIG18_PD_V   u_pad_spi_mosi       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(SPI_MOSI),       .C(spi_mosi_core));
    IO_DIG18_PD_V   u_pad_spi_miso       (.I(spi_miso_core), .OEN(1'b0), .REN(1'b1), .PAD(SPI_MISO),       .C());
    IO_DIG18_PD_SMT u_pad_jtag_tck       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(JTAG_TCK),       .C(jtag_tck_core));
    IO_DIG18_PU_V   u_pad_jtag_tms       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(JTAG_TMS),       .C(jtag_tms_core));
    IO_DIG18_PD_V   u_pad_jtag_tdi       (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(JTAG_TDI),       .C(jtag_tdi_core));
    IO_DIG18_PD_V   u_pad_jtag_tdo       (.I(jtag_tdo_core), .OEN(1'b0), .REN(1'b1), .PAD(JTAG_TDO),       .C());
    IO_DIG18_PD_V   u_pad_uart_tx        (.I(uart_tx_core),  .OEN(1'b0), .REN(1'b1), .PAD(UART_TX),        .C());
    IO_DIG18_PU_V   u_pad_uart_rx        (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(UART_RX),        .C(uart_rx_core));
    IO_DIG18_PD_V   u_pad_stress_trig_in (.I(1'b0),          .OEN(1'b1), .REN(1'b0), .PAD(STRESS_TRIG_IN), .C(stress_trig_core));

    // West Edge (Pins 49-64 Digital | Domain Cut)
    IO_PWR_CORE_H u_pad_vdd_core_w ();
    IO_GND_CORE_H u_pad_vss_core_w ();
    IO_PWR_IO18_H u_pad_vddio_18_w ();
    IO_GND_IO18_H u_pad_vssio_w    ();
    IO_DIG18_PD_H u_pad_sens_data_0  (.I(sens_data_core[0]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[0]), .C());
    IO_DIG18_PD_H u_pad_sens_data_1  (.I(sens_data_core[1]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[1]), .C());
    IO_DIG18_PD_H u_pad_sens_data_2  (.I(sens_data_core[2]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[2]), .C());
    IO_DIG18_PD_H u_pad_sens_data_3  (.I(sens_data_core[3]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[3]), .C());
    IO_DIG18_PD_H u_pad_sens_data_4  (.I(sens_data_core[4]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[4]), .C());
    IO_DIG18_PD_H u_pad_sens_data_5  (.I(sens_data_core[5]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[5]), .C());
    IO_DIG18_PD_H u_pad_sens_data_6  (.I(sens_data_core[6]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[6]), .C());
    IO_DIG18_PD_H u_pad_sens_data_7  (.I(sens_data_core[7]), .OEN(1'b0), .REN(1'b1), .PAD(SENS_DATA[7]), .C());
    IO_DIG18_PD_H u_pad_sens_clk_out (.I(sens_clk_core),     .OEN(1'b0), .REN(1'b1), .PAD(SENS_CLK_OUT), .C());
    IO_DIG18_PD_H u_pad_cal_trig_out (.I(cal_trig_core),     .OEN(1'b0), .REN(1'b1), .PAD(CAL_TRIG_OUT), .C());
    IO_DIG18_PD_H u_pad_pwm_mon_out  (.I(pwm_mon_out_core),  .OEN(1'b0), .REN(1'b1), .PAD(PWM_MON_OUT),  .C());
    IO_DIG18_PD_H u_pad_soc_busy_out (.I(soc_busy_core),     .OEN(1'b0), .REN(1'b1), .PAD(SOC_BUSY_OUT), .C());
    IO_DOMAIN_CUT u_prcut_west ();

endmodule
