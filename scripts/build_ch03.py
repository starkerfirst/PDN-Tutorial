"""
Build and execute Chapter 03 Notebook:
  03_pdn_modeling_and_iir_filter.ipynb
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nb_builder import md_cell, code_cell, write_notebook, execute_notebook
import eda_runner as eda

cells = []

# ============================================================================
# Header
# ============================================================================
cells.append(md_cell(r"""
# 第 3 章：片上-封装-板级 PDN 物理建模、1st/2nd Droop 与 IIR 离散化
### —— 为什么 1st Droop 救不了而 2nd Droop 能消灭？完整复现 VLSI_Shan Fig. 5

> **从架构师视角秒懂 PDN（电源传递网络）**：  
> 如果把供电网络类比成你最熟悉的 **计算机存储层级（Memory Hierarchy）**，一切瞬间豁然开朗：
> - **片上去耦电容 $C_D$（几十 nF，贴在计算核旁边） $\leftrightarrow$ L1 Cache**：容量很小但延迟极低（ns 级），专门吸收 CPU/NPU 时钟沿爆发的纳秒级高频电流脉冲（引发 **1st Droop，约 10 ns**）；
> - **片外去耦电容 $C_O$（$8.6\ \mu\text{F}$，贴在 PCB 板上） $\leftrightarrow$ L2/L3 Cache**：容量大百倍，但隔着键合线与封装电感 $L_2$，负责吸收百纳秒至微秒级的中频负载跳变（引发 **2nd Droop，百纳秒~微秒级**）；
> - **10-MHz 开关电源 Buck VR $\leftrightarrow$ 主存 DRAM**：能量无限、稳态无限强，但受开关周期和环路带宽限制，对 10 ns 级的 1st Droop 鞭长莫及，却是根治 **2nd Droop** 的主力军！

### 本章学习目标
1. 从电路分流定律手把手推导 **VLSI_Shan Fig. 5** 的四阶多级 RLC 传递函数 $H_{\text{PDN}}(s) = I_{\text{Load}}(s)/I_{\text{Core}}(s)$；
2. 用 **Cadence Spectre `ac` 与 `tran`** 实测复现 Fig. 5 的波特图、PDN 阻抗峰以及 5 组不同 $C_O$ 下的阶跃响应；
3. 通过**反面破坏实验**（削弱片上 $C_D$ / 恶化封装 $L_2$），彻底分清 **1st Droop（带宽外，VR 无能为力）** 与 **2nd Droop（带宽内，前馈 VR 精准消灭）** 的物理边界；
4. 用**双线性变换（Tustin Bilinear Transform）**把连续模拟电路 $H_{\text{PDN}}(s)$ 变成数字芯片里可综合的 **定点 IIR 滤波器**（对应 Fig. 5 左下角硬件结构），并与 Spectre 连续电路真值对比误差！
"""))

# ============================================================================
# Section 3.1 & 3.2: PDN Topology & Transfer Function Derivation
# ============================================================================
cells.append(md_cell(r"""
## 3.1 多级 RLC PDN 电路拓扑与 $H_{\text{PDN}}(s)$ 零基础推导

在真实 28nm SoC 测试板（见 VLSI_Shan Fig. 5 与 Fig. 10 照片）中，电流从片外 10-MHz DC-DC 调节器出发，要穿过 **PCB 走线（$L_1, R_L$）→ 片外 MLCC 去耦电容组（$C_O=8.6\ \mu\text{F}, R_C=13.5\text{ m}\Omega$）→ 封装基板与键合线（$L_2, R_P$）→ 片上 MOM/MOS 去耦电容（$C_D, R_D$）**，最终才真正流进 8 核 RISC-V + NPU 晶体管（耗电流 $I_{\text{Core}}$）：

```
   DC-DC 输出端      PCB/板级寄生            封装+键合线寄生             硅片内部计算核
   (节点 V_DC)         L_1, R_L      V_O       L_2, R_P        V_Core
  ───────(I_Load)───[ L1 ]─[ RL ]────┬───────[ L2 ]─[ RP ]───────┬───────▶ [ I_Core (xPUs) ]
                                     │                           │
                                 [ C_O=8.6uF ]               [ C_D (On-die) ]
                                 [ R_C=13.5mΩ]               [ R_D (On-die) ]
                                     │                           │
                                    GND                         GND
```

### 用“两级并联分流”三步推出 Fig. 5 核心公式
> **【先补两条 30 秒直觉，保证下面每一步零卡壳】**  
> 1. **并联分流定律（为什么分子是“对面”那条支路的阻抗？）**：电流和人流一样，哪条路阻力小就往哪条路挤！所以穿过封装电感 $L_2$ 的电流占比，等于 **“对面”去耦电容支路的阻抗 $Z_{C_D}$ $\div$ 两条支路总阻抗 $(Z_{C_D} + Z_{L_2})$**——电容支路越容易通过（高频时 $Z_{C_D} \to 0$），穿过封装送往片外的电流就越少！  
> 2. **什么是阻尼比 $\zeta$（Damping Ratio）？** 把二阶 RLC 电路想象成**汽车减震弹簧**：$\zeta < 1$（**欠阻尼**）像弹簧太软，一踩坑就上下猛晃（频响鼓出尖峰、时域振铃）；$\zeta \approx 0.7$ 最干脆利落；$\zeta > 1$（**过阻尼**）像浸在蜂蜜里，绝不震荡但爬得慢吞吞！

因为片外电容容量远大于片上电容（$C_O = 8.6\ \mu\text{F} \gg C_D \sim 14\text{ nF}$，相差 600 倍！），前后两级近似解耦，每级都是一个中学物理级别的**并联阻抗分流器**：

1. **片上级（Stage 2）**：核心拉取电流 $I_{\text{Core}}(s)$，一半由片上去耦支路 $Z_{C_D} = R_D + \frac{1}{s C_D}$ 救急，另一半穿过封装电感支路 $Z_{L_2} = R_P + s L_2$ 向片外索取 $I_{\text{pkg}}(s)$：
   $$\frac{I_{\text{pkg}}(s)}{I_{\text{Core}}(s)} = \frac{Z_{C_D}}{Z_{C_D} + Z_{L_2}} = \frac{1 + s R_D C_D}{1 + s (R_D + R_P) C_D + s^2 L_2 C_D}$$
2. **板级（Stage 1）**：封装索取的 $I_{\text{pkg}}(s)$ 再次在片外电容支路 $Z_{C_O} = R_C + \frac{1}{s C_O}$ 与 DC-DC 出力支路 $Z_{L_1} = R_L + s L_1$ 之间分流，真正落到 DC-DC 输出端的有效负载电流为 $I_{\text{Load}}(s)$：
   $$\frac{I_{\text{Load}}(s)}{I_{\text{pkg}}(s)} = \frac{Z_{C_O}}{Z_{C_O} + Z_{L_1}} = \frac{1 + s R_C C_O}{1 + s (R_L + R_C) C_O + s^2 L_1 C_O}$$
3. **两级相乘，精确得到 VLSI_Shan Fig. 5 原文公式**：
   $$H_{\text{PDN}}(s) = \frac{I_{\text{Load}}(s)}{I_{\text{Core}}(s)} = \frac{(1 + s R_C C_O)(1 + s R_D C_D)}{\left(1 + s R_1 C_O + s^2 L_1 C_O\right)\left(1 + s R_2 C_D + s^2 L_2 C_D\right)}$$
   其中 $R_1 = R_L + R_C$、$R_2 = R_D + R_P$，两对二阶特征参数为：
   $$\omega_{n1} = \frac{1}{\sqrt{L_1 C_O}},\ \zeta_1 = \frac{R_1}{2}\sqrt{\frac{C_O}{L_1}} \qquad \text{（板级主谐振：约 1~1.5 MHz，位于 VR 带宽内！）}$$
   $$\omega_{n2} = \frac{1}{\sqrt{L_2 C_D}},\ \zeta_2 = \frac{R_2}{2}\sqrt{\frac{C_D}{L_2}} \qquad \text{（片上-封装谐振：约 40~50 MHz，远超 VR 带宽！）}$$

> **为什么论文说 “Key Parameter: $C_O$ (and $R_C$)”？（附：跨章 PDN 参数导航）**  
> 在 10-MHz DC-DC 的有效调控带宽（$\le 2\text{--}3\text{ MHz}$）内，高频项 $(1 + s R_D C_D)/(1 + s R_2 C_D + s^2 L_2 C_D) \approx 1$！所以真正决定 $I_{\text{Core}} \to I_{\text{Load}}$ 映射形状的，就是第一级板级电容 $C_O$ 与其 ESR $R_C$（注意分子 $(1+s R_C C_O)$ 的 ESR 零点意味着高频前沿会有一部分电流直接穿过电容电阻直达电源）。  
> *跨章衔接提示*：本章为了 1:1 对齐 Fig. 5 的解析公式，采用最清晰的**单板级电容四阶 RLC 拓扑**（`L1=1.6 nH, Co=8.6 uF`）；到第 5–6 章接上真实的 10-MHz 开关 Buck 时，会把板级电容拆成贴近电感的 `C_vr` 与贴近封装的 `C_O` 两段（$\Pi$-型 PDN），以更真实反映测试板物理布局。
"""))

# ============================================================================
# Section 3.3: Cadence Spectre AC & Step Reproduction of Fig. 5 (Exp 3.1)
# ============================================================================
cells.append(md_cell(r"""
## 3.2 【定量复现 VLSI_Shan Fig. 5】Cadence Spectre PDN 波特图与多电容阶跃响应（Exp 3.1）

> **【首次使用 EDA 工具指南 #4】Cadence Spectre `ac`（小信号交流频域扫描分析）**  
> - **它是做什么的？** 当我们需要跨越 5 个数量级频率（从 $10\text{ kHz}$ 一直扫到 $1\text{ GHz}$）去查看电路的滤波特性和阻抗峰时，跑瞬态仿真不仅慢得像蜗牛，还难以直接读出谐振频率。Spectre 的 **`ac` 分析**会先求解直流偏置点、自动把整个 RLC 网络组装成频域复数矩阵 $(G + j\omega C)\mathbf{X}(\omega) = \mathbf{B}(\omega)$，在不到 1 秒内精确算出每个对数频点上的复数传递函数 $H_{\text{PDN}}(j\omega) = I_{\text{Load}}(j\omega)/I_{\text{Core}}(j\omega)$ 和电源阻抗谱 $|Z_{\text{PDN}}(f)| = |V_{\text{Core}}(j\omega)/I_{\text{Core}}(j\omega)|$。
> - **在本论文复现中的意义**：直接复现 **VLSI_Shan Fig. 5** 的 PDN 波特图，用实测电路矩阵无误差地验证四阶解析传递函数公式，并一眼锁死 **板级 2nd Droop 谐振峰（$f_{n1}\approx 1.36\text{ MHz}$，VR 可救）** 与 **片上-封装 1st Droop 谐振峰（$f_{n2}\approx 47.6\text{ MHz}$，远超 10-MHz VR 带宽）** 的物理分水岭！

我们先阅读真实 Spectre PDN 网表 `spectre/ch03_pdn_model.scs`，然后在 Cadence Spectre 上同时运行 `ac1`（10 kHz–1 GHz）和 5 组 $C_O \in \{0.5, 1.0, 2.0, 4.0, 8.6\}\ \mu\text{F}$ 的 `tran1` 阶跃仿真，把 **Spectre 真实电路仿真结果** 与 **Fig. 5 解析公式** 直接同图核对！
"""))

cells.append(code_cell(r"""
import sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scipy import signal

PROJECT_ROOT = Path.cwd().parent if Path.cwd().name.startswith("ch0") else Path.cwd()
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import eda_runner as eda

eda.setup_plot_style()

pdn_scs = eda.find_file("spectre", "ch03_pdn_model.scs", ch=3)
print("=== Cadence Spectre PDN Netlist: ch03_pdn_model.scs ===")
print(pdn_scs.read_text(encoding="utf-8"))
"""))

cells.append(code_cell(r"""
# Exp 3.1: 复现 VLSI_Shan Fig. 5 (Bode 图 + 5 组 C_O 阶跃响应)
# 1) 标称参数 (Co=8.6uF, Rc=13.5mOhm, L1=1.6nH, RL=5mOhm, L2=0.8nH, Rp=25mOhm, Cd=14nF, Rd=30mOhm)
r_nom = eda.run_spectre(pdn_scs, "ch03_pdn_nom")
ac = r_nom["analyses"]["ac1"]
freq = ac["freq"]
H_spec = ac["v_iload_probe:p"]          # 因为 I_core AC 幅值 = 1 A，所以 I_Load 即 H_PDN(jw)!
Z_core = np.abs(ac["v_core"])           # 片上电源阻抗 |Z_PDN(f)| = |V_core / I_core|
Z_vo   = np.abs(ac["v_o"])              # 片外电源阻抗 |Z_vo(f)|   = |V_o / I_core|

# 核对 Fig. 5 解析传递函数公式
s = 1j * 2.0 * np.pi * freq
Co, Rc, L1, RL = 8.6e-6, 13.5e-3, 1.6e-9, 5.0e-3
Cd, Rd, L2, Rp = 14.0e-9, 30.0e-3, 0.8e-9, 25.0e-3
R1, R2 = RL + Rc, Rd + Rp
H_analytic = ((1 + s * Rc * Co) * (1 + s * Rd * Cd)) / (
    (1 + s * R1 * Co + s**2 * L1 * Co) * (1 + s * R2 * Cd + s**2 * L2 * Cd)
)
H_2nd_order = (1 + s * Rc * Co) / (1 + s * R1 * Co + s**2 * L1 * Co)

fn1 = 1.0 / (2 * np.pi * np.sqrt(L1 * Co))
zeta1 = 0.5 * R1 * np.sqrt(Co / L1)
fn2 = 1.0 / (2 * np.pi * np.sqrt(L2 * Cd))
zeta2 = 0.5 * R2 * np.sqrt(Cd / L2)
print(f"Stage 1 (Off-chip C_O + PCB L_1): fn1 = {fn1/1e6:.2f} MHz, zeta1 = {zeta1:.3f}")
print(f"Stage 2 (On-die   C_D + Pkg L_2): fn2 = {fn2/1e6:.1f} MHz, zeta2 = {zeta2:.3f}")
err_db = np.max(np.abs(20*np.log10(np.abs(H_spec)) - 20*np.log10(np.abs(H_analytic))))
print(f"Max discrepancy (Spectre exact RLC vs. Fig. 5 decoupled formula): {err_db:.3f} dB")

# 2) 扫描 5 组 C_O 复现 Fig. 5 右下角阶跃响应 H(s) step response
co_sweep = [("0.5u", "$C_O=0.5\\ \\mu$F"), ("1.0u", "$C_O=1.0\\ \\mu$F"),
            ("2.0u", "$C_O=2.0\\ \\mu$F"), ("4.0u", "$C_O=4.0\\ \\mu$F"),
            ("8.6u", "$C_O=8.6\\ \\mu$F (Nominal)")]
step_curves = []
for co_str, lbl in co_sweep:
    r_c = eda.run_spectre(pdn_scs, f"ch03_step_co_{co_str}",
                          params={"co_val": co_str, "t_rise": "2n", "t_stop": "0.75u"}, verbose=False)
    tr = r_c["analyses"]["tran1"]
    step_curves.append((lbl, (tr["time"] - 10e-9) * 1e6, tr["v_iload_probe:p"]))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.7))

# 左图：H_PDN(f) 波特图（Spectre 真值 vs 解析公式 vs 2阶低频近似）
ax1.semilogx(freq, 20 * np.log10(np.abs(H_spec)), color="royalblue", lw=2.3, label="Spectre Exact 4th-Order RLC PDN")
ax1.semilogx(freq, 20 * np.log10(np.abs(H_analytic)), color="crimson", ls="--", lw=1.6, label="Fig. 5 Analytical Formula")
ax1.semilogx(freq, 20 * np.log10(np.abs(H_2nd_order)), color="forestgreen", ls=":", lw=1.8, label="Dominant 2nd-Order ($C_O, R_C, L_1$) Only")
ax1.axvspan(1e4, 3.0e6, color="lightgreen", alpha=0.18, label="DC-DC Actionable Control Band")
ax1.axvline(fn1, color="royalblue", ls="--", lw=1.0, alpha=0.7)
ax1.axvline(fn2, color="purple", ls="--", lw=1.0, alpha=0.7)
ax1.text(fn1 * 1.15, 4.0, f"$f_{{n1}}={fn1/1e6:.2f}$ MHz\n(Off-chip $C_O$)", fontsize=8.4, color="royalblue")
ax1.text(fn2 * 0.25, -46, f"$f_{{n2}}={fn2/1e6:.1f}$ MHz\n(On-die $C_D$)", fontsize=8.4, color="purple")
ax1.set_xlim(1e4, 1e9)
ax1.set_ylim(-65, 10)
ax1.set_xlabel("Frequency [Hz]")
ax1.set_ylabel("$|H_{PDN}(j\\omega)| = |I_{Load}/I_{Core}|$ [dB]")
ax1.set_title("Reproduction of VLSI_Shan Fig. 5: PDN Frequency Response")
ax1.legend(loc="lower left", fontsize=8.2)

# 右图：不同 C_O 下的单位阶跃响应 I_Load(t) / I_Core
cmap = ["#d62728", "#ff7f0e", "#9467bd", "#2ca02c", "#1f77b4"]
for (lbl, t_us, il), c in zip(step_curves, cmap):
    m = t_us >= 0.0
    lw = 2.4 if "8.6" in lbl else 1.6
    ax2.plot(t_us[m], il[m], color=c, lw=lw, label=lbl)
ax2.axhline(1.0, color="black", ls=":", lw=1.0)
ax2.set_xlim(0.0, 0.72)
ax2.set_ylim(0.0, 1.55)
ax2.set_xlabel("Time after Unit $I_{Core}$ Step [$\\mu$s]")
ax2.set_ylabel("Normalized $I_{Load}(t) / I_{Core}$")
ax2.set_title("Reproduction of VLSI_Shan Fig. 5: Step Response vs. $C_O$")
ax2.legend(loc="lower right", fontsize=8.4)

fig.tight_layout()
eda.save_fig(fig, "ch03_fig5_pdn_bode_step.png")
plt.show()
"""))

# ============================================================================
# Section 3.4: Break-It Experiment — 1st Droop vs 2nd Droop & PDN Impedance (Exp 3.2)
# ============================================================================
cells.append(md_cell(r"""
## 3.3 【反面破坏实验】目标阻抗 $Z_{\text{target}}$、反谐振峰与 1st/2nd Droop 物理边界（Exp 3.2）

刚才我们看的是电流传递函数 $H_{\text{PDN}}(s) = I_{\text{Load}}/I_{\text{Core}}$，现在换到**处理器晶体管的视角**看电压跌落：
$$\Delta V_{\text{Core}}(s) = -Z_{\text{PDN}}(s) \cdot I_{\text{Core}}(s)$$

### 【由浅入深】PDN 设计第一黄金标尺：目标阻抗 $Z_{\text{target}}$ 与并联反谐振峰（Anti-Resonance）
- **什么是目标阻抗 $Z_{\text{target}}$？** 芯片设计开始前，架构师会根据允许的最大动态压降容差（例如 5% $V_{dd} = 45\text{ mV}$）和最坏阶跃电流（$\Delta I_{\max} = 0.81\text{ A}$），先定出一根红线：
  $$Z_{\text{target}} = \frac{\Delta V_{\max}}{\Delta I_{\max}} = \frac{45\text{ mV}}{0.81\text{ A}} \approx \mathbf{55.6\text{ m}\Omega}$$
  只要在全频段内 $|Z_{\text{PDN}}(f)| \le Z_{\text{target}}$，压降就能稳稳控在红线内！
- **为什么片上电容 $C_D$ 与封装电感 $L_2$ 会制造一个可怕的“高耸阻抗尖峰（并联反谐振峰）”？**  
  站在芯片内部节点 $V_{\text{Core}}$ 向外看，片上去耦电容 $C_D$ 和通向片外大电容 $C_O$ 的封装电感 $L_2$ 是**并联**的！算一下它们的总导纳（阻抗的倒数）：
  $$Y_{\text{LC}}(j\omega) = j\omega C_D + \frac{1}{j\omega L_2} = j\left(\omega C_D - \frac{1}{\omega L_2}\right)$$
  当频率恰好等于 $f_{n2} = \frac{1}{2\pi\sqrt{L_2 C_D}} \approx 47.6\text{ MHz}$ 时，括号里正负两项**精确抵消等于 `0`**！总导纳归零 $\implies$ **总阻抗反而趋向无穷大！**（物理画面：电感吐出的电流恰好全被旁边电容吸走内部打转，外部一滴电都送不进芯片！）。只有靠串联寄生电阻 $(R_D + R_P)$ 给这股内部打转的电流“踩刹车耗能”，才把无穷大尖峰拉回有限值：
  $$|Z_{\text{PDN}}(f_{n2})| \approx \frac{L_2}{C_D (R_D + R_P)} = \frac{1}{2\zeta_2}\sqrt{\frac{L_2}{C_D}}$$
  *反直觉洞察*：公式分母里有阻尼电阻 $(R_D + R_P)$！寄生电阻越小，品质因数 $Q = \frac{1}{2\zeta_2}$ 越大，反谐振阻抗尖峰反而高耸入云（本实验高达 $851\text{ m}\Omega$，是 $Z_{\text{target}}$ 的 15 倍！），一遇快电流沿立刻剧烈振铃！

因此，在 AI 芯片与计算机体系结构论文中，你常会看到 **三级供电压降（1st / 2nd / 3rd Droop）** 的标准划分：
1. **1st Droop（~10 ns 脉宽，对应 $f_{n2} \approx 30\text{--}100\text{ MHz}$ 反谐振峰）**：  
   由**片上去耦电容 $C_D$** 与**封装/键合线电感 $L_2$** 发生高频谐振造成！时间尺度仅占 10-MHz 开关周期的 $1/10$，**任何开关电源带宽都追不上**！只能靠堆片上去耦 $C_D$、降低封装电感 $L_2$（倒装焊 / 3D 堆叠），或用数字侧的**自适应时钟拉伸（Clock Stretching）**硬扛！
2. **2nd Droop（百纳秒~微秒级，对应 $f_{n1} \approx 0.5\text{--}5\text{ MHz}$ 频段）**：  
   由片外电容 $C_O$、板级电感 $L_1$ 谐振以及慢速 VR 反馈环路跟不上引起——这正是 **VLSI_Shan 主动前馈控制的主战场**（将片上 2nd Droop 从 **72 mV 压至 < 6 mV**）！
3. **3rd Droop（数十~数百微秒级，10–100 kHz）**：  
   主要出现在大主板多级供电系统中，由主板大电解/陶瓷电容与远端主板 VRM 的滞后引起（在集成 IVR 系统中通常已被前级消解）。

下面我们在 Spectre 中故意**把片上去耦 $C_D$ 砍掉一半（14 nF → 5 nF）**或**把键合线电感 $L_2$ 恶化 2.5 倍（0.8 nH → 2.0 nH）**，亲眼看看片上阻抗峰 $|Z_{\text{PDN}}(f)|$ 和瞬态 1st Droop 如何瞬间失控！
"""))

cells.append(code_cell(r"""
# Exp 3.2: PDN 阻抗谱 |Z_PDN(f)| 与片上 1st Droop 反面破坏实验
# 施加 0.81 A / 15 ns 陡峭突发脉冲以清晰激发 1st Droop 谐振
pdn_cases = [
    ("Nominal PDN ($C_D=14$ nF, $L_2=0.8$ nH)",       {"cd_val": "14n", "l2_val": "0.8n", "i_step": "0.81", "t_rise": "15n", "t_stop": "0.35u"}, "royalblue", "-"),
    ("Stronger On-Die Decap ($C_D=35$ nF, $L_2=0.5$ nH)", {"cd_val": "35n", "l2_val": "0.5n", "i_step": "0.81", "t_rise": "15n", "t_stop": "0.35u"}, "forestgreen", "-."),
    ("BROKEN: Insufficient Decap ($C_D=5$ nF)",       {"cd_val": "5n",  "l2_val": "0.8n", "i_step": "0.81", "t_rise": "15n", "t_stop": "0.35u"}, "darkorange", "--"),
    ("BROKEN: Long Bondwire ($L_2=2.0$ nH)",          {"cd_val": "14n", "l2_val": "2.0n", "i_step": "0.81", "t_rise": "15n", "t_stop": "0.35u"}, "crimson", ":"),
]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.6))

for lbl, params, col, ls in pdn_cases:
    r = eda.run_spectre(pdn_scs, f"ch03_z_{col}", params=params, verbose=False)
    ac_c = r["analyses"]["ac1"]
    tr_c = r["analyses"]["tran1"]
    f_c = ac_c["freq"]
    z_c = np.abs(ac_c["v_core"]) * 1e3  # mOhm
    t_ns = (tr_c["time"] - 10e-9) * 1e9
    vc_mv = (tr_c["v_core"] - 0.90) * 1e3
    droop1 = -vc_mv.min()
    f_pk = f_c[np.argmax(z_c)] / 1e6
    print(f"{lbl:48s} | Peak |Z_PDN| = {z_c.max():6.1f} mOhm @ {f_pk:4.1f} MHz | 1st Droop = {droop1:5.1f} mV")

    ax1.loglog(f_c, z_c, color=col, ls=ls, lw=2.0, label=f"{lbl} (pk {z_c.max():.0f} m$\\Omega$)")
    m = (t_ns >= -5) & (t_ns <= 160)
    ax2.plot(t_ns[m], vc_mv[m], color=col, ls=ls, lw=2.0, label=f"{lbl}: {droop1:.1f} mV")

ax1.axvspan(1e4, 3e6, color="lightgreen", alpha=0.18, label="VR Control Band (2nd Droop Zone)")
ax1.axvspan(1.5e7, 1.5e8, color="mistyrose", alpha=0.35, label="Beyond VR Band (1st Droop Zone)")
ax1.set_xlim(1e4, 5e8)
ax1.set_ylim(5, 2500)
ax1.set_xlabel("Frequency [Hz]")
ax1.set_ylabel("On-Die Impedance $|Z_{PDN}(f)|$ [m$\\Omega$]")
ax1.set_title("Exp 3.2: On-Die PDN Impedance Profile (Spectre `ac`)")
ax1.legend(loc="upper left", fontsize=7.6)

ax2.axhline(0, color="black", lw=0.8, ls=":")
ax2.set_xlabel("Time after Fast 0.81-A / 15-ns Current Edge [ns]")
ax2.set_ylabel("On-Die Voltage Deviation $\\Delta V_{Core}$ [mV]")
ax2.set_title("On-Die 1st-Droop Ringing (Unreachable by 10-MHz VR)")
ax2.legend(loc="lower right", fontsize=7.8)

fig.tight_layout()
eda.save_fig(fig, "ch03_pdn_impedance_1stdroop.png")
plt.show()
"""))

# ============================================================================
# Section 3.5: Discretization to Hardware IIR Filter (Exp 3.3)
# ============================================================================
cells.append(md_cell(r"""
## 3.4 从连续模拟电路到数字芯片硬件：双线性变换与定点 IIR 滤波器（Exp 3.3）

现在来到 **VLSI_Shan Fig. 5 左下角（IIR Filter Approximation）** 最巧妙的工程桥梁：
芯片上的 **xPU 功耗预测器（xPP）** 是在数字时钟域里每个周期输出一个数字量 $I_{\text{Core}}[n]$；而我们希望片上的 **自适应 PDN 仿真器（APE）** 仅用几个数字乘法器和寄存器，就能实时算出对应的 $I_{\text{Load}}[n] = \mathcal{H}_{\text{PDN}}\{I_{\text{Core}}[n]\}$！

### 零基础三步把模拟 $H_{\text{PDN}}(s)$ 变成数字 IIR 滤波器（附 1 分钟数字 DSP 翻译表！）

> **【给数字同学的 1 分钟 DSP 硬件翻译表（彻底消除 $z^{-1}$ / IIR / Q14 陌生感）】**  
> - **$z^{-1}$ 在硬件里是什么？** 就是你每天写的 **1 个 D 触发器（延迟 1 个时钟周期）**！$x[n-1]$ 就是当前输入 `x` 打 1 拍寄存器，$x[n-2]$ 就是打 2 拍！  
> - **什么是 IIR（无限冲激响应）滤波器？为什么不用 FIR？** 只对过去输入加权求和（无反馈环）叫 **FIR**，要模仿衰减时间几百纳秒的模拟 RLC 可能需要几十上百个抽头乘法器；把**过去输出** `y[n-1], y[n-2]` 反馈回输入端参与加权就叫 **IIR**——只需要 **5 个乘法器**就能精准复刻整个二阶 RLC 模拟电路！  
> - **什么是 `Q2.14`、`Q4.12`、`Q4.20` 定点格式？** 数字硬件里绝不用又大又慢的 IEEE 浮点单元，而是把小数点**“钉死”在某个固定比特位**（约定叫 `Qm.n`：`m` 位整数、`n` 位小数，硬件里就是一个普通二进制整数！）：  
>   - **`Q4.12`**：最低 12 bit 当小数位，真值 = 寄存器整数 $\div 2^{12}$（即 $\div 4096$），所以 `1 LSB = 1/4096 A ≈ 0.244 mA`；  
>   - **`Q2.14`**：最低 14 bit 当小数位，真值 = 整数 $\div 2^{14}$（即 $\div 16384$）；  
>   - 做 `Q4.12 × Q2.14` 乘法时，只需把两个整数直接相乘，小数位自动变成 `12+14=26` 位，最后加一半（`+8192` 四舍五入）并算术右移 14 位（`>>> 14`），就优雅地变回了 `Q4.12`！

为什么双线性变换（Tustin / Bilinear Transform）是 $s \leftarrow \frac{2}{T_s}\frac{1-z^{-1}}{1+z^{-1}}$？其实它只是中学数学的**梯形求面积法**：对连续积分 $y(t) = \int x(t)\,dt$，相邻两拍的增量近似为梯形面积 $y[n] - y[n-1] = \frac{T_s}{2}(x[n] + x[n-1])$，两边取 $z$ 变换立刻得到 $\frac{Y(z)}{X(z)} = \frac{T_s}{2}\frac{1+z^{-1}}{1-z^{-1}} = \frac{1}{s}$！其最大魔力是把整个稳定的左半 $s$ 平面（$\text{Re}(s) < 0$）严丝合缝映射进单位圆 $|z| < 1$ 内，**绝对不会把稳定模拟电路离散化出不稳定数字滤波器**！

> **【数字流片暗坑预警：高过采样 IIR 的定点截断极限环（Limit-Cycle）】**  
> 本章滤波器采样率 $f_s = 100\text{ MHz}$，而 PDN 主极点仅 $f_{n1} \approx 1.36\text{ MHz}$（过采样比高达 $73\times$！），导致数字极点紧贴单位圆 $z = 1$（下面你会看到系数 $a_1 \approx -1.884,\, a_2 \approx +0.891$）。在这种高过采样 IIR 中，如果把寄存器反馈状态 `y[n-1], y[n-2]` 直接截断到 12-bit 输出位宽，微小的截断误差会被 $\frac{1}{1+a_1+a_2} \approx 146\times$ 的直流反馈增益不断放大，造成严重静态漂移或低频自激（Limit-Cycle）！因此我们在第 5 章的可综合 RTL `rtl/ape_iir_cal.v` 中，专门为内部状态寄存器额外保留了 **8 位保护小数位（Q4.20 内部状态 $\to$ Q4.12 外部输出）**——这是数字 DSP/VLSI 芯片设计的经典实战秘诀！

对 VR 带宽内起主导作用的二阶模型（记 $k = \frac{2}{T_s}$）：
$$H_{2\text{nd}}(s) = \frac{1 + s R_C C_O}{1 + s R_1 C_O + s^2 L_1 C_O}$$
代入 $s = k \frac{1 - z^{-1}}{1 + z^{-1}}$ 并上下同乘 $(1 + z^{-1})^2$，直接得到芯片里只需 **3 个前向乘法器 + 2 个反馈乘法器** 的 **闭式硬件 IIR 系数**（第 5 章 APE 在线校准更新 $(C_O, R_C)$ 后，直接靠这几行公式实时刷新滤波器系数！）：
$$I_{\text{Load}}[n] = b_0 I_{\text{Core}}[n] + b_1 I_{\text{Core}}[n-1] + b_2 I_{\text{Core}}[n-2] - a_1 I_{\text{Load}}[n-1] - a_2 I_{\text{Load}}[n-2]$$
其中归一化分母 $d_0 = 1 + k R_1 C_O + k^2 L_1 C_O$，各系数显式为：
$$b_0 = \frac{1 + k R_C C_O}{d_0}, \quad b_1 = \frac{2}{d_0}, \quad b_2 = \frac{1 - k R_C C_O}{d_0}$$
$$a_1 = \frac{2 - 2 k^2 L_1 C_O}{d_0}, \quad a_2 = \frac{1 - k R_1 C_O + k^2 L_1 C_O}{d_0}$$

> **【首次使用工具指南 #5】Python `scipy.signal` 数字信号处理与定点化验证工具箱**  
> - **它是做什么的？** 提供工业界标准的连续-离散变换（`signal.bilinear` 双线性变换）、数字滤波器频响评估（`signal.freqz`）与时域递推滤波（`signal.lfilter`）。
> - **在本论文复现中的意义**：充当“模拟 RLC 电路 $\to$ 数字 RTL 硬件”的精确数学翻译器——承接刚在 Cadence Spectre 中验证的模拟 PDN 参数 $(C_O, R_C, L_1, R_L)$，一键导出可直接烧写进第 4–5 章可综合 Verilog RTL（`ape_iir_cal.v`）的 Q2.14 定点 IIR 系数，并把定点量化输出与 Spectre 模拟电路真值逐点比对误差！

下面我们对比 **Cadence Spectre 真实四阶模拟 RLC 瞬态真值** vs **浮点 2 阶/4 阶 IIR** vs **14-bit 定点量化数字 IIR**（对应 Fig. 5 波特图里的 `analog vs discretized/quantized` 验证），看看误差到底小到什么程度！
"""))

cells.append(code_cell(r"""
# Exp 3.3: 双线性变换 IIR 滤波器设计、定点量化，并与 Cadence Spectre 真值交叉验证
fs_iir = 100.0e6   # 100 MHz 数字 APE 更新时钟 (Ts = 10 ns，为 10 MHz VR 开关频率的 10 倍，易于硬件实现)
Ts = 1.0 / fs_iir
k_tustin = 2.0 / Ts

def pdn_2nd_iir_coeffs(co, rc, l1=1.6e-9, rl=5.0e-3, fs=100.0e6):
    # 闭式双线性变换系数：给定 (Co, Rc)，直接返回数字 IIR 滤波器 (b, a)
    k = 2.0 * fs
    r1 = rl + rc
    d0 = 1.0 + k * r1 * co + (k**2) * l1 * co
    b = np.array([
        (1.0 + k * rc * co) / d0,
        2.0 / d0,
        (1.0 - k * rc * co) / d0,
    ])
    a = np.array([
        1.0,
        (2.0 - 2.0 * (k**2) * l1 * co) / d0,
        (1.0 - k * r1 * co + (k**2) * l1 * co) / d0,
    ])
    return b, a

# 2 阶（主导项，APE 硬件采用）与 4 阶（完整 PDN）离散化
b2, a2 = pdn_2nd_iir_coeffs(Co, Rc, L1, RL, fs=fs_iir)
num4 = np.polymul([Rc * Co, 1.0], [Rd * Cd, 1.0])
den4 = np.polymul([L1 * Co, R1 * Co, 1.0], [L2 * Cd, R2 * Cd, 1.0])
b4, a4 = signal.bilinear(num4, den4, fs=fs_iir)

# 14-bit 定点量化（Q2.12 系数，验证硬件定点精度）
q_scale = 2**14
b2_q = np.round(b2 * q_scale) / q_scale
a2_q = np.round(a2 * q_scale) / q_scale
a2_q[0] = 1.0

print("Dominant 2nd-Order IIR Coefficients @ fs = 100 MHz (for APE Hardware):")
print(f"  Float b = {np.round(b2, 6)},  a = {np.round(a2, 6)}")
print(f"  Q14   b = {np.round(b2_q, 6)},  a = {np.round(a2_q, 6)}")

# 1) 频域对比（复现 Fig. 5 Bode: analog vs discretized/quantized）
f_eval = freq[freq <= 0.45 * fs_iir]
_, H_iir2 = signal.freqz(b2, a2, worN=f_eval, fs=fs_iir)
_, H_iir2q = signal.freqz(b2_q, a2_q, worN=f_eval, fs=fs_iir)
_, H_iir4 = signal.freqz(b4, a4, worN=f_eval, fs=fs_iir)

# 2) 时域对比：用 Spectre 真实 0.81A / 66ns 阶跃作为真值基准
r_66 = eda.run_spectre(
    pdn_scs, "ch03_pdn_66ns_ref",
    params={"i_step": "0.81", "t_rise": "66n", "t_stop": "1.2u"},
    verbose=False,
)
tr_66 = r_66["analyses"]["tran1"]
t_uni = np.arange(0.0, 1.2e-6, Ts)
icore_uni = np.interp(t_uni, tr_66["time"], tr_66["v_icore_probe:p"])
iload_spec = np.interp(t_uni, tr_66["time"], tr_66["v_iload_probe:p"])

iload_iir2  = signal.lfilter(b2, a2, icore_uni)
iload_iir2q = signal.lfilter(b2_q, a2_q, icore_uni)
iload_iir4  = signal.lfilter(b4, a4, icore_uni)

nrmse_2  = np.sqrt(np.mean((iload_iir2  - iload_spec)**2)) / 0.81 * 100.0
nrmse_2q = np.sqrt(np.mean((iload_iir2q - iload_spec)**2)) / 0.81 * 100.0
nrmse_4  = np.sqrt(np.mean((iload_iir4  - iload_spec)**2)) / 0.81 * 100.0
print(f"Time-domain 0.81A/66ns tracking NRMSE vs. Spectre Analog Ground Truth:")
print(f"  4th-order IIR (float) : {nrmse_4:.3f}%")
print(f"  2nd-order IIR (float) : {nrmse_2:.3f}%")
print(f"  2nd-order IIR (Q14)   : {nrmse_2q:.3f}%")

# 保存标称 PDN & IIR 参数供第 4、5、6 章直接使用
np.savez(
    eda.ch_sub(3, "data") / "ch03_pdn_iir_params.npz",
    Co=Co, Rc=Rc, L1=L1, RL=RL, Cd=Cd, Rd=Rd, L2=L2, Rp=Rp,
    fs_iir=fs_iir, b2=b2, a2=a2, b4=b4, a4=a4,
)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.6))

ax1.semilogx(freq, 20 * np.log10(np.abs(H_spec)), color="black", lw=2.4, label="Spectre Analog RLC PDN")
ax1.semilogx(f_eval, 20 * np.log10(np.abs(H_iir4)), color="royalblue", ls="--", lw=1.8, label="Discretized 4th-Order IIR ($f_s=100$ MHz)")
ax1.semilogx(f_eval, 20 * np.log10(np.abs(H_iir2q)), color="crimson", ls=":", lw=2.2, label="Quantized Q14 2nd-Order IIR (APE Hardware)")
ax1.axvspan(1e4, 3e6, color="lightgreen", alpha=0.18, label="VR Regulation Band")
ax1.set_xlim(1e4, 4.5e7)
ax1.set_ylim(-45, 8)
ax1.set_xlabel("Frequency [Hz]")
ax1.set_ylabel("$|H_{PDN}|$ [dB]")
ax1.set_title("Analog Spectre PDN vs. Discretized / Quantized IIR (Fig. 5)")
ax1.legend(loc="lower left", fontsize=8.3)

ax2.plot(t_uni * 1e6, icore_uni, color="gray", ls="--", lw=1.5, label="Input $I_{Core}(t)$ (0.81 A / 66 ns)")
ax2.plot(t_uni * 1e6, iload_spec, color="black", lw=2.5, label="Spectre Analog Truth $I_{Load}(t)$")
ax2.plot(t_uni * 1e6, iload_iir2q, color="crimson", ls=":", lw=2.3,
         label=f"Hardware Q14 2nd-Order IIR (NRMSE = {nrmse_2q:.2f}%)")
ax2.set_xlim(0.0, 0.85)
ax2.set_xlabel("Time [$\\mu$s]")
ax2.set_ylabel("Current [A]")
ax2.set_title("Time-Domain Tracking: Hardware IIR vs. Spectre Analog PDN")
ax2.legend(loc="lower right", fontsize=8.5)

fig.tight_layout()
eda.save_fig(fig, "ch03_iir_vs_spectre_pdn.png")
plt.show()
"""))

# ============================================================================
# Section 3.6: Summary & Transition to Ch04
# ============================================================================
cells.append(md_cell(r"""
## 3.5 本章总结与通往第 4 章的钥匙

通过真实 Cadence Spectre `ac` + `tran` 仿真，我们一举打通了 **VLSI_Shan** 架构最关键的物理桥梁：
1. **为什么 1st Droop 无法被 10-MHz VR 消除？** 它发生在 $f_{n2} \approx 47\text{ MHz}$（持续仅 $\sim 10\text{ ns}$），远在开关电源物理带宽之外，只能靠片上去耦 $C_D$ 和低电感封装 $L_2$ 抑制；
2. **为什么 $I_{\text{Load}}$ 才是 DC-DC 调节器真正应该追踪的目标？** 穿过 PDN 后，高频毛刺被天然滤除，VR 只需在 $\le 2\text{--}3\text{ MHz}$ 带宽内精准追踪低频包络 $I_{\text{Load}} = H_{\text{PDN}}(I_{\text{Core}})$，即可将 2nd Droop 从 72 mV 压到 < 6 mV；
3. **极轻量硬件映射**：仅用一个 **2 阶 Q14 定点 IIR 滤波器**，就能以 **$< 0.5\%$ NRMSE** 精确复刻四阶模拟 RLC PDN 的动态电流行为！

### 通往第 4 章的核心问题
既然我们知道 VR 只在乎经过 $H_{\text{PDN}}$ 过滤后的低频包络 $I_{\text{Load}}$，那我们在数字 CPU/NPU 里插功耗监测器（Transition Detectors, TDs）来**提前 1 个周期预测功耗**时，还需要像前人（ISSCC'24 [8]）那样暴力插 150 多个 TD 去追踪每一个高频毛刺吗？
**当然不需要！** 第 4 章我们将用 **Cadence Xcelium 25.03** 跑真实可综合迷你 xPU/NPU Verilog RTL，并把刚推导出的 $H_{\text{PDN}}$ 嵌入 Lasso 损失函数，亲手复现论文 **Fig. 3 & Fig. 4**：仅用 **78 个稀疏 TD** 就把 $I_{\text{Load}}$ 预测误差从 **6.0% 狠狠砍到 1.5%**！
"""))

nb_path = eda.ch_nb_path(3)
write_notebook(cells, nb_path)
print(f"Wrote {nb_path}")
execute_notebook(nb_path)
