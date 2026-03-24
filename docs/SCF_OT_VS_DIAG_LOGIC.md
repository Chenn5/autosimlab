# SCF收敛检测：OT vs 对角化 差异化逻辑

## 补丁说明

本文档替换 NON_AIMD_DETECTION_LOGIC.md 中"一、SCF收敛检测"整节。原文档未区分OT和对角化两种SCF求解方法，但两者的收敛行为、日志格式、异常模式、调参建议完全不同，必须分支处理。

---

## 零、自动识别SCF方法

```
从日志中判断使用的是OT还是对角化:

OT标志:
  出现 "OT DIIS" 或 "OT CG" 或 "OT BROYDEN" → OT方法
  出现 "&OT" 段落

对角化标志:
  出现 "P_Mix/Diag." 或 "Broyden/Diag." → 对角化方法
  出现 "&DIAGONALIZATION" 段落
  出现 "ADDED_MOS" 或 "SMEARING"

检测方法:
  扫描日志前1000行，搜索上述关键词
  scf_method = "OT" | "DIAG" | "UNKNOWN"
  
  如果同时出现两种标志（理论上不应该）→ 报告异常
```

---

## 一、OT方法的SCF检测

### 日志格式

```
  Step     Update method      Time    Coverage  Expectation    Total Energy     Change
  1 OT DIIS     0.80E-01    0.3     0.00001234  -12345.6789012  -1.23E+04
  2 OT DIIS     0.80E-01    0.4     0.00000456  -12345.6789234  -2.22E-04
  3 OT DIIS     0.80E-01    0.3     0.00000123  -12345.6789290  -5.60E-05
  ...
  
  *** SCF run converged in    12 steps ***

各列含义:
  Step:         迭代步数
  Update:       OT + 最小化器名称（DIIS/CG/BROYDEN）
  Time:         步长参数
  Coverage:     计算时间(秒)
  Expectation:  密度矩阵变化（收敛判据，对应EPS_SCF）
  Total Energy: 当前总能量
  Change:       能量变化
```

### 提取字段

```python
OT_PATTERN = r'\s+(\d+)\s+OT\s+(\w+)\s+([\d.E+-]+)\s+([\d.]+)\s+([\d.E+-]+)\s+([-\d.E+]+)\s+([-\d.E+]+)'

每次迭代提取:
  iter_num:      int      迭代步数
  minimizer:     str      DIIS/CG/BROYDEN
  step_size:     float    步长
  wall_time:     float    该步耗时
  density_change: float   密度矩阵变化（Expectation列）
  total_energy:  float    总能量
  energy_change: float    能量变化
```

### OT特有的收敛行为

**核心特征：OT是直接最小化方法，能量必须单调下降。**

这是OT和对角化的根本区别。OT将SCF问题转化为能量泛函的最小化问题，每步都应该降低能量。如果能量上升，说明优化过程出了问题。

### OT收敛模式分类

```
从每个SCF块提取能量序列 E[1], E[2], ..., E[n]
计算能量变化 dE[i] = E[i+1] - E[i]

模式A: 单调下降且快速收敛（正常）
  条件: all(dE < 0) AND n < 20
  → 最优状态，无需调整

模式B: 单调下降但缓慢收敛
  条件: all(dE < 0) AND n > 30
  → 原因: PRECONDITIONER不够好
  → 诊断:
    if 使用 FULL_KINETIC:
      建议换 FULL_SINGLE_INVERSE 或 FULL_ALL
    if 使用 FULL_SINGLE_INVERSE:
      建议换 FULL_ALL（如果体系不太大）
    if 使用 FULL_ALL:
      建议换 MINIMIZER（DIIS→CG）

模式C: 能量上升（OT中不应出现）
  条件: any(dE > 1e-10)
  → 严重异常，OT正常工作时能量不应上升
  → 原因:
    1. 步长(STEPSIZE)太大
    2. LINESEARCH失败
    3. 数值精度问题（EPS_DEFAULT太松）
  → 建议:
    减小STEPSIZE（如0.08→0.05→0.02）
    换LINESEARCH（2PNT→3PNT→GOLD）
    收紧EPS_DEFAULT

模式D: 密度矩阵变化停滞
  条件: density_change序列后期不再下降，稳定在某个值 > EPS_SCF
  → 原因: 陷入局部极小 或 PRECONDITIONER质量退化
  → 建议: 
    换MINIMIZER（DIIS→CG，CG对局部极小更鲁棒）
    如果体系有小带隙: 加 ENERGY_GAP 参数

模式E: 密度矩阵变化震荡
  条件: density_change序列不单调，上下波动
  → OT中比较少见，但DIIS最小化器偶尔出现
  → 原因: DIIS的子空间外推失败
  → 建议: 换CG最小化器（更稳健但稍慢）

分类算法:
  energy_changes = np.diff(energies)
  density_changes = [每步的density_change]
  
  has_energy_rise = np.any(energy_changes > 1e-10)
  is_slow = n_iterations > 30
  
  # 密度变化停滞检测
  if len(density_changes) > 10:
    recent = density_changes[-5:]
    early = density_changes[-10:-5]
    stagnation_ratio = np.mean(recent) / (np.mean(early) + 1e-20)
    is_stagnant = stagnation_ratio > 0.8 and density_changes[-1] > EPS_SCF
  
  # 密度变化震荡检测
  dc_diff = np.diff(density_changes)
  sign_changes = np.sum(np.diff(np.sign(dc_diff)) != 0)
  is_oscillating = sign_changes > len(dc_diff) * 0.4
  
  if has_energy_rise:          → 模式C（最严重）
  elif is_oscillating:         → 模式E
  elif is_stagnant:            → 模式D
  elif is_slow:                → 模式B
  else:                        → 模式A（正常）
```

### OUTER_SCF检测（OT特有）

```
原理:
  OUTER_SCF是OT的外层循环包装。
  当内层OT达到MAX_SCF还没收敛时，OUTER_SCF重置优化器开始新一轮。
  
日志标志:
  "outer SCF loop converged in   3 iterations"
  或
  "outer SCF iter =    2"

检测:
  outer_scf_triggered: 是否触发了OUTER_SCF
  outer_scf_iterations: 外层循环了几次
  
  判据:
    未触发 → 正常（内层OT就够了）
    触发1-2次 → 可接受，提示信息
    触发 > 3次 → 内层OT参数需要调整
      建议: 增大内层MAX_SCF，或换PRECONDITIONER/MINIMIZER
    
    外层也没收敛 → 严重问题
      "内外层SCF均未收敛。建议:
       1. 检查结构是否合理
       2. 增大OUTER_SCF的MAX_SCF
       3. 调整OT参数（MINIMIZER, PRECONDITIONER）
       4. 如果体系是金属或小带隙: 改用对角化方法"
```

### OT参数诊断表

```
当OT收敛有问题时，根据现象推荐调整:

| 现象 | 当前参数 | 建议调整 |
|------|---------|---------|
| 收敛慢(>30步) | MINIMIZER DIIS | 换CG |
| 收敛慢(>30步) | PRECONDITIONER FULL_KINETIC | 换FULL_SINGLE_INVERSE |
| 收敛慢(>30步) | PRECONDITIONER FULL_SINGLE_INVERSE | 换FULL_ALL（小体系） |
| 能量上升 | LINESEARCH 2PNT | 换3PNT或GOLD |
| 能量上升 | STEPSIZE默认 | 减小到0.05或0.02 |
| 密度停滞 | MINIMIZER DIIS | 换CG |
| 密度停滞 | 小带隙体系 | 加ENERGY_GAP 0.05~0.2 |
| 密度震荡 | MINIMIZER DIIS | 换CG |
| OUTER_SCF频繁触发 | MAX_SCF 50 | 增大到100 |

体系特征与推荐配置:
  宽带隙绝缘体(LLZTO): DIIS + FULL_SINGLE_INVERSE，默认参数通常足够
  小带隙半导体:         CG + FULL_ALL + ENERGY_GAP 0.1
  近金属:               应换对角化方法
```

---

## 二、对角化方法的SCF检测

### 日志格式

```
  Step     Update method      Time    Charge        Energy        Energy change
  1 P_Mix/Diag. 0.30E+00    0.5     -12345.6789012    -1.23E+04
  2 P_Mix/Diag. 0.30E+00    0.4     -12345.6789234    -2.22E-04
  3 Broy./Diag. 0.30E+00    0.3     -12345.6789180     5.40E-05
  ...

  *** SCF run converged in    25 steps ***

各列含义:
  Step:          迭代步数
  Update:        混合方法（P_Mix=简单混合, Broy.=Broyden混合）+ Diag.（对角化）
  ALPHA值:       0.30E+00 即混合参数ALPHA=0.3
  Charge:        电荷守恒偏差（或计算时间）
  Energy:        当前总能量
  Energy change: 能量变化
```

### 提取字段

```python
DIAG_PATTERN = r'\s+(\d+)\s+(P_Mix|Broy\.)/Diag\.\s+([\d.E+-]+)\s+([\d.]+)\s+([-\d.E+]+)\s+([-\d.E+]+)'

每次迭代提取:
  iter_num:       int
  mixing_method:  str    P_Mix/Broy.
  alpha:          float  混合参数
  total_energy:   float
  energy_change:  float
```

### 对角化特有的收敛行为

**核心特征：对角化+密度混合 能量允许震荡，不要求单调下降。**

这是和OT的根本区别。对角化方法每步求解 Kohn-Sham 方程得到新密度，新旧密度按比例混合。这个过程本质上是不动点迭代，能量可以震荡，只要最终收敛即可。

### 对角化收敛模式分类

```
模式A: 直接收敛（正常）
  条件: 能量变化逐步减小，n < 30
  → 无需调整

模式B: 震荡收敛（常见，可接受）
  条件: 能量上下波动但振幅逐步减小，最终收敛
  → 对角化方法中的正常现象
  → 如果震荡幅度大: 建议减小ALPHA
  
  判定:
    energy_changes = [dE[1], dE[2], ...]
    有正有负，但 |dE| 的移动平均在下降

模式C: 震荡发散（严重）
  条件: 能量震荡且振幅不减反增
  → 原因: ALPHA太大，混合太激进
  → 建议: 
    减小ALPHA（0.3→0.1→0.05）
    换BROYDEN_MIXING（比简单混合更稳定）
    增大NBUFFER（Broyden的历史缓冲，8→15）

模式D: 缓慢收敛
  条件: 能量缓慢下降，n > 50
  → 原因: ALPHA太小（过度保守）或 ADDED_MOS不够
  → 建议:
    适当增大ALPHA（0.1→0.2）
    检查ADDED_MOS是否足够

模式E: charge sloshing（电荷振荡）
  条件: 能量大幅震荡，周期约2步
  → 原因: 金属体系或小带隙体系中电子密度在不同区域来回跳
  → 特征: dE交替正负，|dE|不衰减
  → 建议:
    减小ALPHA到0.05~0.1
    用BROYDEN_MIXING + NBUFFER 15
    增大SMEARING温度（300→500→1000K）
    确认ADDED_MOS足够（费米面附近需要空轨道缓冲）

模式F: SCF完全不收敛（达到MAX_SCF）
  → 需要根据震荡/发散/停滞进一步细分
  → 见下面的诊断逻辑

分类算法:
  energy_changes = np.diff(energies)
  abs_changes = np.abs(energy_changes)
  
  # 震荡检测
  sign_changes = np.sum(np.diff(np.sign(energy_changes)) != 0)
  oscillation_ratio = sign_changes / len(energy_changes)
  is_oscillating = oscillation_ratio > 0.3
  
  # 振幅趋势（分前半和后半比较）
  half = len(abs_changes) // 2
  if half > 2:
    early_amp = np.mean(abs_changes[:half])
    late_amp = np.mean(abs_changes[half:])
    amplitude_growing = late_amp > early_amp * 1.5
    amplitude_shrinking = late_amp < early_amp * 0.5
  
  # charge sloshing特征：周期约2的强震荡
  if is_oscillating and len(energy_changes) > 6:
    # 自相关检测周期2震荡
    autocorr_lag2 = np.corrcoef(energy_changes[:-2], energy_changes[2:])[0,1]
    is_sloshing = autocorr_lag2 > 0.5 and not amplitude_shrinking
  
  if is_sloshing:                           → 模式E
  elif is_oscillating and amplitude_growing: → 模式C
  elif is_oscillating and amplitude_shrinking: → 模式B
  elif not is_oscillating and n > 50:       → 模式D
  elif converged and n < 30:                → 模式A
  else:                                     → 模式F（需进一步诊断）
```

### SMEARING检测（对角化特有）

```
原理:
  金属体系或小带隙体系必须用SMEARING处理费米面附近的部分占据。
  SMEARING参数不当会导致SCF不收敛或物理结果不正确。

日志标志:
  "Fermi energy:  -0.12345" → 使用了SMEARING
  "SMEARING" 出现在输入参数回显中

检测:
  1. 如果体系是金属（用户声明或从能带判断）但没有SMEARING:
     → 警告: "金属体系未使用SMEARING，SCF可能不收敛"
  
  2. ELECTRONIC_TEMPERATURE的合理性:
     < 100K → 可能太低，费米面不够平滑
     100-1000K → 正常范围
     > 1000K → 可能太高，电子占据偏离真实分布
     > 5000K → 几乎肯定不合理（除非有特殊目的）

  3. 如果SCF收敛困难且有SMEARING:
     建议适当提高ELECTRONIC_TEMPERATURE
```

### ADDED_MOS检测（对角化特有）

```
原理:
  ADDED_MOS控制在占据态之上额外包含多少空轨道。
  金属体系需要空轨道容纳费米面附近的部分占据。
  太少 → SCF不收敛或结果不对
  太多 → 浪费内存和计算时间

检测:
  从日志中提取ADDED_MOS值和占据电子数
  
  判据（经验规则）:
    ADDED_MOS < 10 且体系是金属 → 警告"可能不够"
    ADDED_MOS > 总轨道数的50% → 警告"可能过多，浪费资源"
    
    如果SCF不收敛且ADDED_MOS较少:
      建议: "增加ADDED_MOS到{当前值×2}试试"
```

### 对角化参数诊断表

```
| 现象 | 当前参数 | 建议调整 |
|------|---------|---------|
| 震荡发散 | ALPHA 0.3 | 减小到0.1 |
| 震荡发散 | MIXING LINEAR | 换BROYDEN_MIXING |
| charge sloshing | ALPHA 0.2 | 减小到0.05 |
| charge sloshing | SMEARING 300K | 提高到500-1000K |
| charge sloshing | NBUFFER 8 | 增大到15 |
| 缓慢收敛 | ALPHA 0.05 | 适当增大到0.1-0.2 |
| 缓慢收敛 | ADDED_MOS少 | 增大ADDED_MOS |
| 完全不收敛 | 各种参数 | 先检查结构是否合理 |

体系特征与推荐配置:
  金属体系(Li金属): BROYDEN_MIXING + ALPHA 0.1 + SMEARING 300K + ADDED_MOS 50+
  Li/LLZTO界面:     BROYDEN_MIXING + ALPHA 0.1-0.2 + SMEARING 300K + ADDED_MOS 30-50
  小带隙半导体:     BROYDEN_MIXING + ALPHA 0.2 + SMEARING 300K + ADDED_MOS 20
```

---

## 三、OT与对角化的SCF选择建议

```
当SCF完全不收敛且用户可能选错了方法时，给出方法选择建议:

if 当前用OT:
  if 检测到部分占据（日志中出现SMEARING相关警告）:
    → "体系可能是金属或小带隙，OT不支持部分占据。
       建议改用对角化方法 + SMEARING + ADDED_MOS。"
  
  if 密度矩阵变化完全不下降（停在初始值附近）:
    → "OT可能完全不适合此体系。
       如果体系含金属成分，改用对角化方法。
       如果体系是绝缘体，检查基组/赝势是否匹配。"

if 当前用对角化:
  if 体系是宽带隙绝缘体 AND 收敛慢:
    → "宽带隙体系建议使用OT方法，收敛通常更快。
       OT + DIIS + FULL_SINGLE_INVERSE 是标准配置。"
  
  if 内存不足:
    → "对角化方法内存占用较大（需要存储所有本征矢量）。
       如果体系是绝缘体，改用OT方法可大幅降低内存需求。"
```

---

## 四、统一SCF检测入口

```python
def analyze_scf(log_file: str) -> dict:
    """
    统一SCF分析入口，自动识别方法并分支检测。
    
    返回:
    {
      'method': 'OT' | 'DIAG',
      'scf_blocks': [
        {
          'ionic_step': 1,
          'converged': True,
          'iterations': 12,
          'pattern': 'A',  # 收敛模式分类
          'final_energy': -12345.678,
          'outer_scf_triggered': False,  # OT only
          'outer_scf_iters': 0,          # OT only
          'issues': [],
          'suggestions': [],
        },
        ...
      ],
      'summary': {
        'total_blocks': 50,
        'converged_count': 49,
        'failed_count': 1,
        'mean_iterations': 12.3,
        'std_iterations': 3.4,
        'anomalous_steps': [23],  # 迭代次数异常的步
        'dominant_pattern': 'A',
        'method_appropriate': True,  # 方法是否适合体系
      },
      'global_suggestions': [
        # 基于整体统计的建议
      ],
    }
    
    处理流程:
    
    1. 识别SCF方法
       method = detect_scf_method(log_file)
    
    2. 提取所有SCF块
       if method == 'OT':
         blocks = parse_ot_blocks(log_file)
       else:
         blocks = parse_diag_blocks(log_file)
    
    3. 对每个SCF块分类收敛模式
       for block in blocks:
         if method == 'OT':
           block['pattern'] = classify_ot_pattern(block)
           block['issues'], block['suggestions'] = diagnose_ot(block)
         else:
           block['pattern'] = classify_diag_pattern(block)
           block['issues'], block['suggestions'] = diagnose_diag(block)
    
    4. 全局统计
       summary = compute_scf_summary(blocks, method)
    
    5. 方法适用性判断
       summary['method_appropriate'] = check_method_appropriateness(blocks, method)
    
    6. 汇总全局建议
       global_suggestions = generate_global_suggestions(summary, method)
    
    return {method, scf_blocks, summary, global_suggestions}
```

---

## 五、将此补丁整合到主文档

在 NON_AIMD_DETECTION_LOGIC.md 中:

1. "一、SCF收敛检测"整节替换为本文档内容
2. 异常归因逻辑中，所有涉及SCF的建议需要区分OT和对角化:

```
原文:
  if SCF未收敛:
    → 建议: 调整SCF参数后重跑

替换为:
  if SCF未收敛:
    if method == OT:
      → 根据OT收敛模式(C/D/E)给出对应建议
      → 如果所有OT调整都无效: 建议改用对角化
    elif method == DIAG:
      → 根据对角化收敛模式(C/E/F)给出对应建议
      → 如果体系是绝缘体: 建议改用OT
```

3. VIB_DETECTION_LOGIC.md 中的SCF检测也适用本补丁
   （振动分析的6N次SCF同样需要区分OT和对角化）

4. AIMD_DETECTION_LOGIC.md 中的SCF检测也适用本补丁
   （AIMD每步的SCF同样需要区分方法进行诊断）
