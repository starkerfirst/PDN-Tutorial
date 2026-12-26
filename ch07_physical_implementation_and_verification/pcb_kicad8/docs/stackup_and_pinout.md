# 6-Layer JSSC-Grade Evaluation PCB: Stackup, Pinout & Bench Interface Specification

## 1. Board Overview
- **Design Name**: `shan_ivr_qfn64_eval` (Rev 1.0)
- **Dimensions**: `100.0 mm x 85.0 mm`, `1.60 mm` nominal thickness, 4x M3 corner mounting holes (`3.2 mm` NPTH)
- **Target Fab Process**: JLCPCB `JLC06161H-3313` Standard 6-Layer FR4 (`1 oz` outer / `0.5 oz` inner Cu, ENIG finish)
- **Design Rules**: `0.15 mm` (`6 mil`) min trace/space, `0.20 / 0.45 mm` signal via (`0.125 mm` annular ring), `0.30 / 0.55 mm` EPAD thermal via array (`5x5` grid under `U1`), `0.30 mm` min copper-to-edge clearance.
- **Target FPGA Carrier**: Digilent **Nexys Video** (`XC7A200T-1SBG484C`) via ANSI/VITA 57.1 FMC-LPC (`ASP-134604-01`, `VADJ = 1.8 V` `LVCMOS18`).

## 2. 6-Layer PDN-Optimized Stackup (`JLCPCB JLC06161H-3313`)

| Layer | Type | Material | Thickness | $\varepsilon_r$ | Primary Function |
| :--- | :--- | :--- | :---: | :---: | :--- |
| Top Mask | Solder Mask | LPI Green | `22.5 um` | `3.8` | Soldermask relief (`0.05 mm`) |
| **L1 (`F.Cu`)** | Signal / Power | `1 oz` Cu | `35.0 um` | — | QFN-64 DUT (`U1`), ultra-tight 10-MHz Buck hot loop (`SW` `< 2.2 mm`), Kelvin taps, SMA coax, GaN step-load calibrator |
| Prepreg 1 | Dielectric | `3313` FR4 | **`99.4 um`** | `4.05` | Ultra-thin L1–L2 dielectric (`~0.10 mm`) minimizing 10-MHz Buck loop inductance (`~0.8–1.5 nH`) & yielding `50 Ohm` microstrip at `w = 0.18 mm` |
| **L2 (`In1.Cu`)** | Solid Plane | `0.5 oz` Cu | `17.5 um` | — | **Unbroken solid `PGND`/`GND` reference plane** directly beneath `U1` and Buck hot loop |
| Core 1 | Dielectric | FR4 Core | `550.0 um` | `4.60` | Mechanical core separating quiet power planes from L2 return |
| **L3 (`In2.Cu`)** | Split Planes | `0.5 oz` Cu | `17.5 um` | — | Low-impedance power islands: `PVDD18`, `VDD_CORE`, `AVDD18`, `AVDD09`, `VDDIO_18`, `3V3_AUX`, `VIN_5V` |
| Prepreg 2 | Dielectric | `2116` FR4 | `116.0 um` | `4.20` | Inter-plane isolation (`L3` to `L4`) |
| **L4 (`In3.Cu`)** | Shielded Signal | `0.5 oz` Cu | `17.5 um` | — | Shielded inner digital/telemetry routing (`SENS_DATA[7:0]`, `SENS_CLK_OUT`, `SPI`, `JTAG`, `UART`, `CLK_100M/10M`) |
| Core 2 | Dielectric | FR4 Core | `550.0 um` | `4.60` | Symmetric FR4 core |
| **L5 (`In4.Cu`)** | Solid Plane | `0.5 oz` Cu | `17.5 um` | — | **Second solid `GND` plane** shielding `L4` telemetry and providing low-ESL return for `L6` decaps |
| Prepreg 3 | Dielectric | `3313` FR4 | **`99.4 um`** | `4.05` | Ultra-thin L5–L6 dielectric for backside `0201` MLCCs |
| **L6 (`B.Cu`)** | Signal / Decap | `1 oz` Cu | `35.0 um` | — | Backside ultra-low-ESL `0201` MLCCs (`C_B1..C_B8`) directly inside `U1`'s annular cavity (`VDD_CORE`, `PVDD18`, `AVDD18`, `AVDD09`, `VDDIO_18`) |
| Bot Mask | Solder Mask | LPI Green | `22.5 um` | `3.8` | Soldermask |

**Total Board Thickness**: `~1.60 mm` (symmetric balanced construction preventing bow/twist during QFN reflow).

## 3. Ultra-Tight 10-MHz IVR Buck Hot-Loop & PDN Components

| RefDes | MPN | Manufacturer | Package | Value / Key Rating | Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `U1` | `SHAN-IVR-QFN64-ES1` | Custom DUT | QFN-64 `9x9 mm` (`0.5 mm` pitch) | `5.2x5.2 mm` EPAD (`5x5` `0.3 mm` vias) | 28nm AI SoC + 10-MHz Proactive IVR DUT |
| `L1` | `XEL3515-121ME` | Coilcraft | `3.5 x 3.2 mm` | `120 nH`, `I_sat = 21 A`, `DCR = 3.6 mOhm` | Main 10-MHz Buck inductor (alt: `PFL2015-121ME`) |
| `C1, C2` | `GRM155R60J475ME47D` | Murata | `0402` | `4.7 uF`, `6.3 V`, X5R | `PVDD18` hot-loop input bulk MLCCs |
| `C3, C4` | `GRM033R61A104KE84D` | Murata | `0201` | `100 nF`, `10 V`, X5R | `PVDD18` ultra-low-ESL HF decoupling |
| `C5, C6` | `GRM155R60J475ME47D` | Murata | `0402` | `4.7 uF` (`~4.3 uF` eff @ `0.9 V` x2 = `8.6 uF`) | Output PDN `C_O` capacitor bank (`f_res = 1.36 MHz`) |
| `C7, C8` | `GRM033R61A104KE84D` | Murata | `0201` | `100 nF`, `10 V`, X5R | Mid-band `V_O` PDN decoupling (`20–80 MHz`) |
| `C9, C10` | `GRM0335C1H103JA01D` | Murata | `0201` | `10 nF`, `50 V`, C0G | Ultra-low-ESL HF decoupling (`> 100 MHz`) |
| `C_B1..C_B8` | `GRM033R61A104KE84D` / `...103JA01D` | Murata | `0201` (Bottom) | `100 nF` / `10 nF` | Directly under `U1` cavity (L6 -> L5 `0.10 mm` return!) |
| `Q1` | `EPC2036` | EPC | WLCSP-4 `0.9x0.9 mm` | `100 V`, `1.7 A` eGaN FET | Nanosecond dynamic step-load switch |
| `U6` | `LMG1020YFFR` | Texas Instruments | DSBGA-6 | `5 V`, `7 A`, `1 ns` min pulse | Low-side GaN driver for step-load calibrator |
| `R_LOAD1..4` | `ERJ-2RKF4R42X` | Panasonic | `0402` | `4x 4.42 Ohm` (`1.105 Ohm` eq -> `0.81 A` @ `0.9 V`) | Low-ESL parallel step-load bank (enable via `JP1`) |
| `R_SHUNT` | `WSL0603R0500FEA` | Vishay Dale | `0603` | `0.05 Ohm` `1%` Metal Strip | Kelvin step-load current waveform monitor (`TP3`) |
| `U2, U3` | `TPS7A4700RGWT` | Texas Instruments | VQFN-20 | `1.8 V`, `1 A`, `4 uVrms` LDO | Quiet `PVDD18` and `VDDIO_18` rails |
| `U4, U5` | `LT3045EMSE#PBF` | Analog Devices | MSOP-10 | `0.8 uVrms` ULN LDO (`1.8 V` / `0.9 V`) | Quiet analog `AVDD18` and `AVDD09` sensor rails |
| `U7, U8` | `INA240A2PWR` | Texas Instruments | TSSOP-8 | `50 V/V` High-Side CSA (`0.02 Ohm` shunt -> `1 V/A`) | Automated `0.2%` efficiency metrology (`TP1`, `TP2`) |
| `U9` | `DAC8562SDGSR` | Texas Instruments | VSSOP-10 | Dual 16-bit SPI DAC | Ch A: `VREF_IN` (`0.7–1.3 V` DVFS); Ch B: `20 uA` `IBIAS_IN` |
| `U10` | `Si5351A-B-GT` | Skyworks | MSOP-10 | Dual PLL + `25 MHz` XTAL (`Y1`) | Optional standalone `100 MHz` + `10 MHz` backup clocks |
| `J1..J6` | `901-144-8RFX` | Amphenol RF | Vertical TH SMA | `50 Ohm` DC–18 GHz | Kelvin `V_O`, On-Die `V_CORE`, `SW` 10:1, `VC_MON`, `TRIG`, `EXT_CLK` |
| `J8` | `ASP-134604-01` | Samtec | SEARAY 4x40 | `160-pin` VITA 57.1 FMC-LPC | Direct mate to Digilent Nexys Video (`VADJ = 1.8 V`) |

## 4. Locked QFN-64 DUT Pinout (`U1`, 64 Perimeter + Pin 65 EPAD)

| Edge | Pin(s) | DUT Pin Name | PCB Net | Function |
| :--- | :--- | :--- | :--- | :--- |
| **South** | `1–4` | `PVDD18` | `PVDD18` | 4x paralleled `1.8 V` IVR power input (`C1..C4` hot loop) |
| **South** | `5–8` | `SW` | `SW` | 4x paralleled `10 MHz` switching node -> `L1` (`< 2.2 mm` copper pour) |
| **South** | `9–12` | `PGND` | `GND` | 4x paralleled power ground tied straight into `EPAD` & L2 solid GND |
| **South** | `13–14` | `VDD_CORE_EXT` | `VDD_CORE` | 2x paralleled `0.9 V` regulated core rail from `C_O` bank (`C5..C10`) |
| **South** | `15` | `VO_FB_K` | `VO_FB_K` | Remote Kelvin positive sense at `C5` (`R_KELV_P`) -> `J1` SMA |
| **South** | `16` | `PGND_K` | `PGND_K` | Remote Kelvin ground sense at `C5` (`R_KELV_N`) -> `J1` SMA shield |
| **East** | `17` | `AVDD18` | `AVDD18` | `1.8 V` quiet analog control supply (`U4` LT3045) |
| **East** | `18` | `AVSS18` | `GND` | Analog ground |
| **East** | `19` | `AVDD09` | `AVDD09` | `0.9 V` quiet analog sensor supply (`U5` LT3045) |
| **East** | `20` | `AVSS09` | `GND` | Analog sensor ground |
| **East** | `21` | `VREF_IN` | `VREF_IN` | `0.7–1.3 V` DVFS reference from `U9` `DAC8562` Ch A (`1k/100nF` C0G RC) |
| **East** | `22` | `IBIAS_IN` | `IBIAS_IN` | `20.0 uA` master bias from `U9` `DAC8562` Ch B via `50.0 kOhm` 0.1% `R_IBIAS` |
| **East** | `23` | `V_CORE_SNS_K` | `V_CORE_SNS_K` | On-die `VDD_CORE` Kelvin probe -> `J2` SMA center |
| **East** | `24` | `VSS_CORE_SNS_K` | `VSS_CORE_SNS_K` | On-die `VSS_CORE` Kelvin return -> `J2` SMA shield |
| **East** | `25` | `VC_MON` | `VC_MON` | Type-II OTA compensation node -> `1.0 kOhm` `R_VC_ISO` -> `J4` SMA |
| **East** | `26` | `VFF_EXT_OVR` | `VFF_EXT_OVR` | External analog feedforward override (`10 kOhm` pull-down `R_VFF_PD`) |
| **East** | `27` | `CLK_10M_IN` | `CLK_10M_IN` | `10 MHz` IVR switching clock (phase-locked 1:10 from Nexys Video `G7`) |
| **East** | `28` | `CLK_100M_IN` | `CLK_100M_IN` | `100 MHz` SoC/`xPP`/`APE` clock (from Nexys Video `G6`, alt `J6`/`U10`) |
| **East** | `29–31` | `IVR_EN`, `FF_EN`, `APE_CAL_EN` | Same | `1.8 V` digital enables from Nexys Video FMC-LPC |
| **East** | `32` | `PGOOD_OUT` | `PGOOD_OUT` | `1.8 V` power-good status to Nexys Video FMC-LPC |
| **North** | `33–36` | `VDD_CORE_N`, `VSS_CORE_N`, `VDDIO_18_N`, `VSSIO_N` | Power/GND | North digital core & IO power pads |
| **North** | `37` | `RST_N` | `RST_N` | Active-low global reset (`1.8 V`) |
| **North** | `38–41` | `SPI_SCLK`, `SPI_CS_N`, `SPI_MOSI`, `SPI_MISO` | Same | Host SPI control bus (shared `SCLK/MOSI` with `U9` `DAC8562`, separate `DAC_CS_N`) |
| **North** | `42–45` | `JTAG_TCK`, `JTAG_TMS`, `JTAG_TDI`, `JTAG_TDO` | Same | RISC-V Debug JTAG (`1.8 V`) |
| **North** | `46–47` | `UART_TX`, `UART_RX` | Same | DUT console UART bridge (`1.8 V`) |
| **North** | `48` | `STRESS_TRIG_IN` | `STRESS_TRIG_IN` | Cycle-accurate AI workload stressor burst trigger from FPGA |
| **West** | `49–52` | `VDD_CORE_W`, `VSS_CORE_W`, `VDDIO_18_W`, `VSSIO_W` | Power/GND | West core & telemetry IO power pads |
| **West** | `53–60` | `SENS_DATA[0..7]` | `SENS_DATA0..7` | 8-bit source-sync 2-GS/s TDC voltage sensor / `xPP` telemetry bus |
| **West** | `61` | `SENS_CLK_OUT` | `SENS_CLK_OUT` | Source-sync telemetry strobe -> Nexys Video `CLK1_M2C_P` (MRCC `C18`) |
| **West** | `62` | `CAL_TRIG_OUT` | `CAL_TRIG_OUT` | `APE` live calibration event trigger |
| **West** | `63` | `PWM_MON_OUT` | `PWM_MON_OUT` | `10 MHz` digital PWM phase monitor |
| **West** | `64` | `SOC_BUSY_OUT` | `SOC_BUSY_OUT` | Gemmini/Rocket active compute burst flag |
| **Center** | `65` | `EPAD` | `GND` | `5.2 x 5.2 mm` exposed paddle with **5x5 `0.30/0.55 mm` via grid** to L2/L5 GND |

## 5. FMC-LPC (`J8` `ASP-134604-01`) <-> Digilent Nexys Video (`XC7A200T`) Mapping

| FMC Pin | VITA 57.1 Signal | XC7A200T Ball | Bank / IO Std | DUT Board Net | Direction |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `G2` | `CLK1_M2C_P` | `C18` | Bank 16 `LVCMOS18` (MRCC) | `SENS_CLK_OUT` | DUT -> FPGA |
| `H4` / `H5` | `CLK0_M2C_P/N` | `J19` / `H19` | Bank 15 `LVCMOS18` (MRCC) | `PWM_MON_OUT` / `CAL_TRIG_OUT` | DUT -> FPGA |
| `G6` / `G7` | `LA00_CC_P/N` | `K18` / `K19` | Bank 15 `LVCMOS18` (MRCC) | `CLK_100M_IN` / `CLK_10M_IN` | FPGA -> DUT |
| `D8` / `D9` | `LA01_CC_P/N` | `J20` / `J21` | Bank 15 `LVCMOS18` (SRCC) | `RST_N` / `STRESS_TRIG_IN` | FPGA -> DUT |
| `H7` / `H8` | `LA02_P/N` | `M18` / `L18` | Bank 15 `LVCMOS18` | `SPI_SCLK` / `SPI_CS_N` | FPGA -> DUT |
| `G9` / `G10` | `LA03_P/N` | `N18` / `N19` | Bank 15 `LVCMOS18` | `SPI_MOSI` / `SPI_MISO` | Bidir SPI |
| `H10` / `H11` | `LA04_P/N` | `M19` / `M20` | Bank 15 `LVCMOS18` | `DAC_CS_N` / `LOAD_STEP_TRIG` | FPGA -> Board |
| `D11` / `D12` | `LA05_P/N` | `M21` / `L21` | Bank 15 `LVCMOS18` | `IVR_EN` / `FF_EN` | FPGA -> DUT |
| `C10` / `C11` | `LA06_P/N` | `N22` / `M22` | Bank 15 `LVCMOS18` | `APE_CAL_EN` / `PGOOD_OUT` | Ctrl / Status |
| `H13` / `H14` | `LA07_P/N` | `M13` / `L13` | Bank 15 `LVCMOS18` | `JTAG_TCK` / `JTAG_TMS` | FPGA -> DUT |
| `G12` / `G13` | `LA08_P/N` | `M15` / `M16` | Bank 15 `LVCMOS18` | `JTAG_TDI` / `JTAG_TDO` | JTAG |
| `D14` / `D15` | `LA09_P/N` | `H20` / `G20` | Bank 15 `LVCMOS18` | `UART_TX` / `UART_RX` | DUT UART |
| `C14` / `C15` | `LA10_P/N` | `K21` / `K22` | Bank 15 `LVCMOS18` | `I2C_SCL` / `I2C_SDA` | FPGA -> Si5351A |
| `H16` / `H17` | `LA11_P/N` | `L14` / `L15` | Bank 15 `LVCMOS18` | `SOC_BUSY_OUT` / `TRIG_OUT_SYNC` | Status / Scope |
| `G18` / `G19` | `LA16_P/N` | `G17` / `G18` | Bank 15 `LVCMOS18` | `SENS_DATA0` / `SENS_DATA1` | DUT -> FPGA |
| `D20` / `D21` | `LA17_CC_P/N` | `B17` / `B18` | Bank 16 `LVCMOS18` | `SENS_DATA2` / `SENS_DATA3` | DUT -> FPGA |
| `C22` / `C23` | `LA18_CC_P/N` | `D17` / `C17` | Bank 16 `LVCMOS18` | `SENS_DATA4` / `SENS_DATA5` | DUT -> FPGA |
| `H22` / `H23` | `LA19_P/N` | `A18` / `A19` | Bank 16 `LVCMOS18` | `SENS_DATA6` / `SENS_DATA7` | DUT -> FPGA |
| `H2` | `PRSNT_M2C_L` | Carrier Detect | `GND` | `GND` (Board Present Tie) | Passive |
| `G39, H40` | `VADJ` | `1.8 V` Rail | `1.8 V` | `VDDIO_18` Reference | Power |
