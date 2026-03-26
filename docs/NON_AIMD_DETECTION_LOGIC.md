# 非AIMD任务自动异常检测：实现逻辑

## 总体设计思想

AIMD监控的是**时间序列的统计性质**，非AIMD任务监控的是**迭代优化的收敛过程**。核心区别：

| | AIMD | GEO_OPT / CELL_OPT | Single Point | Band / DOS |
|--|------|---------------------|--------------|------------|
| 有离子步 | 是（MD步） | 是（优化步） | 无 | 无 |
| 有SCF | 每步都有 | 每步都有 | 只有一次 | 只有一次 |
| 核心指标 | 统计量（均值、涨落） | 收敛指标（力、位移、应力） | SCF收敛 | SCF收敛 + 结果合理性 |
| 终止条件 | 跑够步数 | 收敛或达到MAX_ITER | SCF收敛 | SCF收敛 |

所有任务类型共享一个SCF检测模块，在此之上按任务类型叠加特有检测。

---

## 一、SCF收敛检测（所有任务通用）

### 数据源

CP2K .out 日志文件。每个SCF循环的关键行：

```
# OT方法的每次迭代
  1 OT DIIS     0.80E-01    0.3     0.00000193  -12345.6789012
  2 OT DIIS     0.80E-01    0.4     0.00000045  -12345.6789234

# 对角化方法的每次迭代
  1 P_Mix/Diag. 0.30E+00    0.5     0.01234567  -12345.6789012

# 收敛成功
  *** SCF run converged in    12 steps ***

# 收敛失败
  *** SCF run NOT converged ***

# 能量变化（OT迭代中第5列是密度矩阵变化，最后一列是总能量）
```

### 检测项 电子步时间、离子步时间、每个离子步scf迭代步数、单个离子步能量趋势、整体能量、力趋势

**1. 收敛/未收敛判定**

```
解析逻辑:
  扫描日志，找到每个SCF块（从"SCF WAVEFUNCTION OPTIMIZATION"到"converged"或"NOT converged"）
  记录: {离子步序号, 收敛状态(bool), 迭代次数, 最终能量, 最终密度矩阵变化}

判据:
  出现 "NOT converged" → 严重告警
  该步之后的所有结果（力、能量、应力）均不可信
```

**2. SCF迭代次数异常**

```
方法:
  统计所有离子步的SCF迭代次数
  计算均值μ和标准差σ

判据:
  某步迭代次数 > μ + 3σ → 预警（该步的原子构型导致电子结构难以收敛）
  
GEO_OPT特殊考虑:
  前几步迭代次数偏多是正常的（初始结构离平衡远）
  后期迭代次数应趋于稳定且较少
  如果后期反而增多 → 优化方向可能有问题
```

**3. SCF收敛模式分析**

```
从每个SCF块中提取逐次迭代的能量序列 E_scf[1], E_scf[2], ...

模式A: 单调下降 → 正常
模式B: 先震荡后收敛 → 预条件器不够好，但最终没问题
模式C: 持续震荡不收敛 → OT的MINIMIZER需要换（DIIS→CG），或对角化的ALPHA需要降低
模式D: 单调下降但极慢 → 预条件器选择不当，换PRECONDITIONER

分类方法:
  计算能量差序列 dE[i] = E_scf[i+1] - E_scf[i]
  if all(dE < 0):                          → 模式A
  elif dE有正有负 but 最终收敛:            → 模式B
  elif dE有正有负 and 未收敛:              → 模式C
  elif all(dE < 0) but |dE|下降极慢:       → 模式D
  
  "极慢"的判定: 最后5次迭代的|dE|平均值 > EPS_SCF × 10
```

---

## 二、GEO_OPT 检测

### 数据源

CP2K .out 日志中每个优化步输出的收敛信息：

```
 --------  Informations at step =     5 ------------
  Optimization Method  =                 BFGS
  Total Energy         =       -12345.678901234
  Real energy change   =        -0.0001234567
  Decrease expected    =                   YES
  Used time            =              123.456

  Convergence check :
  Max. step size       =         0.0012345678
  Conv. limit for step =         0.0030000000
  Convergence in step  =                   YES
  RMS step size        =         0.0005678901
  Conv. limit for RMS  =         0.0015000000
  Convergence in RMS   =                   YES
  Max. gradient        =         0.0004321098
  Conv. limit for grad =         0.0004500000
  Convergence in grad  =                   YES
  RMS gradient         =         0.0001234567
  Conv. limit for RMS  =         0.0003000000
  Convergence in RMS   =                   YES
 ---------------------------------------------------
```

### 提取字段

```
每个优化步提取:
  step_number:         int
  total_energy:        float (a.u.)
  energy_change:       float (a.u.)
  max_displacement:    float (Bohr)
  rms_displacement:    float (Bohr)
  max_gradient:        float (Hartree/Bohr)
  rms_gradient:        float (Hartree/Bohr)
  max_disp_converged:  bool
  rms_disp_converged:  bool
  max_grad_converged:  bool
  rms_grad_converged:  bool
  wall_time:           float (s)

正则表达式模式:
  total_energy:     r"Total Energy\s+=\s+([-\d.]+)"
  energy_change:    r"Real energy change\s+=\s+([-\d.]+)"
  max_displacement: r"Max\. step size\s+=\s+([\d.]+)"
  rms_displacement: r"RMS step size\s+=\s+([\d.]+)"
  max_gradient:     r"Max\. gradient\s+=\s+([\d.]+)"
  rms_gradient:     r"RMS gradient\s+=\s+([\d.]+)"
  converged_flag:   r"Convergence in (step|RMS|grad)\s+=\s+(YES|NO)"
```

### 检测项

**1. 整体收敛判定**

```
判据:
  四个指标全部为YES → 收敛成功
  达到MAX_GEO_ITERATIONS仍有指标为NO → 收敛失败

收敛失败的细分诊断:
  if max_gradient未收敛 but 其他三项已收敛:
    → 个别原子受力大，可能是局部结构不合理
    → 建议: 检查受力最大的原子，可能需要手动调整位置

  if max_displacement未收敛 but 力已收敛:
    → 优化步长设置问题
    → 建议: 减小TRUST_RADIUS或MAX_STEP_SIZE

  if 所有指标都未收敛:
    → 初始结构太差或优化器不适合
    → 建议: 换优化器（BFGS→LBFGS→CG），或重新准备初始结构
```

**2. 能量单调性检测**

```
方法:
  计算每步能量变化 ΔE[i] = E[i] - E[i-1]

正常: ΔE[i] < 0（每步能量下降）
  允许极偶尔的微小上升（<1e-6 a.u.），可能是数值噪声

异常模式:

  模式A: 能量震荡（ΔE交替正负）
    → 原因: 优化步长太大，在势能面上来回跳
    → 建议: 减小MAX_STEP_SIZE / TRUST_RADIUS

  模式B: 能量突然大幅上升（ΔE > 0 且 |ΔE| > 0.01 a.u.）
    → 原因: 该步SCF未正确收敛，或步长太大跨过势垒
    → 建议: 检查该步SCF状态，减小步长

  模式C: 能量下降越来越慢（|ΔE|逐步减小但未达到收敛标准）
    → 原因: 陷入浅势阱或接近鞍点
    → 建议: 换优化器，或对当前结构加微小随机扰动重新优化

  模式D: 能量持续下降但步数已很多（>100步）
    → 原因: 初始结构离平衡太远
    → 建议: 先做粗糙优化（宽松收敛标准），再细化

判定方法:
  energy_changes = np.diff(energies)
  
  # 震荡检测
  sign_changes = np.sum(np.diff(np.sign(energy_changes)) != 0)
  oscillation_ratio = sign_changes / len(energy_changes)
  if oscillation_ratio > 0.4:  → 模式A
  
  # 大幅上升检测
  max_increase = np.max(energy_changes)
  if max_increase > 0.01:  → 模式B，记录具体步数
  
  # 减速检测
  if len(energy_changes) > 20:
      recent = np.abs(energy_changes[-10:])
      early = np.abs(energy_changes[:10])
      if np.mean(recent) < np.mean(early) * 0.01 and 未收敛:  → 模式C
  
  # 步数过多
  if n_steps > 100 and 未收敛:  → 模式D
```

**3. 收敛速度评估**

```
方法:
  对四个收敛指标分别画对数图（log(指标) vs 步数）
  线性拟合得到收敛速率

  如果斜率接近0 → 收敛停滞
  如果斜率为正 → 在发散
  如果斜率为负 → 正常收敛中

  对每个指标，预估还需多少步才能达到阈值:
    if slope < 0:
      remaining_steps = (log(current_value) - log(threshold)) / |slope|
    else:
      remaining_steps = infinity  (不会收敛)
```

**4. 进度预估**

```
不像AIMD可以直接用总步数预估。GEO_OPT的总步数未知。

方法:
  基于收敛速率预估剩余步数
  × 平均每步walltime
  = 预估剩余时间

  如果收敛速率接近0:
    报告"收敛停滞，预估时间不确定"
```

---

## 三、CELL_OPT 检测

### 在GEO_OPT基础上增加以下检测

### 数据源

除了GEO_OPT的所有输出外，还需要：

```
# 日志中的应力张量
 STRESS TENSOR [GPa]
     X            Y            Z
 X   -0.12345     0.00012     0.00034
 Y    0.00012    -0.12567     0.00023
 X    0.00034     0.00023    -0.12890

# 或者从应力收敛信息
  Max. pressure change =     0.12345678
  Conv. limit for pres =     1.00000000
  Convergence in press =                  YES

# 晶格参数（每步输出）
 CELL| Vector a [angstrom]:    12.900    0.000    0.000  |a| =  12.900
 CELL| Vector b [angstrom]:     0.000   12.900    0.000  |b| =  12.900
 CELL| Vector c [angstrom]:     0.000    0.000   12.900  |c| =  12.900
 CELL| Angle (b,c), alpha =    90.000
 CELL| Angle (a,c), beta  =    90.000
 CELL| Angle (a,b), gamma =    90.000
 CELL| Volume [angstrom^3] =  2146.689
```

### 提取字段

```
每个优化步额外提取:
  stress_tensor:     3×3 float (GPa)
  max_stress:        float
  stress_converged:  bool
  a, b, c:           float (Å)
  alpha, beta, gamma: float (度)
  volume:            float (Å³)

正则表达式:
  cell_vector:  r"CELL\| Vector [abc] \[angstrom\]:\s+([\d.-]+)\s+([\d.-]+)\s+([\d.-]+)\s+\|[abc]\| =\s+([\d.]+)"
  cell_angle:   r"CELL\| Angle .+?=\s+([\d.]+)"
  cell_volume:  r"CELL\| Volume \[angstrom\^3\]\s+=\s+([\d.]+)"
  stress:       r"STRESS TENSOR \[GPa\]" 后接3行数据
```

### 检测项

**1. 应力收敛检测**

```
方法:
  提取每步的应力张量对角元素（压力分量）和非对角元素（剪切分量）
  
  压力 = -trace(stress) / 3
  
  检测:
  a) 应力是否收敛（max_stress < 阈值）
  b) 应力下降趋势是否正常

异常:
  应力不收敛但力已收敛 → 常见现象，应力收敛比力收敛慢
  建议: 继续优化，或增大MAX_GEO_ITERATIONS
```

**2. 体积变化趋势**

```
方法:
  计算每步体积变化 ΔV[i] = V[i] - V[i-1]
  计算相对变化 ΔV[i] / V[i-1]

正常: 体积变化逐步减小趋于零

异常模式:

  模式A: 体积持续膨胀不停
    → 原因: Pulay stress (CUTOFF不够)
    → 诊断: 如果CUTOFF < 800 Ry，高度怀疑Pulay stress
    → 建议: 增大CUTOFF至少到800，或使用STRESS_TENSOR ANALYTICAL

  模式B: 体积持续收缩不停
    → 原因: 同上（Pulay stress方向取决于体系）
    → 建议: 同上

  模式C: 体积震荡
    → 原因: cell优化步长太大
    → 建议: 减小cell优化的步长参数

判定方法:
  volumes = [每步体积]
  
  # 持续膨胀/收缩
  dv = np.diff(volumes)
  if np.sum(dv > 0) > 0.8 * len(dv):  → 持续膨胀
  if np.sum(dv < 0) > 0.8 * len(dv):  → 持续收缩
  
  # Pulay stress风险评估
  total_volume_change = (volumes[-1] - volumes[0]) / volumes[0]
  if abs(total_volume_change) > 0.05:  # 体积变化超过5%
    → 高风险，强烈建议检查CUTOFF
```

**3. 晶格对称性保持检测**

```
方法:
  对于已知晶系的体系，检查优化过程中对称性是否被破坏

  立方体系（如LLZTO）:
    检查: |a-b|/a, |a-c|/a, |α-90°|, |β-90°|, |γ-90°|
    阈值: 相对偏差 > 1% 或角度偏差 > 1° → 报警
  
  四方体系:
    检查: a≈b, |α-90°|, |β-90°|, |γ-90°|
    c/a 比值应稳定
  
  六方体系:
    检查: a≈b, |γ-120°|

异常:
  对称性破坏 → 可能原因:
    1. 超胞太小，打破了统计平均的对称性
    2. 初始结构中Li占位的特定排列打破了对称性
    3. NPT_F下各向异性应力不平衡
  建议: 检查初始结构，考虑用更大超胞或对称性约束（KEEP_SYMMETRY）
```

**4. Pulay stress 专项诊断**

```
这是CELL_OPT最常见的陷阱，单独做一项诊断。

原理:
  CP2K使用GPW方法，平面波基组由CUTOFF决定
  CUTOFF对应固定的平面波截断能
  当cell变大时，同样的CUTOFF描述的平面波基组的完备性下降
  这产生一个虚假的倾向于缩小cell的应力（Pulay stress）
  
诊断方法:
  1. 如果体积持续单向变化且变化量>3%，标记为高风险
  2. 如果CUTOFF信息可从日志中提取，检查:
     CUTOFF < 600 → 高风险
     600 ≤ CUTOFF < 800 → 中等风险
     CUTOFF ≥ 800 → 低风险（但不排除）
  3. 终极验证（建议用户做）: 用当前优化后的cell做单点能，
     手动缩放cell体积±2%再做单点能，如果最低点不在当前体积
     → 确认存在Pulay stress

报告:
  如果检测到高风险，输出:
  "⚠ 疑似Pulay stress: 体积变化{X}%，CUTOFF={Y} Ry。
   建议将CUTOFF增大到至少800 Ry后重新做CELL_OPT。
   或者使用 STRESS_TENSOR ANALYTICAL 减缓此问题。"
```

---

## 四、Single Point 检测

### 最简单的任务类型，只有一个SCF过程

### 检测项

**1. SCF收敛（同通用模块）**

唯一的核心指标。

**2. 绝对能量合理性**

```
无法自动判断绝对能量是否"正确"（没有参考基准）。

可做的:
  a) 如果用户提供参考能量 → 比较偏差
  b) 按原子数归一化 → 报告 eV/atom，用户自行判断
  c) 如果同目录下有多个单点计算（如CUTOFF收敛测试）→ 检测能量随参数的收敛趋势
```

**3. CUTOFF收敛测试自动分析**

```
场景: 用户跑了一系列不同CUTOFF的单点能来测试收敛性

输入: 多个.out文件，或一个包含多个CUTOFF值的汇总

方法:
  提取每个CUTOFF对应的总能量
  计算相邻CUTOFF之间的能量差 ΔE
  转换为 meV/atom

判据:
  |ΔE| < 1 meV/atom → 认为已收敛
  推荐使用刚收敛的CUTOFF值（不需要更大）

输出:
  CUTOFF(Ry)  Energy(a.u.)  ΔE(meV/atom)  收敛?
  400         -12345.123    —             —
  500         -12345.456    -9.06         ✗
  600         -12345.478    -0.60         ✓ ← 推荐
  700         -12345.480    -0.05         ✓
  800         -12345.480    -0.01         ✓
```

**4. 基组收敛测试自动分析**

```
同CUTOFF测试逻辑，但参数是基组名称:
  SZV → DZVP → TZVP → TZV2P
  
能量随基组增大应单调下降（变分原理）。
如果出现能量上升 → 可能基组/赝势不匹配。
```

---

## 五、Band Structure 检测

### 数据源

CP2K输出的 `.bs` 文件或日志中的能带数据。

```
# 典型格式（每个k点一组本征值）
  KPOINT     1    0.000  0.000  0.000     GAMMA
    -19.12345  -18.98765  -15.67890  ...  (占据态)
      3.45678    5.67890   ...              (空态)
```

### 检测项

**1. 前置SCF收敛检查**

```
能带计算基于SCF收敛后的电荷密度。
如果SCF未收敛 → 整个能带结果不可信。
先检查SCF，未收敛则终止后续分析。
```

**2. 带隙提取与合理性**

```
方法:
  找到所有k点的价带最高点(VBM)和导带最低点(CBM)
  带隙 = CBM - VBM

  if VBM和CBM在同一k点 → 直接带隙
  if VBM和CBM在不同k点 → 间接带隙

合理性检查:
  带隙 < 0 → 严重异常，可能是占据态数目设错，或体系是金属但用了绝缘体设置
  带隙 = 0 → 金属或半金属，确认是否符合预期
  带隙 > 0 → 正常，但GGA通常低估带隙30-50%

  对于LLZTO: 实验带隙约5-6 eV，GGA计算预期3-4 eV
  如果计算值远小于3 eV或远大于6 eV → 提示可能有问题
  
  注意: 这个检查需要用户提供预期带隙范围，否则只做基本检查（带隙非负）
```

**3. 非物理平带检测**

```
方法:
  对每条能带，计算其在所有k点上的带宽（最大值-最小值）
  
  如果某条带的带宽 < 0.001 eV → 完全平带
  
  少量平带是正常的（深层核态）
  如果大量平带出现在费米能级附近 → 可能是:
    1. 基组不够大（线性相关问题）
    2. 赝势有问题
    3. k点路径有误
```

**4. 能带连续性检测**

```
方法:
  沿k点路径，每条能带应该是光滑的
  计算相邻k点之间同一能带的能量差
  
  如果某处出现突变（>0.5 eV的跳跃）→ 可能是:
    1. k点路径经过了Brillouin zone边界但未正确处理
    2. 能带交叉处的标号分配问题（band crossing vs anti-crossing）
    
  这通常不是计算错误，但需要提示用户注意
```

---

## 六、DOS 检测

### 数据源

CP2K输出的 `.pdos` 文件。

```
# 格式: 每行是一个能量点
# Eigenvalue(a.u.)  Occupation  s  p  d  ...
  -0.67890          2.000       0.123  0.456  0.789  ...
```

### 检测项

**1. 前置SCF收敛检查（同Band）**

**2. 费米能级位置**

```
方法:
  费米能级 = 最高占据态(Occupation > 0)的能量
  
  对绝缘体/半导体:
    费米能级应在带隙中
    如果费米能级在某个态密度峰上 → 可能是金属，确认是否符合预期
  
  对LLZTO:
    费米能级应在带隙中（宽带隙绝缘体）
    如果不在 → 赝势或电子数有问题
```

**3. DOS光滑度评估**

```
原理:
  k点采样不够密时，DOS曲线会出现锯齿/尖刺
  光滑的DOS需要足够的k点密度

方法:
  计算DOS曲线的二阶差分（近似二阶导数）
  统计二阶差分的标准差

  如果标准差很大 → DOS不光滑 → k点可能不够
  
  更简单的方法:
    计算相邻能量点DOS值之比
    如果频繁出现 >2倍 或 <0.5倍 的跳变 → 不光滑
    
  jump_ratio = DOS[i+1] / DOS[i]  (DOS[i] > threshold时)
  roughness = 超过2倍跳变的比例
  
  roughness > 0.2 → 建议增密k点网格
```

**4. PDOS分量合理性**

```
如果有分波DOS（各元素、各轨道的贡献）:

  检查各元素贡献是否合理:
  - 价带顶通常由阴离子的p轨道主导（如O 2p）
  - 导带底通常由阳离子的d/s轨道主导（如Zr 4d, La 5d）
  
  如果某元素的贡献在不应出现的能量范围大量出现 → 提示可能有问题
  
  这需要领域知识，只做为信息输出，不做强判断。
  输出各元素在VBM/CBM附近的贡献占比即可。
```

---

## 七、任务类型分支逻辑

```
输入: run_type 参数 (GEO_OPT | CELL_OPT | ENERGY | BAND | DOS)

通用检测（所有类型）:
  ├── SCF收敛检测
  │   ├── 未收敛步检测
  │   ├── 迭代次数异常检测
  │   └── 收敛模式分析（单调/震荡/缓慢）
  ├── walltime分析
  └── 输出文件完整性检查

if run_type == GEO_OPT:
  ├── 四指标收敛判定（force, displacement 各两个）
  ├── 能量单调性检测（震荡/突升/减速/步数过多）
  ├── 收敛速度评估（预估剩余步数）
  └── 未收敛时的细分诊断（哪个指标卡住）

elif run_type == CELL_OPT:
  ├── GEO_OPT的所有检测
  ├── 应力收敛检测
  ├── 体积变化趋势（膨胀/收缩/震荡）
  ├── 晶格对称性保持检测
  └── Pulay stress专项诊断

elif run_type == ENERGY:
  ├── 仅SCF收敛检测
  └── 如果检测到同目录多个单点结果 → CUTOFF/基组收敛分析

elif run_type == BAND:
  ├── SCF收敛检查
  ├── 带隙提取与合理性
  ├── 非物理平带检测
  └── 能带连续性检测

elif run_type == DOS:
  ├── SCF收敛检查
  ├── 费米能级位置检查
  ├── DOS光滑度评估
  └── PDOS分量信息输出
```

---

## 八、异常归因逻辑

### GEO_OPT

```
if SCF未收敛:
  → 最高优先级，后续所有结果不可信
  → 建议: 调整SCF参数后重跑

if 能量震荡:
  if 同时SCF迭代次数波动大:
    → 根因: SCF收敛质量不稳定影响了力的精度
    → 建议: 收紧EPS_SCF
  else:
    → 根因: 优化步长太大
    → 建议: 减小TRUST_RADIUS / MAX_STEP_SIZE

if 能量突然大幅上升:
  → 检查该步SCF是否收敛
  → 如果SCF收敛: 步长太大
  → 如果SCF未收敛: SCF问题

if max_gradient不收敛 but 其他三项收敛:
  → 根因: 个别原子处于高受力位置
  → 建议: 检查受力最大的原子，手动微调后重新优化

if 步数>100仍未收敛:
  → 根因: 初始结构太差 或 收敛标准太严
  → 建议: 放宽标准先做粗优化，或换更好的初始结构
```

### CELL_OPT

```
if 应力不收敛 but 力已收敛:
  → 正常现象，继续优化
  → 如果已超过200步: 检查Pulay stress

if 体积持续单向变化:
  if CUTOFF < 800:
    → 高度怀疑Pulay stress
    → 建议: 增大CUTOFF后重新优化
  else:
    → 可能初始cell与真实平衡体积偏差大
    → 建议: 继续优化，或用实验晶格常数作为初始值

if 对称性破坏:
  → 检查超胞大小和初始结构
  → 如果用NPT_F: 考虑换NPT_I或加KEEP_SYMMETRY约束

if 体积震荡:
  → cell优化步长太大
  → 建议: 调整CELL_OPTIMIZER参数
```

### Band / DOS

```
if SCF未收敛:
  → 所有结果不可信，必须先解决SCF问题

if 带隙为负:
  → 严重异常: 电子数、占据态数目、赝势可能有误
  → 建议: 检查NELECTRON、ADDED_MOS设置

if DOS不光滑:
  → k点不够密
  → 建议: 增大KPOINTS网格密度

if 大量平带在费米面附近:
  → 基组或赝势问题
  → 建议: 换更大基组测试，检查赝势价电子配置
```

---

## 九、与AIMD监控工具的整合

### 统一入口

```
aimd_dashboard.py 改名为 cp2k_dashboard.py
新增 --run-type 参数:

python cp2k_dashboard.py <工作目录> \
  --run-type <MD|GEO_OPT|CELL_OPT|ENERGY|BAND|DOS> \
  [--ensemble <NVT|NPT|NVE>]       # 仅MD时需要
  [--target-temp <K>]                # 仅MD(NVT/NPT)时需要
  [--natoms <N>]                     # MD和收敛测试时需要
  [--total-steps <S>]                # 仅MD时需要
  [--expected-bandgap <eV>]          # Band/DOS时可选
  [--crystal-system <cubic|tetragonal|hexagonal|...>]  # CELL_OPT时可选

if run_type == MD:
  → 调用AIMD监控逻辑（已有）
elif run_type in (GEO_OPT, CELL_OPT):
  → 调用优化监控逻辑（本文档）
elif run_type == ENERGY:
  → 调用单点能分析
elif run_type in (BAND, DOS):
  → 调用电子结构分析
```

### 共享模块

```
scf_analyzer.py        → 所有任务类型共用，不需要修改
utils.py               → 文件解析、单位转换共用
diagnostics.py         → 扩展诊断知识库，按 run_type 分区

新增模块:
opt_monitor.py         → GEO_OPT / CELL_OPT 检测逻辑
electronic_analyzer.py → Band / DOS 检测逻辑
convergence_tester.py  → CUTOFF / 基组收敛测试分析
```



  

&SCF

  &PRINT

  &RESTART ON

   &EACH

​    MD 20

   &END EACH

  &END RESTART



&MOTION

   &PRINT

​    &RESTART ON

​     &EACH

​      MD 20

​     &END EACH

​    &END RESTART
