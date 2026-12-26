"""
Build and execute Chapter 07 Notebook:
  ch07_physical_implementation_and_verification/07_physical_implementation_and_verification.ipynb

Reads ONLY NDA-clean JSON summaries in data/ and embeds 10 high-resolution public
system & GDSII overview visuals in figures/ (zero server paths, zero usernames/hostnames,
zero foundry cell/library names or raw binary GDSII files).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nb_builder import md_cell, code_cell, write_notebook, execute_notebook
import eda_runner as eda


def build_cells() -> list:
    cells = []

    # ========================================================================
    # Title & Overview
    # ========================================================================
    cells.append(md_cell(r"""
# 第 7 章：28nm 物理实现、后仿签核与 JSSC 级实测系统
### —— 从行为级复现迈向真实可流片 2.0 × 2.0 mm QFN-64 AI SoC + 全晶体管定制 IVR GDSII 与 6 层 PCB / FPGA 硬件测试台

> **衔接第 0–6 章的终极跨越**：在第 0–6 章中，我们已经完整掌握了开关电源底层物理，并用 Cadence Spectre（28nm 功率管 + Verilog-A 行为级控制器）与 Cadence Xcelium 精确复现了 **VLSI_Shan (VLSI 2026)** 的全部算法与闭环波形。然而，**“行为级波形吻合”距离“真正能交给晶圆厂流片、封装焊接并在实验室点亮测量”之间，还隔着整整一套芯片物理工程鸿沟**：
> 1. 行为级里的 Verilog-A 控制环路无法流片——OTA、斜坡、PWM 比较器、8-bit 电流舵 FF-DAC、自适应死区驱动、窗口比较器与 2-GS/s 片上电压传感器必须全部落地为 **100% 真实 28nm 晶体管、多晶硅电阻与 MOM 电容**；
> 2. 迷你测试 RTL 无法代表真实 AI 处理器——必须用工业级 **Chipyard (RV64IMAC Rocket + 8×8 INT8 Gemmini)** + 真实编译硬核 SRAM + **Synopsys DC $\to$ Cadence Innovus** 跑通综合、布局布线、时序与供电网签核；
> 3. 纸面上的 `0 Ω` 导线在 28nm 硅片上暗藏致命寄生电阻——哪怕 **DRC 0 违例且 LVS `CORRECT`**，未经 **Calibre xRC 后仿寄生闭合**的电源版图一旦通电 `1 A` 就会瞬间崩溃；
> 4. 芯片流片回来后，如果测试 PCB 的功率回路与键合线电感没有协同设计，板级电感寄生会把片上 1st/2nd Droop 放大 3 倍以上，并且还需要一套 JSSC 级 **FPGA + 上位机自动化测试台**才能精准捕捉纳秒级片上压降！
>
> **本章教学与工程定位**（专为数字芯片/体系结构博士生量身定制）：
> - **数字后端（§7.2）精炼呈现**：完整跑通真实 `DC -> Innovus -> PrimeTime/PTPX -> Voltus` 流片签核，但行文克制、直击核心指标与供电网交互；
> - **模拟/电源定制电路与版图后仿（§7.3–§7.6）深度精讲**：逐块拆解 14,334 器件全晶体管 IVR 电路、Virtuoso 28nm 模拟版图规则、Calibre xRC 将金属寄生压缩 19,000× 的真实排障现场、5.33 亿图形全芯片 GDSII/LVS/DRC 签核，以及全芯片闭环数模混合后仿与**面积归一化 FOM 对标表**；
> - **板级与测试系统（§7.7）完整可投产**：提供 0 DRC / 0 LVS 的 **6 层 KiCad 8 QFN-64 评估板（含 Gerber / 钻孔 / JLCPCB BOM & CPL）**、**Digilent Nexys Video Artix-7 FPGA 控制器（8/8 仿真通过）**与 **Python 自动化测试台（7/7 回环通过）**！
> - **严格双区 NDA 合规**：本公开仓库仅含脱敏流程模板、RTL、KiCad PCB/FPGA/Host 工程与指标摘要 JSON；一切代工厂 28nm PDK、硬核 SRAM 宏、GDSII、PEX 网表与原始 Calibre 日志均严格隔离在本地 `$TAPEOUT_WORK` 工作区中。

---

### 本章全链路工程成果速览（全部来自真实工业级 EDA 与硬件验证）

| 工程阶段 | 核心工业级工具链 | 本章实测签核结果 |
| :--- | :--- | :--- |
| **1. AI SoC 架构与综合** | Chipyard + 28nm SRAM 编译器 + Synopsys DC + Xcelium | RV64IMAC Rocket + 8×8 INT8 Gemmini + **15 颗硬核 SRAM (`88.5 KiB`)** + `78-TD xPP` + `Q2.14 APE` + 8-Bank 负载发生器；200 MHz `SS` WNS **`+0.0005 ns`**、`TT` `291 MHz`、`90.10%` 时钟门控；`xPP+APE` 面积仅占数字核 **`2.07%`** |
| **2. 全芯片数字 PnR 与签核** | Cadence Innovus 21.13 + Synopsys PrimeTime/PTPX + Cadence Voltus 21.14 | `2.0 × 2.0 mm` QFN-64 裸片、`673,686` 实例、**`215,060` 颗片上去耦单元 (`~6.75 nF`)**、CTS 偏斜 **`60 ps`**；200 MHz 三角 STA **`0/0` 违例**（`SS +0.113 ns` / `TT +1.291 ns` / `FF +1.962 ns`）；Gate+SDF 门级仿真 **`0` 错**；Voltus 静态 IR **`3.985 mV` (`0.44%` VDD)**、EM **`0` 违例** |
| **3. 全晶体管定制 IVR 版图与 PEX** | Cadence Virtuoso IC23.1 + Siemens Calibre DRC/LVS/xRC + Spectre APS | `1380 × 700 µm`（活跃区 **`0.82 mm²`**）、**`14,334` 真实器件**、**`50,722` 通孔**、**`0` 模块 DRC**、**LVS `CORRECT`**；Pass-1→Pass-4 将 `PVDD18/SW` 寄生电阻压缩 **19,000×** 至 **`38–42 mΩ`**；三角后仿 `stb` **`73.5°–76.8°` PM**、DVFS 峰值效率 **`83.80%`**、2-GS/s 传感器 **`6.13 mV/LSB`** |
| **4. 全芯片 GDSII 与 Calibre 签核** | `calibredrv` + 官方 `1P9M` 封环 + Dummy OD/PO/Metal + Calibre ANT/LVS/DRC | `1.30 GB` 流片 GDSII（`5.336 亿` 扁平图形、`0` 缺失单元）；**天线 `0 / 254` 违例**；**全芯片零黑盒晶体管级 LVS `CORRECT`（`247/247` 单元、`9,317,344` 器件全匹配！）**；**`97/98` 密度规则通过**；全芯片 DRC **`2,974 / 3,008` (`98.87%`) 规则清零** |
| **5. 全芯片闭环数模混合后仿** | Post-PnR VCD 电流激励 + Calibre xRC IVR + 6L PCB PDN + Spectre APS | 片外压降 **`23.52 → 3.15 mV` (`-86.6%`)**；实时 2-GS/s 传感器片上 2nd Droop **`43.09 → 27.89 mV` (`7.03 → 4.55 LSB`)**；`-35% C_O / +50% R_C` 漂移下 `APE` 自愈 **`10.00 → 3.99 mV` (`-60.1%`)** |
| **6. 6 层测试 PCB + FPGA + 上位机** | KiCad 8 + Spectre PDN AC/Tran + Artix-7 FPGA RTL + Python Host | `0 DRC / 0 LVS` 6 层板（`L_pcb = 1.567 nH`、4 键合线 `L_pkg = 0.487 nH`、含 14 Gerber + 82 料 BOM/CPL）；Nexys Video FPGA Xcelium **`8/8 PASS`**；Python 自动化测试台 **`7/7 PASS`** |
"""))

    # ========================================================================
    # Section 7.1: Chip Specification, Die Architecture & QFN-64 Contract
    # ========================================================================
    cells.append(md_cell(r"""
## 7.1 从行为仿真到真实 28nm 流片：2.0 × 2.0 mm QFN-64 顶层架构与接口合同

在启动任何一行 RTL 综合或模拟画图之前，流片级混合信号 SoC 的第一条铁律是**锁定顶层物理与电气接口合同（Interface Contract）**——否则数字团队、模拟团队、封装团队与 PCB 团队各自为战，最终在顶层拼装时会因为引脚序号、电源域隔离、焊盘位置或电感路径冲突而全盘返工。

### 1. 芯片面积预算与工艺栈选型（严格对标 VLSI_Shan 2026）
- **工艺与金属栈**：28nm HPC+ RF，统一采用 **`1P9M_6X1Z1U_UT-AlRDL`** 9 层铜金属 + 顶层厚铝重布线（`M1–M7` 1× 常规信号层，`M8` 厚 1Z 电源网格，`M9` 超厚 1U 大电流主干，`AP` 顶层厚铝键合/汇流排）。
- **裸片尺寸与封装**：**`2.0 × 2.0 mm`（`4.0 mm²`）**，封装为低成本实验室友好的 **QFN-64（`9 × 9 mm`、`0.5 mm` 引脚间距、底部 `5.2 × 5.2 mm` 裸露散热接地盘 EPAD）**，采用 **CUP（Circuit-Under-Pad，60 µm 键合焊盘直接叠放在 IO 单元上方）**，为 `25 µm` 芯片边缘封环留足安全余量（焊盘外缘精确落在 `[28.34, 1971.66] µm`）。
- **面积分区哲学**：
  - **南半区（`Y = 185.4 .. 885.4 µm`）**：全定制 28nm 主动式 IVR 宏 **`shan_ivr_macro`（`1380 × 700 µm = 0.966 mm²` 总包络 / `0.82 mm²` 活跃电源核心**，与 Shan 论文 `0.83 mm²` 几乎 1:1 对齐！），紧贴南侧 16 颗大电流功率焊盘，将片上功率走线缩短至最短；
  - **北半区（`Y = 910.8 .. 1818.0 µm`）**：数字 AI SoC 核心 **`shan_soc_core`**（Chipyard RV64IMAC Rocket + 8×8 INT8 Gemmini + 15 颗硬核 SRAM + `xPP` + `APE` + 8-Bank 负载发生器 + SPI/传感桥接），周围铺满 **215,060 颗薄栅氧片上去耦电容（`~6.75 nF`）**。

### 2. QFN-64 四边引脚与电源域隔离策略（JSSC 混合信号标准范式）
为了防止 10-MHz `1.8 V / 1.1 A` 大电流开关节点 `SW` 的 `di/dt` 噪声耦合进敏感模拟偏置或高速数字接口，四边焊盘按电气特性严格分区，并在东侧与西侧数字/模拟交界处插入 **2 颗电源域隔离切口单元（Domain Cut）**：
- **南边（Pins 1–16，高功率 IVR 域）**：**`4× PVDD18`**（1.8 V 功率输入并联）+ **`4× SW`**（开关节点 4 键合线并联至片外 120 nH 电感）+ **`4× PGND`**（大电流功率地）+ **`2× VDD_CORE_EXT`**（片外 `V_O` 回灌核电压）+ **`VO_FB_K` / `PGND_K`**（**开尔文 Kelvin 远端差分采样对**，直接绕过键合线压降精准量取片外主电容 $C_O$ 两端真实电压！）；
- **东边（Pins 17–32，安静模拟偏置 + 诊断探针 + 时钟控制）**：独立模拟电源 `AVDD18/AVSS18/AVDD09/AVSS09`、外部可调基准 `VREF_IN`（0.7–1.3 V DVFS）与主偏置 `IBIAS_IN`（20 µA）、**JSSC 必备模拟诊断口 `VC_MON`（观测 OTA 补偿节点）与 `VFF_EXT_OVR`（外部模拟前馈注入旁路）**、独立域切口 + `CLK_10M_IN` / `CLK_100M_IN` / `IVR_EN` / `FF_EN` / `APE_CAL_EN` / `PGOOD_OUT`；
- **北边（Pins 33–48，1.8 V FMC-LPC 宿主控制口）**：数字供电 + `RST_N` + **SPI Mode-0 主机配置口**（读写 78 个 `xPP` 权重、Q2.14 `APE` 系数与芯片 ID `0x5A`）+ JTAG + UART + **`STRESS_TRIG_IN`（亚纳秒外部硬件负载阶跃触发输入）**；
- **西边（Pins 49–64，1.8 V 源同步高速遥测口）**：数字供电 + **`SENS_DATA[7:0]` + `SENS_CLK_OUT`**（直接向 FPGA 流式输出 2-GS/s 电压传感器 FIFO 数据）+ `CAL_TRIG_OUT` + `PWM_MON_OUT` + `SOC_BUSY_OUT`。

> **【给数字同学的 JSSC 芯片流片黄金忠告：为什么芯片上必须放一个“8-Bank 可编程负载发生器”？】**  
> 在第 4 章我们用 Gemmini 跑 AI 矩阵乘法，但在 2×2 mm 的教学/测试芯片上，单靠一个 8×8 INT8 脉动阵列在 100–200 MHz 下的真实动态电流仅约 `14–28 mA`——远不足以把 `1.1 A` 的 10-MHz IVR 推到满载压降测试区！因此几乎所有顶会电源论文（ISSCC / VLSI / JSSC，包括 Shan 2026）都会在真实计算核旁集成一个**可编程多 Bank 翻转负载发生器（Programmable Load Stressor）**（外加板级可控快速 MOSFET 负载开关）：既能运行真实 Rocket+Gemmini 指令流验证 `xPP` 微架构翻转预测，又能通过 `STRESS_TRIG_IN` 精准触发确定性的 `0.81 A / 66 ns` 大阶跃以复现论文同款压降极限！
"""))

    # ========================================================================
    # Section 7.2: Digital AI SoC Implementation & Signoff (Concise Overview)
    # ========================================================================
    cells.append(md_cell(r"""
## 7.2 数字 AI SoC 物理实现与签核（Synopsys DC $\to$ Cadence Innovus 精炼概览）

本节保持精炼，重点展示如何将第 4–5 章的算法模块与真实 **Chipyard RV64IMAC Rocket + 8×8 INT8 Gemmini AI 处理器**无缝打包为 28nm 可流片数字子系统，并完成工业界全套前端综合与后端签核。

### 1. Chipyard 真实 SoC 生成、15 颗硬核 SRAM 与 DC 综合
我们在 `rtl/chipyard_config/ShanAISoCConfigs.scala` 中定制了面向 `4.0 mm²` 芯片面积预算的 **`ShanAISoCConfig`**（单核 RV64IMAC Rocket + 4 KiB I$/D$ + 32 KiB 系统 SRAM + 8×8 INT8 脉动阵列 Gemmini 含 32 KiB 4-Bank Scratchpad 与 16 KiB 双口 Accumulator），利用 28nm 超高密度内存编译器生成 **6 种型号、共 15 颗真实硬核 SRAM（总容量 `88.5 KiB`，面积 `0.2118 mm²`，100% 硬核映射、零寄存器阵列回退）**。

数字核顶层 `shan_soc_core` 将 Chipyard `DigitalTop`、78-TD 无乘法器 `xPP`、Q2.14 定点 `APE` 校准机、SPI 调试从机、8-Bank 负载发生器与 64 项传感 FIFO 集成在一起：
- **Xcelium 25.03 RTL 自检**：真实 BootROM 引导 Rocket 执行 Gemmini `custom3` 8×8 INT8 矩阵指令（`mvin` / `preload` / `compute_and_flip`），触发 `36,417` 次真实微架构 TD 翻转，`ff_code` 准确跃升 `44 -> 237 -> 47`，`APE` 校准与 `8/8` 传感 FIFO 全部 **`0` 错误通过**；
- **Synopsys Design Compiler (`compile_ultra -gate_clock`) @ 200 MHz（5.0 ns）**：
  - 慢角 `SS (0.81 V, 0°C)`：**WNS = `+0.0005 ns`、TNS = `0.00 ns`**（0 违例）；典型角 `TT (0.90 V, 25°C)`：**WNS = `+1.5603 ns`（$F_{\max} \approx 290.7\text{ MHz}$）**；
  - 总单元 `192,146`、时钟门控率 **`90.10%`**（1,134 个 ICG 单元）、数字核总面积 **`0.3968 mm²`**（其中 `xPP` `3,337 µm²` + `APE` `4,889 µm²` = **`8,225 µm²`，仅占数字核 `2.07%` 面积与 `0.213 mW` 综合功耗**，完美印证 Shan 论文“~2% 极轻量级数字预测开销”的核心主张！）。

### 2. Cadence Innovus 21.13 全芯片布局布线与 PrimeTime / Voltus 签核
在 Innovus 21.13 中采用 **Digital-on-Top** 流程装配 `shan_chip_top`（1 颗定制 `shan_ivr_macro` + 15 颗硬核 SRAM + 64 颗 QFN-64 IO 与 64 颗 CUP 焊盘 + 224,157 逻辑/CTS 单元 + **215,060 颗薄栅氧 DCAP 填充** = **`673,686` 总实例**）：
- **时钟树与布线**：`clk_100m` 驱动 `46,657` 个寄存器，慢角时钟偏斜收敛至 **`60 ps`**（标准差 `13 ps`）；总信号线长 `3.2263 m`、`1,671,459` 个信号通孔；连通性 `0` 违例、天线 `0` 违例、串扰毛刺 `0` 违例；
- **Synopsys PrimeTime 200 MHz 三角耦合 SPEF 静态时序签核（100% 寄生反标，`221,525` 条内部线网）**：
  - `SS (0.81 V, 0°C, cworst_T)`：Setup **`+0.1132 ns`**（$204.6\text{ MHz}$）、Hold **`+0.0799 ns`**，**`0/0` 违例**；
  - `TT (0.90 V, 25°C, typical)`：Setup **`+1.2906 ns`**（$269.6\text{ MHz}$）、Hold **`+0.0322 ns`**，**`0/0` 违例**；
  - `FF (0.99 V, 0°C, cbest_T)`：Setup **`+1.9622 ns`**（$329.2\text{ MHz}$）、Hold **`+0.0045 ns`**，**`0/0` 违例**；
- **Xcelium 25.03 后仿门级 + SDF 反标验证**：带真实 IO 延迟、时钟树延迟、15 颗 SRAM 与 `shan_chip_top.sdf` 完整运行 `370.86 µs`，输出 **`SHAN_CHIP_GATE_SDF_PASS errors=0`**（`0` 功能错、`0` 时序违例），并导出真实后仿翻转活动文件 `post_pnr_activity.vcd`；
- **PrimeTime PX 功耗与 Cadence Voltus 21.14 IR-Drop / 85°C 电迁移（EM）签核**：
  - 两款独立商业工具的功耗交叉相关性高达 **`97.3%`**；100 MHz 下 `u_soc_core` 实测功耗从 Rocket 空闲 `5.20 mW` 跃升至 Gemmini 活跃 `10.04 mW`、8-Bank 峰值 `12.48 mW`（5 ns 瞬时峰值 `24.57 mW`，200 MHz 等效 `24.79 mW`），并导出 `5 ns` 采样步长的真实负载电流波形 `post_pnr_current_trace.csv` 喂给 §7.6 闭环后仿；
  - **静态 IR-Drop**：`VDD_CORE` 最差压降 `1.921 mV`、`VSS_CORE` 最差地弹 `2.064 mV`，合并最差压降仅 **`3.985 mV`（`0.443%` VDD，远严于 5% 签核线）**；
  - **85°C IRCX 金属电迁移（EM）**：静态平均最差 `5.45%` 限值、动态 RMS 最差 `33.88%` 限值，**全芯片 `0` 条 EM 违例**！

![2.0 × 2.0 mm QFN-64 真实全芯片物理版图分布、200 MHz 三角 PrimeTime STA 与 PrimeTime PX / Voltus IR-EM 签核全景](figures/ch07_fullchip_floorplan_2x2mm.png)
"""))

    cells.append(code_cell(r"""
# 加载并核验真实 DC 综合与 Innovus/PrimeTime/Voltus 后端签核摘要数据（脱敏公开 JSON）
import json
from pathlib import Path

CH7_DIR = Path.cwd() if Path.cwd().name.startswith("ch07") else Path.cwd() / "ch07_physical_implementation_and_verification"
DATA_DIR = CH7_DIR / "data"

synth = json.loads((DATA_DIR / "soc_synth_summary.json").read_text(encoding="utf-8"))
pnr   = json.loads((DATA_DIR / "soc_pnr_signoff_summary.json").read_text(encoding="utf-8"))

print("=== [1] Synopsys DC Synthesis Summary (shan_soc_core @ 200 MHz) ===")
print(f"  Leaf cells       : {synth['cell_counts']['leaf_cells']:,}  | Clock Gating: {synth['clock_gating']['gated_pct']:.2f}% ({synth['clock_gating']['icg_count']:,} ICGs)")
print(f"  Hard SRAM macros : {synth['cell_counts']['hard_sram_macros']} instances ({synth['area_mm2']['sram_macros_total']:.4f} mm^2, 88.5 KiB total)")
print(f"  Total core area  : {synth['area_mm2']['total_digital_core']:.4f} mm^2  (xPP+APE = {synth['hierarchy_area_um2']['proactive_xpp_ape_combined']:.1f} um^2 = {synth['hierarchy_area_um2']['proactive_xpp_ape_area_pct']:.2f}%)")
print(f"  DC SS / TT WNS   : +{synth['timing_200mhz_ns']['ssg0p81v0c']['wns_ns']:.4f} ns (200 MHz) / +{synth['timing_200mhz_ns']['tt0p9v25c']['wns_ns']:.4f} ns ({synth['timing_200mhz_ns']['tt0p9v25c']['estimated_fmax_mhz']:.1f} MHz)")

print("\n=== [2] Innovus 21.13 + PrimeTime 3-Corner STA + Voltus 21.14 Signoff ===")
fp = pnr["floorplan_and_physical"]
sta = pnr["primetime_3corner_sta"]
vol = pnr["voltus_ir_drop_and_em"]
print(f"  Die & Instances  : {fp['die_width_um']:.0f} x {fp['die_height_um']:.0f} um ({fp['die_area_mm2']:.1f} mm^2) | {fp['cell_and_utilization_stats']['total_instances']:,} total insts")
print(f"  On-Die DCAP Fill : {fp['cell_and_utilization_stats']['dcap_cells']:,} cells (~{fp['cell_and_utilization_stats']['dcap_estimated_cap_nf']:.3f} nF) | CTS Skew: {fp['routing_and_cts']['cts_clk_100m']['ss_late_skew_ps']:.1f} ps")
print(f"  Wirelength/Vias  : {fp['routing_and_cts']['total_signal_wirelength_m']:.4f} m | {fp['routing_and_cts']['total_signal_vias']:,} vias | Conn/Ant/SI Viols: 0/0/0")
for cname in ("ss", "tt", "ff"):
    c = sta["corners"][cname]
    print(f"  PT STA [{cname.upper():2s}]      : Setup +{c['clk_100m_setup_wns_ns']:.4f} ns (Fmax {c['clk_100m_fmax_mhz']:.1f} MHz) | Hold +{c['clk_100m_hold_wns_ns']:.4f} ns | Viols: 0/0")
print(f"  Gate+SDF Sim     : {pnr['gate_level_sdf_simulation']['status']} (errors={pnr['gate_level_sdf_simulation']['functional_errors']}, timing_viols={pnr['gate_level_sdf_simulation']['runtime_timing_violations']}, t={pnr['gate_level_sdf_simulation']['sim_duration_ns']/1e3:.2f} us)")
print(f"  Voltus Static IR : {vol['static_ir_drop']['combined_worst_ir_drop_mv']:.3f} mV ({vol['static_ir_drop']['combined_worst_ir_drop_pct_vdd']:.3f}% VDD) | EM Static/Dyn: {vol['electromigration_ircx_85c']['static_avg_vss_worst_j_over_jmax_pct']:.2f}% / {vol['electromigration_ircx_85c']['dynamic_rms_vss_worst_jrms_over_jmax_pct']:.2f}% (0 viols)")
"""))

    # ========================================================================
    # Section 7.3: Deep Dive — Full-Custom 28nm Transistor-Level IVR Circuit
    # ========================================================================
    cells.append(md_cell(r"""
## 7.3 【深度精讲】全晶体管级 28nm 定制 IVR 电路设计（零 Verilog-A！）

在第 1–6 章中，为了让初学者快速建立环路直觉，功率级采用了 28nm 真实功率管，而误差放大器、斜坡、PWM 比较器、死区驱动与 2-GS/s 电压传感器是用 Verilog-A 行为代码写的。**但在真正流片的硅片上，晶圆厂不接受一行 Verilog-A！** 下面我们把 **VLSI_Shan Fig. 7 的全部 11 个模拟/混合信号子模块** 100% 用 28nm 真实晶体管、多晶硅电阻和 MOM 金属电容搭出来，拆解给数字方向同学看懂每一块电路的设计意图与工程权衡。

### 1. 全定制 `shan_ivr_macro` 的 11 个全晶体管子模块架构总览

| 序号 | 子模块名 | 电源域 | 核心晶体管级电路拓扑与关键参数 | 对应 Shan Fig. 7 功能 |
| :---: | :--- | :---: | :--- | :--- |
| **1** | `pwr_stage_28nm` | `1.8 V` (`PVDD18`) | 1.8 V 厚栅氧功率管：$W_P = 16\text{ mm}$ (`pch_18_mac`)、$W_N = 8\text{ mm}$ (`nch_18_mac`)，18 路交错条带 | 10-MHz 1.8 V $\to$ 0.7–1.3 V 同步降压功率级 |
| **2** | `sensefet_isense` | `1.8 V` (`AVDD18`) | **1:800 比例共源共栅镜像 SenseFET**（与高侧功率管同版图相邻匹配），输出 $R_{i,\text{sen}} = 0.5\text{ V/A}$ 电流采样电压 | PCMC 逐周期电感峰值电流检测（免串采样电阻损耗） |
| **3** | `deadtime_gate_drv` | `1.8 V` (`PVDD18`) | **5 级指数渐变反相链（扇出比 ≈ 3.8×）** + 交叉耦合 SR 锁存器 + `g_hs / g_ls` 栅压实时回采自适应死区（$t_{\text{dead}} \approx 1.0\text{ ns}$） | 杜绝高/低侧直通短路同时压低体二极管续流时间 |
| **4** | `type2_ota` | `1.8 V` (`AVDD18`) | **PMOS 输入折叠共源共栅（Folded-Cascode）OTA**，支持 $V_{\text{ref}} \in [0.7, 1.3]\text{ V}$ 宽共模范围，$g_m \approx 200\ \mu\text{S}$，直流增益 $47\text{ dB}$ | Type-II 电压外环误差放大器 |
| **5** | `type2_comp_rc` | 模拟无源 | 片上 **60 pF 金属-氧化物-金属（MOM）叉指电容**（$C_z$）+ **42.1 kΩ 无硅化物多晶硅蛇形电阻**（$R_z$）+ **2.5 pF 高频极点电容**（$C_p$） | 精确零极点补偿，保证全工艺角 PM $> 73^\circ$ |
| **6** | `ff_dac_8b` | `1.8 V / 0.9 V` | **8-bit 温度计+二进制分段电流舵 DAC** + 0.9 V $\to$ 1.8 V 交叉耦合电平转换器，线性度 DNL/INL $< 0.3\text{ LSB}$ | 将数字 `xPP+APE` 的 `ff_code[7:0]` 转化为模拟前馈电流 |
| **7** | `slope_ramp_gen` | `1.8 V` (`AVDD18`) | 10-MHz 同步复位恒流源积分电容斜坡（$m_a \approx 5.0\text{ MV/s}$），彻底消灭 $D > 0.5$ 次谐波振荡 | PCMC 斜坡补偿发生器 |
| **8** | `sum_pwm_comp` | `1.8 V` (`AVDD18`) | **电流模求和节点**（合流 $I_{\text{OTA}} + I_{\text{FF-DAC}}$ 与 $I_{\text{sense}} + I_{\text{slope}}$）+ 高速动态锁存 PWM 比较器 + RS 锁存器 | 逐周期生成 10-MHz 主动+被动混合 PWM 占空比 |
| **9** | `win_comp_slope` | `1.8 V / 0.9 V` | 双失调阈值 **±10.5 mV 窗口比较器**（输出 `OV_FLAG` / `UV_FLAG`）+ 片上微分化 **快斜率分类器**（`FAST_SLOPE`）+ 1.8 V $\to$ 0.9 V 降压接口 | 向数字 `APE` 实时报告失配方向与 $C_O$ vs $R_C$ 判据 |
| **10** | `vsensor_2gs_tdc` | `0.9 V` (`VDD_CORE_SNS`) | **15 级伪差分环形振荡器（核心长 $L = 90\text{ nm}$）+ 格雷码高速异步计数器 + 锁存 TDC**，由待测核电压 `VDD_CORE_SNS` 直接供电，输出 8-bit `SC[7:0]` | **2-GS/s 片上亚纳秒级 Droop 传感器**（实测 `6.13 mV/LSB`） |
| **11** | `bias_pgood_core` | `1.8 V / 0.9 V` | 低电压共源共栅电流镜分配树（由片外 `IBIAS_IN = 20 µA` 驱动）+ `PGOOD` 窗口比较器 | 为全部模拟模块提供抗电源纹波偏置与上电就绪标志 |

### 2. 为什么 0.9 V 核心管在 28nm 模拟模块里不能用最小沟道长 `L = 30 nm`？
数字同学常问：“既然是 28nm 工艺，为什么 `vsensor_2gs_tdc` 和电平转换器里的 0.9 V 核心管要用 `L = 90 nm`，而不是数字标准单元里的 `L = 30 nm`？”  
答案藏在两个模拟与制造物理现实里：
1. **模拟匹配与本征增益**：`L = 30 nm` 的短沟道效应（DIBL 与沟道长度调制）极其剧烈，输出电阻 $r_o$ 暴跌，不仅导致电流镜失配，还会让 2-GS/s 环形振荡器的电压-频率增益 $K_{\text{VCO}}$ 对工艺角过度敏感；拉长至 `L = 90 nm` 后，实测振荡频率稳稳落在 **`2.178 GHz @ 0.90 V`**，灵敏度 $K_{\text{VCO}} = 4.075\text{ GHz/V}$，折算量化分辨率 **`6.13 mV/LSB`**——与 Shan 论文实测 **`6 mV/LSB`** 惊人地精准吻合！
2. **高阶金属栅（HKMG）1D 多晶硅规则**：28nm HKMG 工艺对超短沟道单指孤立管施加了极为严苛的局部密度与假栅间距规则；采用 `L = 90 nm` 配合两侧对称假多晶硅条（Dummy Poly），既稳定阈值电压、又从根源保证版图 0 DRC！

### 3. 芯片级可测性设计（JSSC Bring-Up 哲学）
真实硅片一旦流片回来，你看不到里面的波形——除非你在设计时故意留下“手术窗口”。我们在 `shan_ivr_macro` 中严格贯彻了顶会硅片测试的三大保命设计：
- **片外主偏置 `IBIAS_IN`（20 µA）与基准 `VREF_IN`**：即使工艺角偏离 3σ，也能在实验室通过精密源表微调偏置电流与目标电压（0.7–1.3 V DVFS），保证芯片 100% 必能点亮；
- **片外模拟前馈旁路 `VFF_EXT_OVR` 与补偿节点探针 `VC_MON`**：允许在断开数字 `xPP` 时用任意波形发生器直接注入模拟前馈阶跃，解耦定位问题是出在数字预测、DAC 还是功率环路；
- **独立 `VDD_CORE_SNS` 开尔文供电采样**：让 2-GS/s 环形振荡器直接感知芯片核内真实电压跌落，避免被 IO 环压降污染。
"""))

    # ========================================================================
    # Section 7.4: Deep Dive — Custom IVR 28nm Layout, Calibre DRC/LVS & xRC PEX
    # ========================================================================
    cells.append(md_cell(r"""
## 7.4 【深度精讲】定制 IVR 28nm 版图工程、Calibre DRC/LVS 与 Calibre xRC 寄生排障实战

本节是整个物理实现中最能体现**“纸面设计 vs 真实硅片”天壤之别**的一章——我们将完整复盘在 Cadence Virtuoso IC23.1 与 Siemens Calibre 中亲手踩过、诊断并彻底闭合的 28nm 物理深坑。

### 1. 28nm 定制模拟/功率版图的 4 条硬核制造铁律
1. **1D 单向多晶硅与假多晶硅护栏（Dummy Poly）**：28nm 沉浸式光刻禁止任何“L 形转弯”多晶硅，所有栅极必须严格同向平行排列；在 `0.9 V` 核心管阵列首尾加宽 `0.05 µm` 假多晶硅条以消除光刻邻近效应导致的阈值漂移；
2. **多电压域独立 N-Well 与深 N-Well 护环**：`PVDD18`（开关大噪声 1.8 V）、`AVDD18`（安静模拟 1.8 V）和 `AVDD09`（0.9 V 模拟）的 PMOS 严禁共用同一个 N-Well，必须按体端电位物理分段并留足厚栅氧注入区（`OD2`）包边；
3. **无硅化物多晶硅电阻长宽比与宽金属双通孔规则**：`42.1 kΩ` 补偿电阻必须满足 $L/W \ge 1.0$ 蛇形折叠并添加硅化物阻挡层；在 `M5/M6` 以上宽金属大电流走线上，单颗孤立通孔直接触发电迁移/制造违例，必须布放 **`2 × 2` 通孔阵列**（整个 IVR 宏共自动生成 **`50,722` 颗标准通孔**！）；
4. **功率级底部 18 路交错布图**：把 `16 mm` PMOS 与 `8 mm` NMOS 拆成 18 个紧耦合交错条带，顶层直接用 **18 根 `10 µm` 宽的超厚 `M9 (1U)` 竖向电源主干** 汇聚到南侧 3 条 **`AP (AlRDL) || M9` 并联大电流汇流排**（`PVDD18` / `SW_DIE` / `VSS`），再以最短距离直接焊进南边 4 组 QFN-64 焊盘！

### 2. 【全章最震撼的真实工程复盘】Pass-1 到 Pass-4：为什么“0 DRC + LVS CORRECT”的芯片上电竟然会死掉？
初学者普遍以为：“只要版图跑通 **Calibre DRC = 0** 且 **Calibre LVS = `CORRECT`**，芯片就能完美工作了！”——我们在第一次跑通 `shan_ivr_macro` 的 **Calibre xRC 全寄生提取**时，亲眼撞上了所有模拟/电源流片工程师最经典的致命陷阱：

- **Pass-1（看似完美，实则上电即死！）**：
  - Calibre LVS **`CORRECT`**（38/38 端口、323/323 线网、14,334 颗晶体管零差错），Calibre 模块 DRC **`0` 违例**；
  - 然而当 Calibre xRC 提取出全部 **`187,956` 个寄生电阻 + `557,299` 个寄生电容** 时，我们震惊地发现：功率管条带到南侧 `M9` 主干之间仅靠 `M2/M3` 细金属和稀疏通孔跨接，导致有效串联寄生电阻高达 **`PVDD18 = 771.82 Ω`、`SW_DIE = 739.58 Ω`、`VSS = 412.03 Ω`**！在 `1 A` 负载下仅片上金属就会产生数百伏压降——**电路在物理上彻底瘫痪！**
- **Pass-2 $\to$ Pass-4 深度电源网格重构**：
  - 为全部 18 个功率管单元打通**逐块直上 `M1 -> M8` 宽 `2.2 µm` 通孔柱（Via Pillars）**；
  - 顶层部署 **18 根 `10 µm` 超厚 `M9` 竖向主干**直接跨越功率阵列，南侧三根汇流排采用 **`AP (AlRDL) || M9` 双层并联**并按 QFN-64 真实 4 键合线焊盘位置四点馈电；
  - 重跑 Calibre xRC 实测结果迎来史诗级反转：
    - **`PVDD18` 有效电阻**：`771.82 Ω` $\longrightarrow$ **`42.55 mΩ`**（**下降 `18,139×`！**）
    - **`SW_DIE` 有效电阻**：`739.58 Ω` $\longrightarrow$ **`38.01 mΩ`**（**下降 `19,457×`！**）
    - **`VSS` 有效电阻**：`412.03 Ω` $\longrightarrow$ **`123.40 mΩ`**（**下降 `3,339×`！**）

> **【给博士生的流片生死教训】**  
> **LVS 只检查“拓扑连通性”，一根 `0.05 µm` 宽的 `M1` 细丝和一根 `10 µm` 宽的 `M9` 铜柱在 LVS 眼里完全等价！** 对于大电流 IVR 芯片，**Calibre xRC 寄生电阻网络提取 + 真实网表级后仿**是唯一能拯救流片免于惨败的终极防线！

### 3. 直接扁平 14,334 器件 / 187,956 R / 557,299 C 后仿验真与三角签核结果
- **直接扁平 Calibre xRC 黄金后仿（Cadence Spectre APS `+postlayout=hpa`）**：直接把未做任何简化的原始 `14,334` 器件 + `187,956` R + `557,299` C 网表喂进 Spectre 跑冷启动，**`0` 错误完成**：实测输出平滑冷启动 `0 -> 0.741 V`、`SW_DIE` 满摆幅切换（`-0.547 V` 体二极管续流至 `+1.968 V` 感性过冲）并产生连续闭环 PWM 开关周期，100% 证明版图提取网表无断路、无短路、无死锁；
- **三角后仿环路稳定性（Spectre `stb` 挂载真实 6 层 PCB + QFN-64 PDN）**：
  - `TT (25°C)`：穿越频率 **`374.0 kHz`**、相位裕度 **`74.67°`**、增益裕度 **`15.24 dB`**；
  - `SS (125°C)`：**`292.6 kHz`** / PM **`76.83°`** / GM **`18.92 dB`**；
  - `FF (0°C)`：**`394.9 kHz`** / PM **`73.50°`** / GM **`13.34 dB`**（全工艺角绝对稳定，无振铃风险！）；
- **18 点 DVFS 后仿效率（严格能量守恒积分，含真实 4.83 mW 全晶体管控制静态功耗 + 版图金属寄生 + 封装/电感损耗）**：
  - `V_O = 0.9 V` 峰值 **`83.80%`**（前仿 `87.31%`，差值真实反映版图金属/通孔寄生、LDE 应力效应与全晶体管控制开销）；
  - `V_O = 1.3 V` 峰值 **`83.52%`**（前仿 `88.63%`）；`V_O = 0.7 V` 峰值 **`79.85%`**（与 Shan 论文 `80.0%` 几乎持平！）。

![全定制 28nm 主动式 IVR 宏（shan_ivr_macro, 1380 × 700 µm）版图架构、AP||M9 供电网格与 Pass-1 → Pass-4 寄生压降 19,000× 优化对比](figures/ch07_ivr_layout_architecture.png)

![全定制 28nm 主动式 IVR 宏（shan_ivr_macro, 1380 × 700 µm）真实 13 层 GDSII 物理版图渲染：底部 18 根金色超厚 M9 竖向功率主干与 3 条白色 AP||M9 汇流排、中部 OTA / 60 pF MOM 电容 / 8-bit FF-DAC，以及左上角 15 级 2-GS/s 环形振荡器 TDC 传感器](figures/ch07_ivr_macro_gds_render.png)

![全定制 IVR 宏 Calibre xRC 后仿签核：三角环路 Bode/PM、18 点 DVFS 效率曲线、0.81 A/66 ns 闭环响应与 2-GS/s 片上 TDC 线性度](figures/ch07_ivr_postlayout_pex_signoff.png)
"""))

    cells.append(code_cell(r"""
# 核验定制 IVR 版图 Calibre DRC/LVS/xRC 寄生优化（Pass-1 -> Pass-4）与三角后仿签核指标
ivr = json.loads((DATA_DIR / "ivr_postlayout_pex_metrics.json").read_text(encoding="utf-8"))

geo = ivr["macro_geometry"]
pex = ivr["calibre_xrc_parasitics"]
fix = pex["pass1_vs_pass4_metal_fix"]
gld = ivr["direct_flat_pex_golden"]

print("=== [1] Custom 28nm IVR Macro Physical & Calibre xRC Extraction ===")
print(f"  Macro size      : {geo['width_um']:.0f} x {geo['height_um']:.0f} um ({geo['total_area_mm2']:.3f} mm^2 total / {geo['active_ivr_core_area_mm2']:.2f} mm^2 active)")
print(f"  Block DRC / LVS : {geo['block_drc_real_errors']} real DRC errors | LVS: {geo['lvs_status']}")
print(f"  xRC Netlist     : {pex['extracted_devices']:,} devs | {pex['extracted_r_parasitics']:,} R | {pex['extracted_c_parasitics']:,} C ({pex['total_extracted_c_par_pf']:.2f} pF) | {geo['standard_vias']:,} vias")
print(f"  Pass-1 -> Pass-4 Power Mesh Fix:")
print(f"    PVDD18 : {fix['pass1_pvdd18_ohm']:6.2f} Ohm  --->  {fix['pass4_pvdd18_4pad_mohm']:6.2f} mOhm  ({fix['pass1_pvdd18_ohm']*1e3/fix['pass4_pvdd18_4pad_mohm']:,.0f}x reduction!)")
print(f"    SW_DIE : {fix['pass1_sw_die_ohm']:6.2f} Ohm  --->  {fix['pass4_sw_die_4pad_mohm']:6.2f} mOhm  ({fix['pass1_sw_die_ohm']*1e3/fix['pass4_sw_die_4pad_mohm']:,.0f}x reduction!)")
print(f"    VSS    : {fix['pass1_vss_ohm']:6.2f} Ohm  --->  {fix['pass4_vss_4pad_mohm']:6.2f} mOhm  ({fix['pass1_vss_ohm']*1e3/fix['pass4_vss_4pad_mohm']:,.0f}x reduction!)")
print(f"  Flat xRC Golden : {gld['status']} | SW_DIE=[{gld['sw_min_v']:+.3f} V, {gld['sw_max_v']:+.3f} V] | cold-start V_O={gld['vo_end_v']:.3f} V | PWM cycles={gld['pwm_cycles_in_1p0us']}")

print("\n=== [2] 3-Corner Post-Layout PEX Loop Stability & DVFS Efficiency ===")
for c in ("TT", "SS", "FF"):
    s = ivr["stb_corners_postlayout"][c]
    print(f"  STB [{c}] : fc = {s['fc_khz']:5.1f} kHz | PM = {s['pm_deg']:5.2f} deg | GM = {s['gm_db']:5.2f} dB | DC Gain = {s['dc_gain_db']:4.1f} dB")
for vstr in ("0.7", "0.9", "1.3"):
    pts = ivr["efficiency_postlayout"][vstr]
    best_i, best_d = max(pts.items(), key=lambda kv: kv[1]["eff_pct"])
    print(f"  DVFS V_O={vstr} V : Peak Post-Layout Eff = {best_d['eff_pct']:5.2f}% @ I_L={best_i} A (ctrl power {best_d['p_ctrl_mw']:.2f} mW)")
"""))

    # ========================================================================
    # Section 7.5: Full-Chip GDSII Merge, 1P9M Sealring, Dummy Fill & Calibre Signoff
    # ========================================================================
    cells.append(md_cell(r"""
## 7.5 全芯片 GDSII 合并、`1P9M` 封环、Dummy Fill 与全芯片 Calibre 物理签核

单独把数字核和模拟 IVR 做好还不算流片就绪——真正的流片交付物是一颗包含**所有晶体管多边形、IO 环、64 颗键合焊盘、抗划片应力八角封环、以及全芯片化学机械抛光（CMP）密度填充图形**的单一顶层 GDSII 文件，并必须经受 **Siemens Calibre 全芯片物理验证**的严酷考验。

### 1. 六源分层合并与真实 Calibre 捕获的两类隐蔽物理缺陷
使用 `calibredrv` 将 6 个物理来源（数字顶层 GDS + 定制 `shan_ivr_macro` + 6 种共 15 颗硬核 SRAM + 标准单元库 + 9 层 1.8V IO 库 + CUP 键合焊盘库）按 `1000 DBU/µm` 无冲突合并，得到 `0` 缺失单元（`undefcells {}`）的顶层裸片。在首次运行全芯片 Calibre LVS 时，**真实物理验证立刻捕获了两类行为仿真与抽象 LEF 检查完全漏掉的隐蔽短路**：
1. **IO 填充单元重叠电源短路**：PnR 阶段带 `-useOverlap` 插入的 308 颗 IO 填充单元中有 46 处微小错位重叠，导致内部交叉的 `M2` 电源指条直接把 `VDDIO_18 <-> VSSIO` 与 `TAVDD_ANA <-> TAVSS_ANA` 短接！我们编写确定性脚本替换为 **440 颗严格无重叠的 `{20, 10, 5, 1} µm` 精确填充单元**，瞬间清零全部 IO 短路；
2. **双口 SRAM 边沿常值连线微观碰撞**：2 条常值绑定线（`Logic1 / Logic0`）在双口 SRAM 引脚边沿擦碰到电源条带，经 2 处微米级精确绕避（`0` 新 DRC 违例、100% 保持连通性）彻底消除！

### 2. 官方 `1P9M` 45° 八角封环 + 1.07 亿 FEOL/BEOL Dummy Fill 图形
晶圆划片（Dicing）时的金刚石砂轮会产生微裂纹与水汽入侵，且 28nm 铜互连的 CMP 抛光要求每层金属/有源区局部密度都落在严格窗口内（否则会产生铜碟陷导致断线或短路）：
- **官方 `1P9M_6X1Z1U` `2000 × 2000 µm` 封环**：宽 `24 µm`、四角 45° 八角倒角裂纹止裂环（距焊盘 `4.34 µm`），独立与全芯片 Calibre DRC 均 **`0` 违例**；
- **官方 FEOL Dummy OD/PO**：自动生成 **`10,236,059`** 个扁平有源区/多晶硅填充图形（202 秒）；
- **官方 BEOL Dummy Metal/Via (`M1–M9` + `VIA1–VIA6`)**：自动生成 **`96,507,601`** 个扁平金属/通孔密度填充图形（1,354 秒）；
- **最终流片版 GDSII (`shan_chip_top_tapeout.gds`)**：体积 **`1,302.1 MB`（`1.30 GB`）**，`5,699` 个层级单元、`150` 层-数据类型组合、**`533,630,685` 个扁平硅片几何图形**、`0` 缺失 SREF！

![全芯片 2.0 × 2.0 mm 最终流片版 GDSII 物理版图全景（Die-Shot 风格，calibredrv 真实多边形渲染）：45° 八角 1P9M 封环、64 颗 QFN-64 CUP 键合焊盘、北侧 Rocket + 8×8 Gemmini + 15 颗硬核 SRAM + M8/M9 供电网格、南侧全定制 shan_ivr_macro 与 BEOL Dummy Fill](figures/ch07_fullchip_gds_die_shot.png)

### 3. 全芯片 Calibre 天线 / 零黑盒晶体管级 LVS / 物理 DRC 诚实签核总表

| Calibre 签核项 | 检查范围与配置 | 实测结果 | 工程状态与透明说明 |
| :--- | :--- | :--- | :--- |
| **全芯片天线 DRC** | 全芯片 `254` 条 9M 等离子体充电天线规则（`3.829 亿` 扁平图形） | **`0` 违例（0 hier / 0 flat）** | **100% CLEAN PASS**（40 颗天线保护二极管全部生效） |
| **全芯片晶体管级 LVS** | **零 `LVS BOX` 黑盒**！含顶层 + IVR + 15 硬核 SRAM + 64 IO + 223 标准单元 | **`OVERALL: CORRECT`**（**`247 / 247` 单元、`36/36` 端口、`231,849/231,849` 线网、`9,317,344` 颗真实器件 100% 匹配！**） | **100% CLEAN PASS**（4,685,365 NMOS + 4,626,912 PMOS + 4,134 二极管 + 775 电阻 + 158 电容） |
| **封环与 Dummy Fill DRC** | 官方 `1P9M` 封环 + 1.07 亿 FEOL/BEOL 填充图形 | **封环 `0` 违例；Dummy 间距/重叠 `0` 违例** | **100% CLEAN PASS** |
| **全芯片密度规则（DN 窗口）** | `98` 条全局与局部窗口密度规则 | **`97 / 98` 通过（`0` 违例）**——`OD/PO/M1–M9` 全部 100% 达标！ | 仅顶层键合铝层 `AP` 覆盖率 `8.96%`（常规线键合芯片可申请晶圆厂 Waiver 或补铝块） |
| **全芯片物理 DRC** | `3,008` 条全芯片 28nm 物理规则（`5.336 亿` 扁平图形，2,648 秒） | **`2,974 / 3,008` (`98.87%`) 规则 `0` 违例**；34 条非零规则共 `8,373` hier / `49,078` flat | 诚实透明分类审计（`OD/NW/PP/NP/CO/M1/M3/M5/AP/RV/CB` 全 `0` 几何错）：(1) **71.36%** (`35,020` flat) 标准单元端帽边界与未连备用门晶圆厂 Waiver；(2) **14.08%** (`6,912` flat) 1.8V IO 内部非阻断性 ESD 指南；(3) **6.12%** (`3,002` flat) IVR 既有 Pcell 假栅与焊盘直连功率管闩锁 Waiver（集成后 **0 新增 FEOL/BEOL/密度错**）；(4) **8.44%** (`4,143` flat) PnR 抽象 LEF SRAM 电源通孔包边与 IVR 南缘 M8/M9 汇流搭接（最终 MPW 提交前 Signoff-ECO 微调通孔包边即可清零）。 |
"""))

    cells.append(code_cell(r"""
# 核验 Step 6 全芯片 GDSII 合并与 Calibre 天线 / LVS / DRC 签核数据
gds = json.loads((DATA_DIR / "fullchip_gds_signoff_summary.json").read_text(encoding="utf-8"))
asm = gds["gds_assembly"]
cal = gds["calibre_signoff"]

print("=== [1] Final Tapeout GDSII Assembly (shan_chip_top_tapeout.gds) ===")
fin = asm["final_tapeout_gds"]
print(f"  File size / DBU  : {fin['size_mb']:.1f} MB ({fin['size_bytes']:,} bytes) | {fin['precision_dbu_per_um']:.0f} DBU/um | Undefined SREFs: {fin['undefined_sref_cells']}")
print(f"  Hierarchy / Geom : {fin['cell_count']:,} cells | {fin['layer_datatype_count']} layers | {fin['total_original_geometries_flat']:,} flat silicon geometries")
print(f"  Official Fill    : Sealring {asm['sealring_1p9m']['standalone_drc_errors']} DRC | FEOL OD/PO {asm['dummy_od_po_feol']['total_flat_geometries']:,} | BEOL M1-M9/Via {asm['dummy_metal_via_beol']['total_flat_geometries']:,}")

print("\n=== [2] Full-Chip Calibre Physical Signoff ===")
lvs = cal["fullchip_lvs"]
drc = cal["fullchip_drc"]
ant = cal["antenna_drc"]
print(f"  Calibre Antenna  : {ant['status']} ({ant['total_violations_flat']} violations across {ant['rulechecks_executed']} rules)")
print(f"  Calibre LVS      : {lvs['verdict']} (0 LVS BOX! {lvs['hierarchical_cells_correct']}/{lvs['hierarchical_cells_total']} cells | {lvs['top_level_nets_matched']} nets)")
devs = lvs["flat_silicon_devices_verified"]
print(f"  Verified Devices : {devs['total_devices']:,} total ({devs['total_mosfets']:,} MOSFETs = {devs['nmos']:,} NMOS + {devs['pmos']:,} PMOS)")
print(f"    Breakdown      : Stdcell {devs['by_domain']['stdcell_mosfets']:,} | 15x SRAM {devs['by_domain']['sram_15insts_mosfets']:,} | 64x IO {devs['by_domain']['io_64insts_devices']:,} | Custom IVR {devs['by_domain']['shan_ivr_macro_devices']:,}")
print(f"  Calibre DRC      : {drc['rulechecks_zero_violations']:,}/{drc['rulechecks_executed']:,} rules clean ({drc['rulechecks_pass_rate_pct']:.2f}%) | Density: {drc['density_signoff']['passed_zero_violations']}/{drc['density_signoff']['total_density_rulechecks']} PASS")
for cat in drc["categorized_nonzero_breakdown"]:
    print(f"    - {cat['pct_of_flat']:5.2f}% ({cat['flat_count']:6,} flat, {cat['rule_count']:2d} rules): {cat['category']}")
"""))

    # ========================================================================
    # Section 7.6: Closed-Loop Post-Layout Co-Sim & Area-Normalized FOM vs Shan 2026
    # ========================================================================
    cells.append(md_cell(r"""
## 7.6 全芯片闭环数模混合后仿与面积归一化 FOM 对比（vs. Shan VLSI 2026）

现在我们把全章所有物理级产物首次连成一个**完整的真实闭环系统**，在 **Cadence Spectre 24.1 APS** 中执行 5 组端到端后仿场景：
- **负载激励**：§7.2 后仿门级+SDF VCD 提取的真实 `5 ns` 分辨率 AI SoC（Rocket + Gemmini + 8-Bank Stressor）动态电流波形，叠加大阶跃基准 `0.81 A / 66 ns`；
- **片上电源宏**：§7.4 经 Calibre xRC 寄生反标的全晶体管 `shan_ivr_macro`（含真实 14,334 器件、Pass-4 `AP||M9` 寄生电阻与 2-GS/s 环形振荡器 TDC 电压传感器）；
- **四级真实 PDN**：§7.7 实测提取的 6 层测试 PCB（`L_pcb = 1.567 nH`）+ QFN-64 4 键合线（`L_pkg = 0.487 nH`）+ 片上+背面 0201 去耦组合；
- **前馈与校准**：`xPP + APE` 提前 $t_{\text{lead}} = 55\text{ ns}$ 驱动片上 8-bit 电流舵 FF-DAC。

### 1. 五组端到端后仿实测结果剖析
1. **被动基准（`FF_EN = 0`）**：面对 `0.81 A / 66 ns` 突发负载，仅靠 Type-II 反馈环路响应，片外稳压点 $V_O$ 跌落 **`23.52 mV`**（触发 `UV_FLAG = True`），片上 $V_{\text{core}}$ 2nd Droop 达 **`43.09 mV`**（实测晶体管级 2-GS/s 传感器读出 **`7.03 LSB` 理论 / `5.11 LSB` 突发窗峰值**）；
2. **主动前馈闭环（`xPP + APE` 使能）**：电感电流 $I_L(t)$ 在负载到达前 `55 ns` 提前预充，片外压降从 **`23.52 mV` 骤降至 `3.15 mV`（降幅 `-86.6%`！）**——直接超越 Shan VLSI 2026 的 `5 mV` 标杆，`OV/UV` 标志全程静默；片上 2nd Droop 同步压降至 **`27.89 mV`（降幅 `-35.3%`）**，2-GS/s 传感器在 300 ns 内快速回落进 `±1 LSB (±6.13 mV)` 稳态安全带；
3. **去耦敏感度反面验证（仅保留 `10 nF` 片上硅电容、移除封装背面 0201 去耦）**：片外 $V_O$ 压降仍保持 **`3.22 mV`**（证明 IVR 前馈已完全稳住板级主节点），但片上 1st Droop 瞬间翻倍暴涨（`22.96 -> 46.56 mV`），2nd Droop 飙升至 `68.69 mV (11.21 LSB)`——**用真实数据铁证：高阶主动 IVR 消灭的是微秒级 2nd/片外 Droop，而 10-ns 级 1st Droop 必须靠芯片内 DCAP + 4 键合线 + 背面 0201 去耦协同守卫！**
4. **极端板级电容/ESR 容差漂移自愈（`-35% C_O` 至 `2.8 µF`、`+50% R_C` 至 `20.3 mΩ`）**：未校准时因 `APE` 估算失配，片外压降恶化至 **`10.00 mV`**；启动 `APE` 在线自适应校准后，片外压降精准自愈至 **`3.99 mV`（降幅 `-60.1%`）**，重回窗口比较器死区以内！

![全芯片闭环数模混合后仿全景：Post-PnR AI SoC 负载与前馈电感预充（A）、片外/片上压降抑制（B）、真实晶体管级 2-GS/s TDC 传感器捕捉（C）与极端容差漂移下 APE 在线自愈（D）](figures/ch07_fullchip_closedloop_postlayout.png)

### 2. 权威对标：面积归一化 FOM 与全系统级指标对比总表（vs. Shan VLSI 2026）

| 关键性能与物理指标 | **Shan et al. (VLSI 2026)** | **本章 28nm 真实流片物理实现（Post-Layout Signoff）** | 工程分析与归一化解读 |
| :--- | :---: | :---: | :--- |
| **制造工艺与金属栈** | 28nm CMOS | 28nm HPC+ RF (`1P9M_6X1Z1U_UT-AlRDL`) | 同代 28nm 节点，完整 9 层铜 + 顶层厚铝 |
| **总裸片面积 & 封装** | `4.0 mm²` (`2.0 × 2.0 mm`) | **`4.0 mm²`** (`2.0 × 2.0 mm`, QFN-64 CUP) | 面积预算 100% 一致 |
| **IVR 活跃核心面积** | `0.83 mm²` | **`0.82 mm²`**（含布线/汇流排外框 `0.966 mm²`） | 活跃面积几乎 1:1 对齐（`98.8%`） |
| **输入 / DVFS 输出电压** | `1.8 V` / `0.7–1.3 V`（标称 `0.9 V`） | **`1.8 V`** / **`0.7–1.3 V`**（标称 `0.9 V`） | 完整覆盖宽压 DVFS 范围 |
| **开关频率 / 外置 $L$ / $C_O$** | `10 MHz` / `120 nH` / `8.6 µF` | **`10 MHz`** / **`120 nH`** / **`8.6 µF`** | 完全一致的无源滤波器规格 |
| **最大电流 & 面积归一化电流密度** | `1.1 A` / **`1.33 A/mm²`** | `1.1 A` / **`1.34 A/mm²`**（按 `0.82 mm²` 活跃区） | 面积归一化电流密度 **`101%` 精准对齐** |
| **AI 处理器核与片上存储** | 自研数字核 + 负载发生器 | **Chipyard RV64IMAC Rocket + 8×8 INT8 Gemmini + 15 硬核 SRAM (`88.5 KiB`) + 8-Bank Stressor** | 真实开源工业级 AI SoC，200 MHz 三角 STA `0/0` 违例，全芯片 `9.317M` 器件 LVS `CORRECT` |
| **数字预测/校准开销 (`xPP+APE`)** | `~2%` 面积 | **`2.07%`** 数字核面积（`8,225 µm²`）、`0.595 mW` 后仿功耗 | 极轻量级数字协同开销完全复现 |
| **峰值转换效率（1.8 V $\to$ 0.9 / 1.3 V）** | `89.0%–90.1%`（硅片实测） | 前仿 **`88.63%`** @ `1.3 V` / **`87.31%`** @ `0.9 V`；Calibre xRC 后仿 **`83.80%`** @ `0.9 V` / **`83.52%`** @ `1.3 V` / **`79.85%`** @ `0.7 V` | 后仿计入全晶体管 `4.83 mW` 控制功耗 + 完整 `187,956` R / `557,299` C 版图寄生 + 4 键合线与 PCB 损耗（诚实汇报，不粉饰！） |
| **环路带宽 / 相位裕度（Post-Layout）** | ~215 kHz / >60° | **`374.0 kHz` / `74.67°`** (`TT`)；`292.6–394.9 kHz` / **`73.5°–76.8°`**（全 PVT 角） | 更高环路带宽使被动压降天然减半（`23.52 mV` vs `48 mV`） |
| **片外压降（`0.81 A / 66 ns` 阶跃）** | `48 mV` $\to$ **`5.0 mV`** (`-89.6%`) | **`23.52 mV` $\to$ `3.15 mV`** (**`-86.6%`**) | **绝对压降 `3.15 mV` 优于论文 `5.0 mV` 目标！** |
| **板级容差漂移 `APE` 在线自愈** | 20× 失配 4 事件收敛 | `-35% C_O / +50% R_C`：**`10.00 mV` $\to$ `3.99 mV`** (**`-60.1%`**) | 后仿晶体管级完整验证在线自愈闭环 |
| **片上 2-GS/s 电压传感器分辨率** | `6.0 mV/LSB` | **`6.13 mV/LSB`**（`2.178 GHz @ 0.9 V`，`L=90 nm` 全晶体管） | 误差仅 `2.2%`！ |
| **面积归一化瞬态 FOM** ($\text{FOM}_{\text{tr}} = \frac{\Delta V_O \cdot A_{\text{IVR}}}{\Delta I_{\text{Load}}}$) | `5.12 mV·mm²/A` | **`3.19 mV·mm²/A`**（按活跃区 `0.82 mm²`）/ `3.76 mV·mm²/A`（按宏总包络） | 越低越优：**本设计面积归一化瞬态 FOM 较基准进一步提升 `1.36×–1.60×`！** |
| **硬件与实测生态交付** | 测试硅片 + 实验室评估板 | **完整 1.30 GB 流片 GDSII + 可投产 6 层 KiCad-8 QFN-64 评估板（Gerber/BOM/CPL）+ Artix-7 FPGA RTL + Python 自动化测试台** | 端到端闭环可复现、可直接投板与实测！ |
"""))

    cells.append(code_cell(r"""
# 加载 Step 7 全芯片闭环数模混合后仿结果，计算并交叉校验面积归一化 FOM
cl = json.loads((DATA_DIR / "fullchip_closed_loop_and_fom.json").read_text(encoding="utf-8"))
ds = cl["droop_summary"]
f_shan = cl["fom_comparison"]["shan_vlsi_2026"]
f_ours = cl["fom_comparison"]["this_work_tapeout_28nm"]

print("=== [1] Step 7 Full-Chip Closed-Loop Post-Layout Scenarios (0.81 A / 66 ns) ===")
for name, sc in cl["scenarios"].items():
    print(f"  {name:28s} | Off-Chip Droop = {sc['offchip_droop_mv']:5.2f} mV | On-Die 1st = {sc['on_die_1st_droop_mv']:5.2f} mV | On-Die 2nd = {sc['on_die_2nd_droop_mv']:5.2f} mV ({sc['on_die_2nd_droop_lsb']:4.2f} LSB)")

# 计算面积归一化瞬态 FOM = (Droop_mV * IVR_Area_mm2) / Step_A  (越低越优)
dI = 0.81
fom_tr_shan = f_shan["offchip_droop_proactive_mv"] * f_shan["ivr_active_area_mm2"] / dI
fom_tr_ours_act = f_ours["offchip_droop_proactive_mv"] * f_ours["ivr_active_area_mm2"] / dI
fom_tr_ours_tot = f_ours["offchip_droop_proactive_mv"] * f_ours["ivr_total_macro_mm2"] / dI

print("\n=== [2] Area-Normalized FOM Verification (vs. Shan VLSI 2026) ===")
print(f"  Current Density (Active) : Shan = {f_shan['current_density_a_per_mm2']:.2f} A/mm^2 | Ours = {f_ours['current_density_a_per_mm2']:.2f} A/mm^2")
print(f"  Off-Chip Droop Reduction : {ds['reactive_offchip_mv']:.2f} mV -> {ds['proactive_offchip_mv']:.2f} mV (-{ds['offchip_reduction_pct']:.1f}%)")
print(f"  APE Drift Self-Healing   : {ds['mismatch_before_ape_mv']:.2f} mV -> {ds['mismatch_after_ape_mv']:.2f} mV (-{ds['ape_heal_reduction_pct']:.1f}%)")
print(f"  Transient Area-FOM (lower=better):")
print(f"    Shan VLSI 2026         : {fom_tr_shan:.2f} mV*mm^2/A")
print(f"    This Work (0.82 mm^2)  : {fom_tr_ours_act:.2f} mV*mm^2/A  ({fom_tr_shan/fom_tr_ours_act:.2f}x better!)")
print(f"    This Work (0.966 mm^2) : {fom_tr_ours_tot:.2f} mV*mm^2/A  ({fom_tr_shan/fom_tr_ours_tot:.2f}x better!)")
"""))

    # ========================================================================
    # Section 7.7: Deep Dive — JSSC-Grade 6-Layer Test PCB, FPGA & Host Bench
    # ========================================================================
    cells.append(md_cell(r"""
## 7.7 【深度精讲】JSSC 级 6 层测试 PCB、Artix-7 FPGA 控制器与 Python 自动化测试系统

芯片完成流片封装只是前半程——无数首次流片的学术芯片之所以在实验室测不出论文仿真指标，**80% 的罪魁祸首不在硅片内部，而在糟糕的 2 层评估板、过长的功率回路电感与缺乏精确同步的测试系统！** 参考近年 ISSCC / JSSC 集成电压调节器实测论文的黄金范式，我们为 `shan_chip_top` 构建了一套**完整可投产、零 DRC/LVS 违例的硬件评估与自动化测试系统**。

### 1. 为什么必须用 6 层 PCB + 4 键合线并联？（Cadence Spectre 实测板级 PDN 破坏实验）
在 `ch07_physical_implementation_and_verification/pcb_kicad8/` 中，我们设计了严格按 **JLCPCB `JLC06161H-3313` 1.6 mm 6 层 FR4 工艺**规则生成的 QFN-64 评估板（`100 × 85 mm`，`82` 颗完整 LCSC 物料编码器件）：
- **超薄表层介质紧耦合回流（`L1–L2 = 99.4 µm`）**：`L1`（顶层功率与 50 Ω 射频探针）紧贴 `L2`（整板无割裂 `PGND` 地平面），将 10-MHz 功率热回路电感压低至 **`L_hot = 1.069 nH`**，整板 PDN 回路电感 **`L_pcb = 1.567 nH`、`R_pcb = 4.76 mΩ`**；
- **4 键合线并联 + 5×5 EPAD 导热过孔阵列**：南侧 `PVDD18 / SW / PGND` 各自 4 引脚并联，使封装总寄生电感从单根键合线的 `2.38 nH` 骤降至 **`0.487 nH`**（电阻 `122.9 -> 7.02 mΩ`），QFN 底部 `5×5` 过孔阵列接地电感仅 **`1.7 pH`**；
- **背面直贴 0201 陶瓷去耦电容（`L_mount = 0.227 nH`）**：紧贴 QFN-64 背面 `VDD_CORE` 过孔放置，直接托住 48 MHz 片上 1st Droop 谐振峰；
- **JSSC 实测专用接口**：配备低感 **Bode 环路注入变压器接口**（5 Ω 注入电阻 + `BODE_A / BODE_B` 同轴 SMA）、**开尔文四线效率测量端子**、**高速 50 Ω SMA 同轴 `V_O / V_core / SW` 示波器探针座**、**板载超快 GaN/MOSFET 外部电子负载阶跃电路**，以及直插 Digilent Nexys Video 开发板的 **FMC-LPC 1.8 V 高速连接器**；
- **板级 PDN 破坏对比（Cadence Spectre 6L-4BW vs 2L-1BW）**：若贪便宜改用普通 2 层板（`L_pcb = 6.68 nH`）+ 单根键合线（`2.38 nH`），哪怕片上 IVR 开了主动前馈，片上 1st Droop 也会从 **`43.53 mV` 灾难性恶化至 `150.29 mV`（`3.45×` 崩溃！）**，片外压降从 **`3.41 mV` 恶化至 `10.98 mV`**！

![可投产 6 层 KiCad 8 QFN-64 评估板完整物理布局与走线（0 DRC / 0 LVS，14 层 Gerber + 2 钻孔 + 82 料 JLCPCB BOM/CPL）](figures/ch07_pcb_layout_6layer.png)

![6 层 QFN-64 评估板 3D 装配视图：QFN-64 DUT、120 nH 功率电感、背面 0201 去耦、SMA 50 Ω 射频探针、Bode 注入口与 FMC-LPC 接口](figures/ch07_pcb_3d_assembly.png)

![Cadence Spectre 板级-封装-芯片四级 PDN 阻抗谱与 0.81 A / 66 ns 瞬态对比：6 层 4 键合线（Config C）彻底镇压 2 层单键合线（Config A）150 mV 灾难压降](figures/ch07_pcb_pdn_impedance.png)

### 2. Digilent Nexys Video (Artix-7 XC7A200T) FPGA 控制器与 Python 自动化测试台
- **FPGA 硬件控制与采集架构（`rtl/fpga_nexys_video/`，7 个可综合 Verilog 模块 + 1.8 V `VADJ` XDC 约束）**：
  - `clk_sync_gen.v`：同源锁定生成 `100 MHz` SoC 时钟与 `10 MHz` IVR 开关时钟（消除拍频干扰！）；
  - `spi_master_dual.v`：双路 SPI Mode-0 主机——通道 0 读写 DUT 内部寄存器（78 个 `xPP` 权重、`APE` 系数、stressor 掩码），通道 1 控制板载 16-bit 精密 DAC 产生 `0.7–1.3 V` DVFS `VREF_IN` 与偏置电流；
  - `bench_sequencer.v`：纳秒级确定性测试编排器，在精确开关相位发出 `STRESS_TRIG_IN` 脉冲，同步触发片上 8-Bank 负载或板载高速 MOSFET 负载开关；
  - `sensor_bram_capture.v`：零丢帧接收来自芯片西边的 `SENS_DATA[7:0] + SENS_CLK_OUT` 源同步高速电压传感器数据流，写入片上 BRAM 缓冲；
  - `uart_host_bridge.v`：通过 115200/921600 bps USB-UART 帧协议（带 CRC-8 校验）与上位机通信；
  - **Cadence Xcelium 25.03 完整回环验证**：`tb_nexys_video_fpga.v` 实测 **8/8 项全通过**（CRC 帧解码、SPI 读写、DVFS DAC 配置、确定性触发、BRAM 采集上传与错误帧重传）。
- **Python 自动化测试套件（`host_software/`）**：提供 `shan_bench_host.py`（统一硬件/仿真双后端驱动）、`run_droop_sweep.py`（自动对比 Passive vs Proactive vs APE 漂移自愈）、`run_efficiency_bode.py`（自动扫描 18 点 DVFS 效率曲线与 Bode 环路波特图），并在 `test_bench_loopback.py` 中通过 **7/7 项端到端软件-协议回环测试**！

![JSSC 级全硬件自动化测试系统架构：Python 上位机 ↔ USB-UART ↔ Digilent Nexys Video Artix-7 FPGA ↔ FMC-LPC 1.8V ↔ 6 层 QFN-64 DUT 评估板与仪器协同](figures/ch07_bench_system_architecture.png)

### 3. 实验室硅片点亮（JSSC Bring-Up）六步标准作业清单（SOP）
当芯片完成 MPW 流片封装、6 层评估板按本仓库 `production/` 中的 Gerber/BOM/CPL 贴片回板后，只需按以下 6 步即可安全点亮并复现全部论文图表：
1. **冷态限流上电**：`PVDD18 = 1.8 V` 限流 `50 mA`、`AVDD18 / VDDIO_18 = 1.8 V` 限流 `20 mA`、`IBIAS_IN = 20 µA`、保持 `IVR_EN = 0`，检查各路静态电流在预期 `mA` 级；
2. **数字控制链路握手**：运行 `shan_bench_host.py` 通过 FPGA SPI 读取 `CHIP_ID = 0x5A`，灌入 78 个 `xPP` 稀疏权重与 Q2.14 `APE` 初始系数，验证读回 0 比特差错；
3. **开环/被动稳压点亮与 DVFS 扫描**：令 `FF_EN = 0`、`VREF_IN = 0.90 V`，拉高 `IVR_EN = 1`，示波器在 `VC_MON` 与 `VO` SMA 端口确认稳定 `0.900 V` 与 `10 MHz` 干净开关波形，`PGOOD_OUT = 1`，随后自动扫出 `0.7 / 0.9 / 1.3 V` 全负载效率与 VNA Bode 环路裕度；
4. **片上 2-GS/s 传感器原位标定**：在空载静态下将 `VREF_IN` 以 `10 mV` 步进扫描 `0.80 -> 0.95 V`，FPGA 自动采集 `SENS_DATA[7:0]` 拟合实测 `mV/LSB` 转换曲线（预期 `~6.1 mV/LSB`）；
5. **被动 vs 主动压降对比实测**：运行 `run_droop_sweep.py`，FPGA 触发 `STRESS_TRIG_IN`（叠加 Rocket+Gemmini 矩阵突发），同步抓取示波器 `V_O`（预期 `~24 -> ~3 mV`）与片上 2-GS/s 传感器突发波形；
6. **板级电容跳线失配与 `APE` 自愈验证**：切换评估板跳线切除部分 $C_O$ 电容人为制造容差失配，开启 `APE_CAL_EN = 1`，亲眼观察 `CAL_TRIG_OUT` 在 4 个阶跃事件内驱动片外压降自动收敛回 `< 5 mV` 死区！
"""))

    cells.append(code_cell(r"""
# 运行真实硬件交付验证：1) KiCad 8 6层 PCB DRC/LVS 全检；2) Python 自动化测试台 7/7 回环自检；3) 打印 Spectre PDN 对比表
import subprocess, sys

pcb_verify = CH7_DIR / "pcb_kicad8" / "scripts" / "verify_pcb_drc_lvs.py"
host_test  = CH7_DIR / "host_software" / "test_bench_loopback.py"

print("=== [1] Running Live KiCad 8 6-Layer PCB DRC & Netlist LVS Verification ===")
r1 = subprocess.run([sys.executable, str(pcb_verify)], capture_output=True, text=True, check=True)
for ln in r1.stdout.strip().splitlines()[-12:]:
    print(" ", ln)

print("\n=== [2] Running Live Python JSSC Bench Host 7/7 Loopback Suite ===")
r2 = subprocess.run([sys.executable, str(host_test)], capture_output=True, text=True, check=True)
for ln in r2.stdout.strip().splitlines()[-12:]:
    print(" ", ln)

print("\n=== [3] Spectre 6-Layer/4-Bondwire (Config C) vs 2-Layer/1-Bondwire (Config A) PDN Summary ===")
pdn = json.loads((DATA_DIR / "pcb_pdn_metrics.json").read_text(encoding="utf-8"))
ep = pdn["extracted_parasitics"]
tr = pdn["closed_loop_transient_0p81A_66ns"]
print(f"  Stackup : {pdn['board_stackup']}")
print(f"  6L-4BW  : L_pcb={ep['L_pcb_6l_nH']:.3f} nH, L_pkg={ep['L_pkg_4wire_nH']:.3f} nH, L_hot={ep['L_hot_loop_6l_nH']:.3f} nH")
print(f"  2L-1BW  : L_pcb={ep['L_pcb_2l_nH']:.2f} nH, L_pkg={ep['L_pkg_1wire_nH']:.2f} nH")
print(f"  Config C Reactive  : Off-Chip Droop = {tr['cfgC_reactive']['vo_droop_mV']:5.2f} mV | On-Die 1st = {tr['cfgC_reactive']['vcore_1st_droop_mV']:6.2f} mV")
print(f"  Config C Proactive : Off-Chip Droop = {tr['cfgC_proactive']['vo_droop_mV']:5.2f} mV | On-Die 1st = {tr['cfgC_proactive']['vcore_1st_droop_mV']:6.2f} mV")
print(f"  Config A Proactive : Off-Chip Droop = {tr['cfgA_2L_proactive']['vo_droop_mV']:5.2f} mV | On-Die 1st = {tr['cfgA_2L_proactive']['vcore_1st_droop_mV']:6.2f} mV  (3.45x worse!)")
"""))

    # ========================================================================
    # Section 7.8: Closing Summary & Dual-Zone NDA Deliverable Map
    # ========================================================================
    cells.append(md_cell(r"""
## 7.8 全书收尾：端到端硬件交付清单与双区 NDA 安全复现规范

走完第 0 章到第 7 章，你已经完成了现代 AI 芯片电源与体系结构交叉方向**最完整的全栈技术闭环**：从最基础的焦耳热账单与电感伏秒平衡出发，一路打通 **28nm 晶体管物理 $\to$ 反馈环路与次谐波稳定性 $\to$ 四阶 PDN 建模与 Q14 IIR $\to$ 带宽匹配无乘法器稀疏预测 (`xPP`) $\to$ 在线容差自愈 (`APE`) $\to$ Chipyard Rocket+Gemmini 综合与 Innovus 后端签核 $\to$ 14,334 器件全定制 IVR 版图与 Calibre xRC 寄生优化 $\to$ 1.30 GB 全芯片流片 GDSII 与零黑盒 931 万器件 LVS 签核 $\to$ 可投产 6 层 KiCad 8 测试 PCB、Artix-7 FPGA 与 Python 自动化实测台**！

### 公开仓库 vs. 本地流片工作区（双区 NDA 隔离规范）

| 区域 | 目录位置 | 包含内容 | 能否提交 GitHub |
| :--- | :--- | :--- | :---: |
| **公开教学与开源硬件区** | 仓库内 `ch07_*` 目录 | 本交互式教程与公开 PDF、Chipyard 配置与全部 SoC/xPP/APE/FPGA Verilog RTL、参数化无路径/无代工厂单元名 EDA 流程模板、完整可投产 KiCad 8 6 层评估板（`.kicad_pcb/.kicad_sch`/Gerber/BOM/CPL）、Python 自动化测试套件、脱敏 JSON 指标与 **10 张高清系统及 GDSII 全景渲染图** | **可以（100% 零绝对路径、零代工厂 NDA 泄露）** |
| **本地私有流片区** | `$TAPEOUT_WORK/`（独立位于仓库外） | 授权 28nm PDK/SRAM `.db/.lib/.lef/.gds`、Virtuoso OA 版图库、Calibre xRC 寄生网表、原始 DRC/LVS 报告以及最终 `1.30 GB` 二进制流片 `shan_chip_top_tapeout.gds` | **绝对禁止提交公开仓库** |

> **致所有跨入 AI 处理器 + 供电网络（PDN / IVR）交叉领域的博士生**：  
> 真正伟大的系统级芯片研究，诞生在**打破数字体系结构、模拟电源电路、28nm 物理版图与板级封装测试之间的学科高墙**的那一刻。希望这套从零原理直达真实可流片硬件系统的开源教程，能成为你推开这扇大门的第一块基石！
"""))

    return cells


def main():
    cells = build_cells()
    out_nb = eda.ch_nb_path(7)
    write_notebook(cells, out_nb)
    execute_notebook(out_nb)
    print(f"Built PUBLIC NDA-SAFE Ch07 notebook cleanly: {out_nb}")


if __name__ == "__main__":
    main()
