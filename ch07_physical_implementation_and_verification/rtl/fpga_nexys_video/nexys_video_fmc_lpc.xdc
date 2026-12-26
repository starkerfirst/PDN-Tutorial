## ============================================================================
## File: nexys_video_fmc_lpc.xdc
## Board: Digilent Nexys Video (Xilinx Artix-7 XC7A200T-1SBG484C)
## Mezzanine: 6-Layer QFN-64 28nm AI SoC + 10-MHz Proactive IVR Eval Board
## FMC-LPC Voltage Standard: VADJ = 1.8 V (LVCMOS18 on Banks 15 & 16)
## ============================================================================

## ----------------------------------------------------------------------------
## 1. 100-MHz System Clock & CPU Reset
## ----------------------------------------------------------------------------
set_property -dict { PACKAGE_PIN R4  IOSTANDARD LVCMOS33 } [get_ports { sysclk_100m }]; # IO_L13P_T2_MRCC_34 Sch=sysclk
create_clock -add -name sys_clk_pin -period 10.000 -waveform {0 5.000} [get_ports { sysclk_100m }];

set_property -dict { PACKAGE_PIN G4  IOSTANDARD LVCMOS15 } [get_ports { cpu_resetn }];  # IO_L12N_T1_MRCC_35 Sch=cpu_resetn

## ----------------------------------------------------------------------------
## 2. USB-UART Bridge (FT2232H, 921.6 kbps Binary Framed Protocol)
## ----------------------------------------------------------------------------
set_property -dict { PACKAGE_PIN V18  IOSTANDARD LVCMOS33 } [get_ports { uart_tx_in }];  # IO_L14P_T2_SRCC_14 Sch=uart_tx_in (Host -> FPGA)
set_property -dict { PACKAGE_PIN AA19 IOSTANDARD LVCMOS33 } [get_ports { uart_rx_out }]; # IO_L15P_T2_DQS_14  Sch=uart_rx_out (FPGA -> Host)

## ----------------------------------------------------------------------------
## 3. Programmable VADJ Regulator Control (Set to 1.8 V -> set_vadj = 2'b01)
## ----------------------------------------------------------------------------
set_property -dict { PACKAGE_PIN AA13 IOSTANDARD LVCMOS25 } [get_ports { set_vadj[0] }]; # IO_L3P_T0_DQS_13   Sch=set_vadj[0]
set_property -dict { PACKAGE_PIN AB17 IOSTANDARD LVCMOS25 } [get_ports { set_vadj[1] }]; # IO_L2N_T0_13       Sch=set_vadj[1]
set_property -dict { PACKAGE_PIN V14  IOSTANDARD LVCMOS25 } [get_ports { vadj_en }];     # IO_L13N_T2_MRCC_13 Sch=vadj_en

## ----------------------------------------------------------------------------
## 4. Diagnostic User LEDs (Bank 13 LVCMOS25)
## ----------------------------------------------------------------------------
set_property -dict { PACKAGE_PIN T14 IOSTANDARD LVCMOS25 } [get_ports { led[0] }]; # VADJ_OK
set_property -dict { PACKAGE_PIN T15 IOSTANDARD LVCMOS25 } [get_ports { led[1] }]; # DUT PGOOD
set_property -dict { PACKAGE_PIN T16 IOSTANDARD LVCMOS25 } [get_ports { led[2] }]; # IVR_EN
set_property -dict { PACKAGE_PIN U16 IOSTANDARD LVCMOS25 } [get_ports { led[3] }]; # FF_EN
set_property -dict { PACKAGE_PIN V15 IOSTANDARD LVCMOS25 } [get_ports { led[4] }]; # APE_CAL_EN
set_property -dict { PACKAGE_PIN W16 IOSTANDARD LVCMOS25 } [get_ports { led[5] }]; # BUSY
set_property -dict { PACKAGE_PIN W15 IOSTANDARD LVCMOS25 } [get_ports { led[6] }]; # CAP_DONE
set_property -dict { PACKAGE_PIN Y13 IOSTANDARD LVCMOS25 } [get_ports { led[7] }]; # CAL_SEEN / PWM

## ----------------------------------------------------------------------------
## 5. FMC-LPC 160-Pin Connector (Samtec ASP-134604-01, VADJ = 1.8 V LVCMOS18)
##    Locked 1:1 to pcb_kicad8/docs/stackup_and_pinout.md & KiCad 8 J8 Netlist!
## ----------------------------------------------------------------------------
## Clocks & Reset (Bank 15 MRCC/SRCC)
set_property -dict { PACKAGE_PIN K18 IOSTANDARD LVCMOS18 SLEW FAST DRIVE 8 } [get_ports { fmc_clk_100m_out }];    # FMC G6  LA00_CC_P -> CLK_100M_IN
set_property -dict { PACKAGE_PIN K19 IOSTANDARD LVCMOS18 SLEW FAST DRIVE 8 } [get_ports { fmc_clk_10m_out }];     # FMC G7  LA00_CC_N -> CLK_10M_IN
set_property -dict { PACKAGE_PIN J20 IOSTANDARD LVCMOS18 } [get_ports { fmc_rst_n_out }];                         # FMC D8  LA01_CC_P -> RST_N
set_property -dict { PACKAGE_PIN J21 IOSTANDARD LVCMOS18 SLEW FAST } [get_ports { fmc_stress_trig_out }];         # FMC D9  LA01_CC_N -> STRESS_TRIG_IN

## Dual-CS SPI Bus (DUT + TI DAC8562) & Dynamic Step-Load Trigger (Bank 15)
set_property -dict { PACKAGE_PIN M18 IOSTANDARD LVCMOS18 SLEW FAST } [get_ports { fmc_spi_sclk }];                # FMC H7  LA02_P -> SPI_SCLK
set_property -dict { PACKAGE_PIN L18 IOSTANDARD LVCMOS18 } [get_ports { fmc_spi_cs_n }];                          # FMC H8  LA02_N -> SPI_CS_N
set_property -dict { PACKAGE_PIN N18 IOSTANDARD LVCMOS18 } [get_ports { fmc_spi_mosi }];                          # FMC G9  LA03_P -> SPI_MOSI
set_property -dict { PACKAGE_PIN N19 IOSTANDARD LVCMOS18 } [get_ports { fmc_spi_miso }];                          # FMC G10 LA03_N -> SPI_MISO
set_property -dict { PACKAGE_PIN M19 IOSTANDARD LVCMOS18 } [get_ports { fmc_dac_cs_n }];                          # FMC H10 LA04_P -> DAC_CS_N
set_property -dict { PACKAGE_PIN M20 IOSTANDARD LVCMOS18 SLEW FAST } [get_ports { fmc_load_step_trig_out }];      # FMC H11 LA04_N -> LOAD_STEP_TRIG

## IVR / Proactive Feedforward / APE Control & Status (Bank 15)
set_property -dict { PACKAGE_PIN M21 IOSTANDARD LVCMOS18 } [get_ports { fmc_ivr_en_out }];                        # FMC D11 LA05_P -> IVR_EN
set_property -dict { PACKAGE_PIN L21 IOSTANDARD LVCMOS18 } [get_ports { fmc_ff_en_out }];                         # FMC D12 LA05_N -> FF_EN
set_property -dict { PACKAGE_PIN N22 IOSTANDARD LVCMOS18 } [get_ports { fmc_ape_cal_en_out }];                    # FMC C10 LA06_P -> APE_CAL_EN
set_property -dict { PACKAGE_PIN M22 IOSTANDARD LVCMOS18 } [get_ports { fmc_pgood_in }];                          # FMC C11 LA06_N -> PGOOD_OUT

## Status, Trigger Sync & Monitors (Bank 15)
set_property -dict { PACKAGE_PIN J19 IOSTANDARD LVCMOS18 } [get_ports { fmc_pwm_mon_in }];                        # FMC H4  CLK0_M2C_P -> PWM_MON_OUT
set_property -dict { PACKAGE_PIN H19 IOSTANDARD LVCMOS18 } [get_ports { fmc_cal_trig_in }];                       # FMC H5  CLK0_M2C_N -> CAL_TRIG_OUT
set_property -dict { PACKAGE_PIN L14 IOSTANDARD LVCMOS18 } [get_ports { fmc_soc_busy_in }];                       # FMC H16 LA11_P -> SOC_BUSY_OUT
set_property -dict { PACKAGE_PIN L15 IOSTANDARD LVCMOS18 SLEW FAST } [get_ports { fmc_trig_out_sync }];           # FMC H17 LA11_N -> TRIG_OUT_SYNC (SMA J5)

## Source-Synchronous High-Speed Voltage Sensor Telemetry Bus (Bank 15/16, MRCC Clock)
set_property -dict { PACKAGE_PIN C18 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_clk_in }];                       # FMC G2  CLK1_M2C_P (MRCC Bank 16) -> SENS_CLK_OUT
set_property -dict { PACKAGE_PIN G17 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[0] }];                   # FMC G18 LA16_P -> SENS_DATA0
set_property -dict { PACKAGE_PIN G18 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[1] }];                   # FMC G19 LA16_N -> SENS_DATA1
set_property -dict { PACKAGE_PIN B17 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[2] }];                   # FMC D20 LA17_CC_P -> SENS_DATA2
set_property -dict { PACKAGE_PIN B18 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[3] }];                   # FMC D21 LA17_CC_N -> SENS_DATA3
set_property -dict { PACKAGE_PIN D17 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[4] }];                   # FMC C22 LA18_CC_P -> SENS_DATA4
set_property -dict { PACKAGE_PIN C17 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[5] }];                   # FMC C23 LA18_CC_N -> SENS_DATA5
set_property -dict { PACKAGE_PIN A18 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[6] }];                   # FMC H22 LA19_P -> SENS_DATA6
set_property -dict { PACKAGE_PIN A19 IOSTANDARD LVCMOS18 } [get_ports { fmc_sens_data_in[7] }];                   # FMC H23 LA19_N -> SENS_DATA7

## ----------------------------------------------------------------------------
## 6. Timing Constraints (Source-Sync Sensor Clock + Generated 10-MHz Clock + CDC)
## ----------------------------------------------------------------------------
create_clock -add -name sens_clk_pin -period 10.000 -waveform {0 5.000} [get_ports { fmc_sens_clk_in }];
create_generated_clock -name clk_10m_gen -source [get_ports { sysclk_100m }] -divide_by 10 [get_pins { u_clk_sync/clk_10m_dut_reg/Q }];

set_clock_groups -asynchronous -group [get_clocks sys_clk_pin] -group [get_clocks sens_clk_pin];

set_input_delay  -clock [get_clocks sens_clk_pin] -max 2.500 [get_ports { fmc_sens_data_in[*] }];
set_input_delay  -clock [get_clocks sens_clk_pin] -min 0.500 [get_ports { fmc_sens_data_in[*] }];

set_false_path -from [get_ports { cpu_resetn uart_tx_in fmc_pgood_in fmc_soc_busy_in fmc_cal_trig_in fmc_pwm_mon_in }];
set_false_path -to   [get_ports { led[*] set_vadj[*] vadj_en uart_rx_out fmc_rst_n_out fmc_ivr_en_out fmc_ff_en_out fmc_ape_cal_en_out }];

## Configuration & Bitstream Settings
set_property CFGBVS VCCO [current_design];
set_property CONFIG_VOLTAGE 3.3 [current_design];
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design];
