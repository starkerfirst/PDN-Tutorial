"""
Build and execute Chapter 02 Notebook:
  02_feedback_pcmc_and_stability.ipynb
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
# 第 2 章：反馈控制环路、峰值电流模控制（PCMC）与稳定性设计
### —— 从开环崩溃到 Cadence Spectre `stb` 相位裕度实测，复现 VLSI_Shan Fig. 7 模拟环路与 Fig. 8 被动压降（48 mV）

> **衔接第 1 章的悬念**：在第 1 章，我们用真实 TSMC 28nm 功率管搭好了 10 MHz 同步 Buck 功率级并复现了 90.1% 效率。但那时负载电流是静止不动的。真实 AI 处理器（RISC-V + NPU）的电流会在 **66 ns 内暴涨 0.81 A**！这一章将零基础手把手讲透模拟电源控制最核心的三座大山：
> 1. **为什么需要负反馈？**（开环 Buck 在阶跃负载下如何直接崩溃）
> 2. **为什么反馈环路会“抽风振荡”？**（零基础讲清拉普拉斯 $s$ 域、波特图、极点/零点、相位裕度与 Cadence Spectre `stb` 仿真）
> 3. **为什么 VLSI_Shan Fig. 7 采用“峰值电流模控制（PCMC）+ Type-II 补偿器 + 斜坡补偿”？**（并亲手通过两次“故意搞坏它”破坏实验，亲眼见证 **次谐波振荡** 与 **相位裕度崩塌振铃**，最后复现论文 Fig. 8 中 Reactive Only 模式下 **48 mV** 的经典被动压降天花板！）
"""))

# ============================================================================
# Section 2.1 & 2.2: Zero-background Feedback, s-domain, Bode, Phase Margin
# ============================================================================
cells.append(md_cell(r"""
## 2.1 为什么开环电源必然失败？与负反馈的直觉

在开环 Buck 中，如果控制器只给功率管一个固定占空比 $D = 0.52$，静态轻载 $0.1\text{ A}$ 时 $V_O = 0.90\text{ V}$。一旦 NPU 满载启动（$I_{\text{Load}}$ 跳变到 $0.91\text{ A}$），功率级串联总内阻（$R_{\text{on}} + R_{\text{route}} + R_{\text{DCR}} \approx 0.35\ \Omega$）上多出了 $\Delta I \cdot R_{\text{eff}} \approx 0.81 \times 0.35 \approx \mathbf{284\text{ mV}}$ 的欧姆压降！开环电源完全不知道 $V_O$ 掉了，于是 $V_O$ 会**永久掉在 $0.62\text{ V}$ 左右**——数字电路瞬间时序违例死机！

解决办法是构成**负反馈闭环（Negative Feedback Loop）**：
1. 实时拿输出电压 $V_O$ 与精准基准电压 $V_{\text{REF}} = 0.90\text{ V}$ 做差，得到误差 $e(t) = V_{\text{REF}} - V_O(t)$；
2. 用**误差放大器（Error Amplifier）**把微小误差放大成控制指令 $V_C(t)$；
3. 当 $V_O$ 偏低（$e > 0$）时，拉高 $V_C \Rightarrow$ 增大占空比 $D \Rightarrow$ 泵入更多电感电流 $I_L \Rightarrow$ 把 $V_O$ 顶回 $0.90\text{ V}$！

---

## 2.2 零基础热身课堂：用最简 RC/LC 滤波器和“淋浴调水温”，彻底吃透 $s$ 域、波特图与相位裕度

> **【先给初学者吃一颗定心丸】**  
> 第 2 章通常是数字芯片同学跨入电源领域的**第一道最陡峭的坡**——满屏的 $s$ 域、波特图、极点、零点、相位裕度、Type-II 补偿看起来像天书。其实你完全不用背控制理论课本，**先看下面这张三联入门图，再读 4 段大白话**，5 分钟就能彻底打通任督二脉！

![零基础控制环路入门图：一阶 RC vs 二阶 LC 波特图悬崖对比（左）、相位裕度的时域阶跃振铃直观含义（中）、Type-II 补偿器三区段拯救相位裕度解剖（右）](figures/ch02_bode_and_type2_primer.png)

### 1. 什么是 $s$、波特图、极点与零点？（对照上图 Panel A！）
它其实就是你学过的**傅里叶变换 / 滤波器频率响应**的连续时间写法——只要输入是频率为 $f$（角频率 $\omega = 2\pi f$）的正弦波，令 $s = j\omega$：
- 微分 $\frac{d}{dt}$ 就变成乘以 $s$，积分 $\int dt$ 就变成除以 $s$；
- 于是电感阻抗 $Z_L(s) = s L = j\omega L$（频率越高越“挡路”），电容阻抗 $Z_C(s) = \frac{1}{s C} = \frac{1}{j\omega C}$（频率越高越“短路”）。
- **波特图（Bode Plot）**就是把不同频率 $f$（横轴取对数 $\log_{10} f$）的正弦波依次送进电路，同时画两条曲线：
  - **上图（幅频曲线）**：输出比输入放大了多少倍，用分贝表示 $20\log_{10}|H(j2\pi f)|$（回顾第 0 章：`0 dB = 1倍`，`-20 dB = 0.1倍`，`-3 dB = 0.707倍`）；
  - **下图（相频曲线）**：输出波形比输入波形**晚到了多少度**（延迟 $180^\circ$ = 正好反相半个周期！）。
- **拿两个最简单的电路秒懂“极点”和“零点”（紧盯上图 Panel A 蓝线 vs 红虚线！）**：
  - **1 个极点（一阶 RC 低通滤波器，蓝线）**：传递函数 $\frac{1}{1 + s/\omega_p}$。频率低于拐角频率 $f_p$ 时信号原样通过（`0 dB`、延迟 `0°`）；一过 $f_p$，增益以温和的 **`-20 dB/dec`**（频率每翻 10 倍，幅值缩到 1/10）下滑，相位最多只延迟 **`-90°`**（非常安全，绝不会反相！）。
  - **2 个极点（二阶 LC 滤波器，红虚线）**：传递函数 $\frac{1}{1 + 2\zeta(s/\omega_{LC}) + (s/\omega_{LC})^2}$。在谐振频率 $f_{LC} = \frac{1}{2\pi\sqrt{LC}} = 157\text{ kHz}$ 处先鼓起一个危险尖峰，随后增益像断崖一样以 **`-40 dB/dec`** 暴跌，相位在极窄频段内瞬间狂掉 **`-180°`**（直接跌到自激振荡悬崖边！）。
  - **1 个零点（分子项 $1 + s/\omega_z$）**：刚好和极点相反——超过 $f_z$ 后，增益往上翘 **`+20 dB/dec`**，并且把延迟**往回拉提前 `+90°`**！它是模拟工程师拯救相位裕度的“救命绳索”！

### 2. 什么是相位裕度（Phase Margin）与增益裕度？（用“淋浴调水温”+ Panel B 秒懂！）
设反馈环路绕一圈的总放大倍数为**环路增益 $T(s)$**，闭环传递函数就是 $H_{\text{cl}}(s) = \frac{G(s)}{1 + T(s)}$。为什么负反馈会变成失控震荡？想象你在一家老旧酒店**调淋浴水温**：
- 正常**负反馈**是“水太冷 → 立刻开大热水；水太热 → 立刻关小热水”。
- **如果水管特别长（环路里极点太多，延迟整整慢了半拍 = `-180°`）**：你觉得水冷拼命开大热水，过了好几秒滚烫的水才冲出来，你惨叫着把热水拧死，等冷水冲出来你又猛开热水——**原本的“反向纠偏”因为晚了半拍，变成了“同向推波助澜（正反馈）”**！数学上就是：当 $|T(f_c)| = 1$（`0 dB`）且相位滞后达到 `-180°` 时，$T(j2\pi f_c) = -1 \implies 1 + T = 0 \implies H_{\text{cl}} \to \infty$，电路永动自激！

对照上图 **Panel B** 的三条阶跃曲线，牢记环路健康的三个黄金标尺：
1. **0-dB 穿越频率 / 环路带宽（Crossover Frequency, $f_c$）**：环路增益 $|T(f)|$ 刚好降到 `1 倍 (0 dB)` 的频率。$f_c$ 越高，电源救回压降的速度越快；但受 10 MHz 开关离散采样限制，一般只能做到 $f_{\text{SW}}/10 \sim f_{\text{SW}}/45$。
2. **相位裕度（Phase Margin, PM）**：在 $f_c$ 处，相位距离 `-180°` 悬崖还剩多少安全角度（$\text{PM} = 180^\circ + \angle T(f_c)$）：
   - **$\text{PM} \approx 60^\circ \sim 75^\circ$（Panel B 绿线）**：黄金设计区，一步到位、干脆利落几乎无振铃；
   - **$\text{PM} \approx 15^\circ$（Panel B 橙虚线）**：严重欠阻尼，负载一跳变就来回剧烈振铃；
   - **$\text{PM} \le 0^\circ$（Panel B 红点线）**：彻底失稳，永不停歇地自激振荡！
3. **增益裕度（Gain Margin, GM）**：在相位真正掉到 `-180°` 那个频率上，增益已经比 `0 dB` 低了多少 dB（通常要求 $> 10\text{ dB}$，确保反相时放大倍数远小于 1，吵不起来）。

### 3. 【跨过最难的坎】开关一直在 10 MHz 剧烈通断，凭什么能画连续的波特图？什么是 Ridley 采样双极点？
这是每一位严谨的博士生都会问的问题——用数字同学最熟的**“电影帧率 + 香农采样定理”**两句话讲透：
1. **开关平均与小信号线性化（State-Space Averaging, SSA）**：10 MHz 开关就像每秒拍 **1000 万帧**的电影；当你只关心几百 kHz 级别的慢动作负载变化时，人眼根本看不到单帧闪烁，只看到每帧的平均亮度——数学上就是把剧烈跳变的开关节点 $v_{\text{SW}}(t)$ 替换成周期平均值 $d(t)\cdot V_{\text{in}}$，再在稳态点附近拆成“直流 + 微小交流扰动”（$d = D + \hat{d},\; v_O = V_O + \hat{v}_O$），剧烈非线性的开关电路瞬间变成线性电路，直接就能画波特图！
2. **那如果信号变化逼近一半开关频率 $f_{\text{SW}}/2 = 5\text{ MHz}$ 呢？（Ridley 采样双极点 $H_e(s)$）**：回忆你学过的**香农采样定理**——每秒只采样 1000 万次（每个 100 ns 周期只能做一次 PWM 关断决策），超过奈奎斯特频率 $f_{\text{SW}}/2 = 5\text{ MHz}$ 时采样机制本身就会产生失真与强烈相位滞后！电源控制大师 Ridley 证明，这种逐周期采样效应在频域等价于在 $f_{\text{SW}}/2 = 5\text{ MHz}$ 处多出一对谐振双极点 $H_e(s) = \frac{1}{1 + s/(Q_p \omega_n) + s^2/\omega_n^2}$（占空比 $D > 0.5$ 且缺斜坡补偿时，$Q_p$ 爆表直接引发第 2.5 节的 5 MHz 倍周期振荡！）。

---

## 2.3 三大开关控制模式全景，以及为什么 VLSI_Shan 选择 PCMC + Type-II 补偿器？

在钻进 VLSI_Shan 的电路细节前，先花 30 秒看懂工业界开关电源的**三大控制流派**，你就不会以为“所有 Buck 都长一个样”：

| 控制模式 | 一句话直观机理 | 优点 | 短板 | 典型应用 |
| :--- | :--- | :--- | :--- | :--- |
| **电压模控制（VMC）** | 误差放大器输出 $V_C$ 直接与固定三角波比较，控制占空比 $D$ | 电路最简、抗电流噪声强 | 中间隔着 Panel A 的**二阶 LC 悬崖（-180°）**，极难补偿（需复杂 Type-III） | 低成本传统板级电源 |
| **峰值电流模（PCMC，VLSI_Shan 采用）** | 外环 $V_C$ 下达**目标电流指令**，10 MHz 内环逐周期盯紧电感电流一碰线就关断 | 把二阶 LC **降阶成温顺的一阶 RC（Panel A 蓝线）**；天然限流防烧管；**$V_C$ 直接对应电流，完美适配数字电流前馈！** | 需电流传感器；$D > 0.5$ 时需加斜坡补偿 | 绝大多数集成 IVR、**VLSI_Shan (VLSI'26)** |
| **恒定导通时间 / 迟滞控制（COT / Hysteretic）** | 不靠慢速误差放大器，输出电压一掉过门槛立刻强行开高侧管固定时长 $T_{\text{on}}$ | **瞬态响应极快**、无需复杂补偿器 | 轻重载切换时开关频率会飘动、对电容 ESR 纹波有要求 | 几十~上百 MHz 超高频 IVR / 手机 PMIC |

下面我们先看德州仪器经典应用笔记 **TI SLUA101A**（Unitrode U-97）中的标准峰值电流模控制（PCMC）原理图，再与 **VLSI_Shan Fig. 7** 的 10-MHz 28nm 闭环结构逐块对应：

![引自 Texas Instruments SLUA101A (Unitrode U-97), Fig. 1-1：带斜坡补偿的经典峰值电流模控制（PCMC）Buck 变换器电路原理图](figures/ref_ti_slua101_pcmc.png)

结合上图和下面 VLSI_Shan Fig. 7 的对应关系，你可以一眼看穿双环路的协同机制：

```
                     ┌──────────────────────────────────────────────────────────┐
                     │          外环：慢速电压反馈环 (Type-II OTA)              │
   V_REF ──(+)──┐    │     ┌──────────────┐                                     │
            e   ├───▶│ OTA │  gm*(Vref-Vo)├─▶ V_C ───┐                          │
   V_O   ──(-)──┘    │     └──────────────┘    │     │   (第6章前馈 V_FF        │
      ▲              │                     [Rz] [Cp] │    也将在此叠加!)        │
      │              │                     [Cz]  │   ▼                          │
      │              └──────────────────────┴────┴──(+)──┐  ┌─────┐             │
      │                                              PWM ├──┤ S Q ├──▶ DT/LS ──▶ 28nm Buck ──▶ L ──┬── V_O
      │   内环：10-MHz 逐周期快速峰值电流环         (-)──┘  │  RS │             │                  │
      │   V_sen_sum = Ri * I_L + V_slope(斜坡补偿)   ▲      │ R   │◀── 10MHz CLK                   C_O + R_C
      └──────────────────────────────────────────────┘      └─────┘
```

1. **为什么不用普通电压模控制（VMC），而用峰值电流模控制（PCMC）？**  
   普通电压模直接拿 $V_C$ 控制占空比，中间隔着 $L=120\text{ nH}$ 和 $C_O=8.6\ \mu\text{F}$ 构成的**二阶谐振双极点**（$f_{LC} = \frac{1}{2\pi\sqrt{L C_O}} = 156.7\text{ kHz}$），一过 $157\text{ kHz}$ 相位暴跌 $-180^\circ$，极难补偿！  
   而 **PCMC** 增加了一个每 100 ns 动作一次的**极速内环**：每个时钟上升沿 RS 锁存器置 1（高侧 PMOS 开，$I_L$ 线性爬升），一旦电流传感器检测到的 $R_i I_L + V_{\text{slope}}$ 碰到指令电压 $V_C$，PWM 比较器立刻把 RS 锁存器复位清 0（高侧关、低侧开）。这等于把电感强行变成了一个**受 $V_C$ 直接指挥的电压控制电流源** $\hat{i}_L \approx \hat{v}_C / R_i$！于是外环看到的被控对象降阶成了极其温顺的**一阶 $RC$ 负载极点 + ESR 零点**（含 5 MHz 采样双极点 $H_e(s)$）：
   $$G_{vc}(s) = \frac{\hat{v}_O(s)}{\hat{v}_C(s)} \approx \frac{1}{R_i} \cdot \frac{R_{\text{load}}(1 + s R_C C_O)}{1 + s (R_{\text{load}} + R_C) C_O} \cdot H_e(s)$$
   - 主极点：$f_{p,\text{load}} = \frac{1}{2\pi R_{\text{load}} C_O} \approx 9.3\text{ kHz}$（$R_{\text{load}}=2\ \Omega$）
   - ESR 零点：$f_{z,\text{ESR}} = \frac{1}{2\pi R_C C_O} = \frac{1}{2\pi \times 13.5\text{ m}\Omega \times 8.6\ \mu\text{F}} = \mathbf{1.37\text{ MHz}}$

   > **更深层的架构伏笔**：正是因为 PCMC 把控制接口 $V_C$ 直接定义为了“电感电流指令”（单位：A $\times R_i$），第 6 章的 **xPP + APE 预测出的目标电流 $I_{\text{Load}}[k+1]$ 才能通过 DAC 无缝线性加到 $V_C$ 上**，实现单周期精准电流引导！

2. **【由浅入深】什么是 OTA（跨导 $g_m$）？以及 Type-II 补偿器（$R_z, C_z, C_p$）三区段设计直觉（请回头对照 2.2 节入门图 Panel C！）**：  
   - **OTA（跨导放大器）vs 传统运放（Op-Amp）**：传统运放是“输入电压差 $\to$ 输出电压”，需要耗电的输出驱动级；集成芯片偏爱的 **OTA** 只有单级高阻输出，是“输入电压差 $\to$ 输出电流”：$I_{\text{out}} = g_m (V_{\text{REF}} - V_O)$，其中**跨导 $g_m$**（单位 $\text{A/V}$ 或西门子 $\text{S}$，如 $200\ \mu\text{S} = 200\ \mu\text{A/V}$）的含义极其简单——输入相差 `1 V` 时它往外吐 `200 µA` 电流！把这股电流直接灌进对地挂接的片上无源网络（$R_z$ 串联 $C_z$，再并联 $C_p$），既省电，又天然方便在第 6 章把前馈 DAC 电流直接并到同一个 `vc` 节点！
   - **对照 2.2 节图 Panel C 看懂 Type-II 的三段魔法**（表达式 $G_{\text{comp}}(s) = g_m \cdot Z_{\text{comp}}(s) \approx \frac{g_m}{s (C_z + C_p)} \cdot \frac{1 + s R_z C_z}{1 + s R_z \frac{C_z C_p}{C_z + C_p}}$）：
     - **低频蓝区（原点积分极点 $1/s$）**：直流处增益趋于无穷大 $\Rightarrow$ 迫使稳态误差 $V_{\text{REF}} - V_O$ 严格清零！但它自身先贡献了 `-90°` 相位滞后，加上被控对象的一阶极点 `-90°`，合起来已经逼近 `-180°` 悬崖了！
     - **中频绿区（放零点 $f_z = \frac{1}{2\pi R_z C_z} \approx 62\text{ kHz}$ 拯救相位！）**：$R_z$ 串联 $C_z$ 在中频造出一座宽阔的**“相位抬升小山丘（Phase Boost Hill）”**，恰好在目标带宽 $f_c \approx 214\text{ kHz}$ 处把相位硬生生往上托起 **`+67°`**，把总相位裕度稳稳拉回 **$\sim 72^\circ$**！此时增益平台恰好是常数 $g_m R_z$，令 $g_m R_z \cdot |G_{vc}(f_c)| = 1$ 就直接解出 **$R_z \approx 30\text{--}43\text{ k}\Omega$** 和 **$C_z \approx 60\text{ pF}$**！
     - **高频粉区（放小电容极点 $f_{p2} = \frac{1}{2\pi R_z C_p} \approx 1.5\text{ MHz}$）**：精准抵消输出电容的 ESR 零点（`1.37 MHz`），让高频增益迅速滚降，挡住 10 MHz 开关纹波窜回控制环引起误触发，由此定出 **$C_p \approx 2.5\text{ pF}$**！
   - **流片暗坑提示——前沿消隐（Leading-Edge Blanking, LEB）**：你在 `ch02_pcmc_tran.scs` 的 `pwm_rslatch` 参数里会看到 `t_blank = 6n`。为什么必须屏蔽前 6 ns？因为高侧 PMOS 导通瞬间，低侧体二极管反向恢复与 `SW` 节点寄生电容充放电会产生一个剧烈的 2–4 ns 电流尖峰；若没有 LEB 屏蔽，PWM 比较器会被尖峰误触发在 $t=1\text{ ns}$ 立刻提前关断！
"""))

# ============================================================================
# Section 2.4: Cadence Spectre STB Analysis (Exp 2.1)
# ============================================================================
cells.append(md_cell(r"""
## 2.4 工业界标准环路稳定性仿真：Cadence Spectre `stb` (`iprobe`) 与 Type-II 对比实验（Exp 2.1）

> **【首次使用 EDA 工具指南 #3】Cadence Spectre `stb` 稳定性分析与 `iprobe`（Tian 氏闭环环路增益法）**  
> - **它是做什么的？** 在模拟/电源芯片流片签核中，绝对禁止通过“剪断反馈线”来测开环增益——因为剪断反馈会立刻破坏晶体管的直流偏置工作点，并丢失断开点前后级之间的输入/输出阻抗加载效应！Cadence Spectre 的 **`stb`（Stability Analysis）** 引擎实现了业界公认的 **Tian 氏双向返回比算法**：只需在完整闭合的反馈路径上串联一个零电阻虚拟探针 **`iprobe`**，Spectre 会在完全保持真实闭环直流偏置与阻抗负载的前提下，在每个频点自动注入电压与电流双测试激励，精确提取复数环路增益 $T(j\omega)$、0-dB 穿越频率（`phaseMarginFreq`）、相位裕度（`phaseMargin`）和增益裕度（`gainMargin`）。
> - **在本论文复现中的意义**：直接定量验收 **VLSI_Shan Fig. 7** 模拟反馈环路的稳定性设计——验证我们为 Type-II 补偿器选取的 $R_z, C_z, C_p$ 是否在 $\sim 215\text{ kHz}$ 带宽处获得 $\sim 72^\circ$ 的黄金相位裕度，同时直观暴露“斜坡补偿不足在 $f_{\text{SW}}/2 = 5\text{ MHz}$ 触发奈奎斯特谐振尖峰”与“被动环路带宽受物理天花板锁死”的根因！

> **【10 秒读懂即将看到的 Spectre 小信号受控源语法】**  
> 在下面的稳定性网表 `ch02_pcmc_stb.scs`（及后续网表）里会出现三个模拟行为元件缩写，它们只是把线性比例关系画成了电路元件：  
> - **`vcvs`（压控电压源）**：输出电压 = 增益 × 控制端口电压（用于理想缓冲隔离或加法求和）；  
> - **`vccs`（压控电流源）**：输出电流 = 跨导 `gm` × 控制端口电压（把控制电压 `vc_eff` 变成受控电感电流）；  
> - **`ccvs`（流控电压源）**：输出电压 = 跨阻 `rm` × 探针电流（理想模拟电流传感器 $V_{\text{sen}} = R_i \cdot I_L$）。

下面我们先阅读 `spectre/ch02_pcmc_stb.scs`，再实时调用 Cadence Spectre 对比：
- **设计 A（健康 Type-II：$R_z = 43\text{ k}\Omega, C_z = 60\text{ pF}, C_p = 2.5\text{ pF}$）**
- **设计 B（【故意搞坏它】把零点电阻 $R_z$ 缩小到 $1\text{ k}\Omega$ 且 $C_z=200\text{ pF}$，撤销中频相位抬升！）**
- **设计 C（【故意搞坏它】占空比 $D=0.67$ 且关闭斜坡补偿 $m_a \to 0$，观测 $f_{\text{SW}}/2 = 5\text{ MHz}$ 奈奎斯特谐振尖峰飙升！）**
"""))

cells.append(code_cell(r"""
import sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt

PROJECT_ROOT = Path.cwd().parent if Path.cwd().name.startswith("ch0") else Path.cwd()
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import eda_runner as eda

eda.setup_plot_style()

stb_scs = eda.find_file("spectre", "ch02_pcmc_stb.scs", ch=2)
print("=== Cadence Spectre Stability Netlist: ch02_pcmc_stb.scs ===")
print(stb_scs.read_text(encoding="utf-8"))
"""))

cells.append(code_cell(r"""
# Exp 2.1: 运行 Cadence Spectre `stb` 对比三种环路配置
stb_cases = [
    ("Healthy Type-II (Rz=43k, Cz=60p, Cp=2.5p)",
     {"rz_val": "43k", "cz_val": "60p", "cp_val": "2.5p", "vo_ref": "0.90", "m_a": "5.0e6"},
     "forestgreen", "-"),
    ("Broken Type-II (Rz=1k, Cz=200p -> Low PM!)",
     {"rz_val": "1k", "cz_val": "200p", "cp_val": "2.5p", "vo_ref": "0.90", "m_a": "5.0e6"},
     "crimson", "--"),
    ("Weak Slope Comp at D=0.67 (m_a=2.5e6 -> 5MHz Peaking)",
     {"rz_val": "43k", "cz_val": "60p", "cp_val": "2.5p", "vo_ref": "1.20", "m_a": "2.5e6"},
     "darkorange", "-."),
]

fig, (ax_mag, ax_ph) = plt.subplots(2, 1, figsize=(10.5, 6.8), sharex=True)

for label, params, col, ls in stb_cases:
    res = eda.run_spectre(stb_scs, run_name=f"ch02_stb_{col}", params=params, verbose=False)
    stb = res["analyses"]["stb1"]
    mgn = res["stb_margins"].get("stb1", {})
    freq = stb["freq"]
    # Spectre `stb` convention: negative feedback loopGain = -T(s), so return ratio T = -loopGain
    T_s = -stb["loopGain"]
    mag_db = 20.0 * np.log10(np.abs(T_s) + 1e-18)
    # Unwrapped phase of T(s) in degrees (starts near -90 deg for integrator, crosses -180 deg at GM)
    ph_deg = np.rad2deg(np.unwrap(np.angle(T_s)))
    # Shift phase so DC starts around -90 deg (integrator)
    while ph_deg[0] > 0:
        ph_deg -= 360.0
    while ph_deg[0] < -180:
        ph_deg += 360.0

    fc = mgn.get("phaseMarginFreq", np.nan)
    pm = mgn.get("phaseMargin", np.nan)
    gm = mgn.get("gainMargin", np.nan)
    print(f"{label:54s} | fc = {fc/1e3:6.1f} kHz | PM = {pm:5.1f} deg | GM = {gm:5.1f} dB")

    ax_mag.semilogx(freq, mag_db, color=col, ls=ls, lw=2.0,
                    label=f"{label}  ($f_c$={fc/1e3:.0f} kHz, PM={pm:.1f}°)")
    ax_ph.semilogx(freq, ph_deg, color=col, ls=ls, lw=2.0)

    if np.isfinite(fc):
        ax_mag.scatter([fc], [0.0], color=col, s=55, zorder=5)
        ax_ph.scatter([fc], [pm - 180.0], color=col, s=55, zorder=5)

ax_mag.axhline(0.0, color="black", lw=1.0, ls=":")
ax_mag.axvline(5.0e6, color="purple", lw=1.0, ls=":", alpha=0.7)
ax_mag.text(5.3e6, 25, "$f_{SW}/2 = 5$ MHz\n(Nyquist double pole)", color="purple", fontsize=8.8)
ax_mag.set_ylabel("Loop Gain $|T(j\\omega)|$ [dB]")
ax_mag.set_ylim(-50, 75)
ax_mag.set_title("Exp 2.1: Cadence Spectre `stb` Loop-Gain Bode Plot (Tian `iprobe` Method)")
ax_mag.legend(loc="lower left", fontsize=8.4)

ax_ph.axhline(-180.0, color="crimson", lw=1.2, ls=":", label="Instability Cliff ($-180^\\circ$, PM = 0°)")
ax_ph.axhline(-120.0, color="forestgreen", lw=1.0, ls=":", alpha=0.7, label="Target Boundary ($-120^\\circ$, PM = 60°)")
ax_ph.set_ylabel("Loop Phase $\\angle T(j\\omega)$ [deg]")
ax_ph.set_xlabel("Frequency [Hz]")
ax_ph.set_ylim(-260, -40)
ax_ph.legend(loc="lower left", fontsize=8.5)

fig.tight_layout()
eda.save_fig(fig, "ch02_spectre_stb_bode.png")
plt.show()
"""))

# ============================================================================
# Section 2.5: Break-It 2B — Subharmonic Oscillation & Slope Compensation (Exp 2.2)
# ============================================================================
cells.append(md_cell(r"""
## 2.5 【反面破坏实验】占空比 $D > 0.5$ 的隐形杀手：次谐波振荡与斜坡补偿（Exp 2.2）

看刚才的橙色曲线，在 $f_{\text{SW}}/2 = 5\text{ MHz}$ 处鼓起了一个惊人的谐振峰！这是峰值电流模控制（PCMC）最著名、最令初学者困惑的物理现象——**次谐波振荡（Subharmonic Oscillation）**。

### 零基础 3 行几何推导（配合 TI SLUA101A Fig. 2-1，无需高等数学！）

![引自 Texas Instruments SLUA101A, Fig. 2-1：峰值电流模变换器开环次谐波振荡的几何机理——(a) D<0.5 扰动收敛；(b) D>0.5 扰动倍周期发散；(c) 注入斜坡补偿 -m 后在 D>0.5 下瞬间稳定收敛](figures/ref_ti_slua101_subharm.png)

对照上图 (a)(b)(c) 蓝线（稳态）与红线（扰动），假设芯片运行在 $V_O = 1.20\text{ V}$（从 $V_{\text{in}}=1.8\text{ V}$ 降压，此时占空比 $D = 1.2/1.8 = 0.67 > 0.5$），没有人工斜坡补偿（$m_a = 0$）：
1. 假设第 $k$ 个周期开始时，电感电流比稳态高了一个极微小的噪声 $\Delta I_0$。因为峰值上限被 $V_C$ 钉死，上升斜率 $S_1 = \frac{V_{\text{in}}-V_O}{L}$ 不变，所以电感电流会**提前** $\Delta t = \Delta I_0 / S_1$ 碰到上限而关断；
2. 提前关断意味着低侧续流时间**拉长**了 $\Delta t$，于是下降段（斜率 $S_2 = \frac{V_O}{L}$）会多跌下去 $\Delta I_1 = -S_2 \Delta t = -\frac{S_2}{S_1} \Delta I_0$；
3. 利用伏秒平衡 $\frac{S_2}{S_1} = \frac{D}{1-D}$：
   $$\Delta I_1 = -\frac{D}{1-D} \Delta I_0$$
   - 当 $D < 0.5$ 时，$\left|\frac{D}{1-D}\right| < 1$，扰动每周期自动衰减消失；
   - **一旦 $D > 0.5$（例如 $D = 0.67 \Rightarrow \frac{D}{1-D} = 2.0$）**：每过一个周期，扰动就反向**放大 2 倍**！电感电流瞬间陷入“一个大脉冲、一个小脉冲、一个大脉冲、一个小脉冲”的 **5 MHz 倍周期混沌振荡**！

### 绝妙的解法：人工斜坡补偿（Slope Compensation，`slope_ramp.va`）
在电流采样信号 $V_{\text{sen}}(t) = R_i I_L(t)$（把电感电流乘上采样增益 $R_i = 0.5\ \Omega$ 换算成电压后，上升斜率记为 $S_n = R_i S_1 = R_i \frac{V_{\text{in}}-V_O}{L}$，下降斜率记为 $S_f = R_i S_2 = R_i \frac{V_O}{L}$，单位均为 $\text{V/s}$！）上，叠加一个与 10 MHz 时钟同步的线性锯齿斜坡 $V_{\text{slope}}(t) = m_a \cdot t$（斜率 $m_a$，单位同样是 $\text{V/s}$；在几何上等价于把比较器顶部上限线往下倾斜斜率 $-m_a$，如图 (c) 所示！）。这样一来，初始误差想要提前撞线变得更难、下降段放大的幅度也被瞬间砍半，新的逐周期扰动传播系数变为：
$$\alpha = -\frac{S_f - m_a}{S_n + m_a}, \quad \text{其中 } S_n = R_i \frac{V_{\text{in}}-V_O}{L},\ S_f = R_i \frac{V_O}{L}\ \text{（单位：V/s）}$$
只要人工斜坡满足 **$m_a \ge \frac{1}{2} S_f$**（对 $V_O=1.3\text{ V}, R_i=0.5\ \Omega, L=120\text{ nH}$，即 $m_a \ge 2.7\times 10^6\text{ V/s}$；工程取 $m_a = 6.0\times 10^6\text{ V/s}$），即使 $D$ 高达 $0.75$，$|\alpha| < 1$ 也无条件成立，一高一低的跷跷板振荡瞬间熄火！

下面我们在 **真实 TSMC 28nm BSIM4 + Verilog-A 10 MHz 开关瞬态网表（`spectre/ch02_pcmc_tran.scs`）** 中，亲手把 `m_a` 设为 `0` 看它发疯，再设为 `6.0e6` 看它一秒驯服！
"""))

cells.append(code_cell(r"""
# Exp 2.2: 真实 TSMC 28nm 10-MHz 开关瞬态——关闭 vs 开启斜坡补偿 (Vo=1.20V, D≈0.70 > 0.5)
tran_scs = eda.find_file("spectre", "ch02_pcmc_tran.scs", ch=2)

r_noslope = eda.run_spectre(
    tran_scs, "ch02_subharm_off",
    params={
        "vo_ref": "1.20", "m_a": "0",
        "i_low": "0.35", "i_high": "0.35",
        "vc_init": "0.45", "t_stop": "2.6u",
    },
)
r_slope = eda.run_spectre(
    tran_scs, "ch02_subharm_on",
    params={
        "vo_ref": "1.20", "m_a": "6.0e6",
        "i_low": "0.35", "i_high": "0.35",
        "vc_init": "0.65", "t_stop": "2.6u",
    },
)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.0, 6.2), sharex=True)

for ax, res, title, col in [
    (ax1, r_noslope, "BROKEN: Slope Comp OFF ($m_a = 0$, $D \\approx 0.70 > 0.5$) -> Period-Doubling Subharmonic Oscillation!", "crimson"),
    (ax2, r_slope,   "FIXED: Slope Comp ON ($m_a = 6.0$ MV/s $> 0.5 S_f$) -> Clean 10-MHz Cycle-by-Cycle Lock!", "forestgreen"),
]:
    tr = res["analyses"]["tran1"]
    t_ns = tr["time"] * 1e9
    m = (t_ns >= 1500.0) & (t_ns <= 2500.0)  # 10 consecutive 100-ns cycles
    tm = t_ns[m] - 1500.0
    il = tr["v_il_sense:p"][m]
    v_sum = tr["v_sen_sum"][m]
    vc = tr["vc"][m]

    ax.plot(tm, il, color=col, lw=2.0, label="Inductor Current $I_L(t)$ [A]")
    ax_r = ax.twinx()
    ax_r.plot(tm, v_sum, color="steelblue", lw=1.2, alpha=0.75, label="$R_i I_L + V_{slope}$ [V]")
    ax_r.plot(tm, vc, color="black", ls="--", lw=1.3, label="Control Command $V_C$ [V]")
    ax_r.set_ylabel("Comparator Nodes [V]", color="steelblue")
    ax.set_ylabel("$I_L$ [A]", color=col)
    ax.set_title(title)

    # Collect legends cleanly
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax_r.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower right", fontsize=8.3)

ax2.set_xlabel("Time across 10 Switching Cycles [ns]  ($T_{SW} = 100$ ns)")
fig.tight_layout()
eda.save_fig(fig, "ch02_subharmonic_slope_comp.png")
plt.show()
"""))

# ============================================================================
# Section 2.6: Full 10-MHz Closed-Loop Load-Step Comparison (Exp 2.3)
# ============================================================================
cells.append(md_cell(r"""
## 2.6 全 10-MHz 28nm 闭环负载阶跃对比：亲眼见证被动反馈的 48 mV 物理天花板（Exp 2.3）

现在，我们给这颗真实的 TSMC 28nm 10-MHz 同步 Buck 施加 **VLSI_Shan 论文 Fig. 8 同款 AI 处理器负载阶跃**：
$$I_{\text{Load}}: 0.10\text{ A} \xrightarrow{\ 66\text{ ns}\ } 0.91\text{ A} \quad (\Delta I = 0.81\text{ A})$$

我们在 Cadence Spectre 上同台竞技三种情况：
1. **无反馈（开环固定占空比）**：模拟把反馈环彻底拔掉（`gm_ea = 0` 且固定占空比），亲眼看 $V_O$ 永久塌方；
2. **坏 Type-II 补偿器（$R_z = 1\text{ k}\Omega, C_z = 200\text{ pF}, \text{PM} \approx 10^\circ$）**：看相位裕度不足如何在负载阶跃后引发剧烈的 180 mV 峰峰值持续振铃；
3. **精心补偿的 Type-II 闭环 PCMC（$R_z = 43\text{ k}\Omega, C_z = 60\text{ pF}, C_p = 2.5\text{ pF}, \text{PM} \approx 72^\circ$）**：这就是 **VLSI_Shan Fig. 8 左下角 "Proactive OFF"（纯被动反馈模式）**——系统极其稳定、毫无振铃，但你将会看到它依然无奈地跌落了 **$\approx 48\text{ mV}$**！
"""))

cells.append(code_cell(r"""
# Exp 2.3: 0.81 A / 66 ns 负载阶跃三模式对比（真实 TSMC 28nm BSIM4 + Verilog-A PCMC）
# 1) 模拟开环固定占空比（采用 Ch01 固定占空比网表加阶跃负载，或令 gm_ea=1e-12 锁死 vc！）
r_open = eda.run_spectre(
    tran_scs, "ch02_step_openloop",
    params={
        "gm_ea": "1p", "rz_val": "43k", "cz_val": "60p", "cp_val": "2.5p",
        "m_a": "5.0e6", "vc_init": "0.43",
        "i_low": "0.10", "i_high": "0.91", "t_step": "1.5u", "t_edge": "66n", "t_stop": "6.0u",
    },
)

# 2) 坏 Type-II 补偿器 (PM ~ 10 deg -> 剧烈振铃)
r_bad = eda.run_spectre(
    tran_scs, "ch02_step_bad_type2",
    params={
        "gm_ea": "200u", "rz_val": "1.0k", "cz_val": "200p", "cp_val": "2.5p",
        "m_a": "5.0e6", "vc_init": "0.50",
        "i_low": "0.10", "i_high": "0.91", "t_step": "1.5u", "t_edge": "66n", "t_stop": "6.0u",
    },
)

# 3) 健康 Type-II 闭环 PCMC (PM ~ 72 deg -> 复现 VLSI_Shan Fig. 8 Proactive OFF: ~48 mV droop!)
r_good = eda.run_spectre(
    tran_scs, "ch02_step_good_pcmc",
    params={
        "gm_ea": "200u", "rz_val": "43k", "cz_val": "60p", "cp_val": "2.5p",
        "m_a": "5.0e6", "vc_init": "0.50",
        "i_low": "0.10", "i_high": "0.91", "t_step": "1.5u", "t_edge": "66n", "t_stop": "6.0u",
    },
)

def summarize_step(name, res):
    tr = res["analyses"]["tran1"]
    t = tr["time"]
    vo = tr["vo"]
    il = tr["v_il_sense:p"]
    pre = vo[(t >= 1.0e-6) & (t < 1.48e-6)].mean()
    post = vo[t >= 1.5e-6]
    droop_mv = (pre - post.min()) * 1e3
    v_end = vo[t >= 5.5e-6].mean()
    print(f"{name:38s} | V_pre={pre:.4f}V | Droop={droop_mv:5.1f} mV | V_end={v_end:.4f}V")
    return t * 1e6, vo, il, tr["vc"], droop_mv

t_o, vo_o, il_o, vc_o, d_o = summarize_step("Open-Loop (Feedback Disabled)", r_open)
t_b, vo_b, il_b, vc_b, d_b = summarize_step("Broken Type-II (PM ~ 10 deg)", r_bad)
t_g, vo_g, il_g, vc_g, d_g = summarize_step("Healthy Type-II PCMC (Proactive OFF)", r_good)

# 保存供第 6 章与 Proactive ON 直接叠加对比
np.savez(eda.ch_sub(2, "data") / "ch02_reactive_pcmc_step.npz", t_us=t_g, vo=vo_g, il=il_g, vc=vc_g, droop_mv=d_g)

fig, axes = plt.subplots(3, 1, figsize=(11.0, 8.2), sharex=True)

axes[0].plot(t_o, vo_o, color="gray", ls=":", lw=1.8, label=f"Open-Loop (No Feedback): Collapses ({d_o:.0f} mV!)")
axes[0].plot(t_b, vo_b, color="crimson", ls="--", lw=1.6, label=f"Broken Type-II (PM~10°): Severe Ringing ({d_b:.0f} mV)")
axes[0].plot(t_g, vo_g, color="royalblue", lw=2.2, label=f"Healthy Type-II PCMC (VLSI_Shan Proactive OFF): {d_g:.1f} mV Droop")
axes[0].axhline(0.90, color="black", ls=":", lw=0.9)
axes[0].axvline(1.50, color="purple", ls="--", lw=1.0, alpha=0.7)
axes[0].set_ylabel("Output Voltage $V_O$ [V]")
axes[0].set_ylim(0.68, 0.94)
axes[0].set_title("Exp 2.3: 0.81-A / 66-ns Load Step on 28nm 10-MHz PCMC Buck (Spectre BSIM4)")
axes[0].legend(loc="lower right", fontsize=8.6)

axes[1].plot(t_g, il_g, color="forestgreen", lw=1.7, label="Inductor Current $I_L(t)$ (Healthy PCMC)")
axes[1].plot(t_b, il_b, color="crimson", ls="--", lw=1.2, alpha=0.75, label="$I_L(t)$ (Broken Type-II Ringing)")
# 画出负载电流阶跃目标
t_ref = np.array([0.5, 1.5, 1.566, 6.0])
i_ref = np.array([0.10, 0.10, 0.91, 0.91])
axes[1].plot(t_ref, i_ref, color="black", lw=1.6, ls="-.", label="Processor Load Step $I_{Load}$ (0.10 -> 0.91 A in 66 ns)")
axes[1].set_ylabel("Current [A]")
axes[1].legend(loc="lower right", fontsize=8.6)

axes[2].plot(t_g, vc_g, color="darkorange", lw=2.0, label="Error Amp Output $V_C(t)$ (Healthy Type-II: Slow Reactive Climb!)")
axes[2].plot(t_b, vc_b, color="crimson", ls="--", lw=1.3, alpha=0.8, label="$V_C(t)$ (Broken Type-II Oscillating)")
axes[2].set_ylabel("Control Voltage $V_C$ [V]")
axes[2].set_xlabel("Time [$\\mu$s]  (Load step occurs at $t = 1.50\\ \\mu$s)")
axes[2].set_xlim(1.0, 6.0)
axes[2].legend(loc="lower right", fontsize=8.6)

fig.tight_layout()
eda.save_fig(fig, "ch02_pcmc_load_step_comparison.png")
plt.show()
"""))

# ============================================================================
# Section 2.7: Summary & Transition to Ch03
# ============================================================================
cells.append(md_cell(r"""
## 2.7 本章总结：为什么纯被动反馈（Reactive）注定突破不了 48 mV？

请盯着上面 **Exp 2.3** 的中间图和底图看 10 秒钟——那就是整篇 **VLSI_Shan (VLSI 2026)** 论文诞生的根本物理原因：
1. 在 $t = 1.50\ \mu\text{s}$ 时，处理器电流 $I_{\text{Load}}$ 在 **66 ns** 内就冲到了 $0.91\text{ A}$；
2. 可是误差放大器的指令 $V_C(t)$ 必须**先等 $V_O$ 跌下去产生足够大的误差电压**，再穿过带宽仅 $\sim 220\text{ kHz}$ 的 Type-II 补偿器慢慢爬坡——结果电感电流 $I_L(t)$ 足足落后了将近 **$1\ \mu\text{s}$** 才追上 $I_{\text{Load}}$！
3. 在这整整 $1\ \mu\text{s}$ 的“反应迟钝窗口”里，芯片所需的全部缺口电荷 $\Delta Q = \int (I_{\text{Load}} - I_L)\,dt$ 只能全靠输出电容 $C_O$ 自己放血硬扛，硬生生拉出了 **$\sim 48\text{ mV}$ 的片外电压跌落（Off-Chip Droop）**！

### 本章核心概念速查表

| 专业术语 | 一句话直觉 | 本章 Spectre 实测验证 |
| :--- | :--- | :--- |
| 穿越频率 / 环路带宽 ($f_c$) | 环路增益降到 0 dB 的频率，直接决定被动响应速度 | $f_c \approx 220\text{ kHz}$ ($f_{\text{SW}}/45$) |
| 相位裕度 (Phase Margin, PM) | 带宽处距离 $-180^\circ$ 振荡悬崖的安全角度，黄金值 $60^\circ\sim 75^\circ$ | 健康 $\approx 72^\circ$ vs 破坏 $\approx 10^\circ$（180 mV 振铃） |
| 峰值电流模控制 (PCMC) | 逐周期盯紧电感峰值电流，把二阶 $LC$ 降阶成一阶 $RC$ 并暴露出电流指令口 $V_C$ | 10-MHz 逐周期 RS 锁存复位 |
| Type-II 补偿器 ($R_z, C_z, C_p$) | 原点积分消除静差 + 中频零点拉高相位裕度 + 高频极点滤纹波 | $R_z=43\text{ k}\Omega, C_z=60\text{ pF}, C_p=2.5\text{ pF}$ |
| 斜坡补偿 ($m_a$) | $D>0.5$ 时消灭倍周期次谐波振荡的锯齿波注入 | $m_a=0$ 混沌振荡 vs $6\text{ MV/s}$ 完美锁频 |

### 通往第 3 章的下一个问题
在上面这张电路里，我们把处理器电流直接画在了片外电容 $C_O$ 旁边，**假设 $I_{\text{Load}} \equiv I_{\text{Core}}$**。但在真实封装与芯片上，VR 输出电容 $C_O$ 在 PCB 板上，而 RISC-V/NPU 晶体管在硅片内部——中间隔着**键合线、封装基板、PCB 走线和片上去耦电容（On-Die Decap）**组成的复杂 RLC 电网（**PDN**）！
那么芯片内部看到的真实电压跌落（**1st Droop vs 2nd Droop**）是什么？VR 看到的 $I_{\text{Load}}$ 与核电流 $I_{\text{Core}}$ 之间有什么精确的滤波关系？让我们进入 **第 3 章：PDN 物理建模与 IIR 滤波器设计（复现 Fig. 5）**！
"""))

nb_path = eda.ch_nb_path(2)
write_notebook(cells, nb_path)
print(f"Wrote {nb_path}")
execute_notebook(nb_path)
