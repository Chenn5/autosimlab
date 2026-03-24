# CP2K 通用 SCF 与 GEO_OPT 诊断逻辑整理

---

## 第一部分：通用 SCF 诊断逻辑

### 1. 诊断信号的检测顺序

SCF 诊断按以下严格顺序执行，前置步骤的结论会影响后续步骤的分支：

```
步骤0  识别SCF方法（OT / 对角化）
  │     扫描日志前1000行关键词:
  │       "OT DIIS" / "OT CG" / "OT BROYDEN" / "&OT"  → OT
  │       "P_Mix/Diag." / "Broy./Diag." / "&DIAGONALIZATION" / "ADDED_MOS" / "SMEARING" → DIAG
  │       同时出现两种标志 → 异常，报告冲突
  │
  ▼
步骤1  逐块解析SCF收敛状态
  │     从 "SCF WAVEFUNCTION OPTIMIZATION" 到 "converged" 或 "NOT converged"
  │     记录: {离子步序号, 收敛状态, 迭代次数, 最终能量, 最终密度矩阵变化}
  │
  ▼
步骤2  SCF迭代次数统计异常检测
  │     计算所有离子步SCF迭代次数的 μ ± 3σ
  │     标记超出阈值的离子步
  │
  ▼
步骤3  逐块收敛模式分类（按OT / DIAG分支，详见下文）
  │     提取每个SCF块内逐次迭代的能量 & 密度变化序列
  │     分类为模式 A/B/C/D/E/F
  │
  ▼
步骤4  特有子系统检测
  │     OT方法  → OUTER_SCF触发检测
  │     DIAG方法 → SMEARING合理性 + ADDED_MOS充足性检测
  │
  ▼
步骤5  全局统计汇总 & 方法适用性判断
  │     汇总收敛率、主导模式、异常步列表
  │     判断当前方法是否适合该体系
  │
  ▼
步骤6  生成全局建议
```

---

### 2. OT 方法：所有收敛模式与诊断结论

核心特征：**OT 是直接能量最小化方法，能量必须单调下降。能量上升即为异常。**

| 模式 | 条件 | 诊断结论 | 推荐调整 |
|------|------|---------|---------|
| **A 正常** | `all(dE<0)` 且 `n<20` | 最优状态 | 无需调整 |
| **B 慢收敛** | `all(dE<0)` 且 `n>30` | PRECONDITIONER 不够好 | FULL_KINETIC→FULL_SINGLE_INVERSE→FULL_ALL；或 MINIMIZER DIIS→CG |
| **C 能量上升** | `any(dE > 1e-10)` | 严重异常：步长过大 / LINESEARCH 失败 / 数值精度不足 | 减小 STEPSIZE (0.08→0.05→0.02)；换 LINESEARCH (2PNT→3PNT→GOLD)；收紧 EPS_DEFAULT |
| **D 密度停滞** | 密度变化后期不再下降，停在 >EPS_SCF | 陷入局部极小 / PRECONDITIONER 退化 | MINIMIZER DIIS→CG；小带隙体系加 ENERGY_GAP 0.05~0.2 |
| **E 密度震荡** | 密度变化序列符号频繁翻转 | DIIS 子空间外推失败 | 换 CG 最小化器 |

**OT 模式分类算法（优先级从高到低）：**

```
has_energy_rise?       → 模式C（最严重，优先判定）
is_oscillating?        → 模式E
is_stagnant?           → 模式D
is_slow (n>30)?        → 模式B
else                   → 模式A
```

**OT OUTER_SCF 子诊断：**

| 现象 | 诊断结论 | 推荐调整 |
|------|---------|---------|
| 未触发 | 正常（内层OT即足够） | — |
| 触发 1-2 次 | 可接受，提示信息 | — |
| 触发 >3 次 | 内层OT参数不足 | 增大内层 MAX_SCF；换 PRECONDITIONER / MINIMIZER |
| 外层也未收敛 | 严重问题 | ①检查结构合理性 ②增大 OUTER_SCF 的 MAX_SCF ③调OT参数 ④金属/小带隙→改对角化 |

---

### 3. 对角化方法：所有收敛模式与诊断结论

核心特征：**对角化+密度混合是不动点迭代，能量允许震荡，只要振幅衰减最终收敛即可。**

| 模式 | 条件 | 诊断结论 | 推荐调整 |
|------|------|---------|---------|
| **A 直接收敛** | 能量变化逐步减小，`n<30` | 正常 | 无需调整 |
| **B 震荡收敛** | 能量上下波动但振幅衰减，最终收敛 | 正常但非最优 | 若振幅大：减小 ALPHA |
| **C 震荡发散** | 能量震荡且振幅递增 | ALPHA 太大 / 混合太激进 | ALPHA 0.3→0.1→0.05；换 BROYDEN_MIXING；增大 NBUFFER (8→15) |
| **D 缓慢收敛** | 能量缓慢下降，`n>50` | ALPHA 太小 / ADDED_MOS 不够 | 适当增大 ALPHA (0.1→0.2)；检查 ADDED_MOS |
| **E charge sloshing** | 能量大幅震荡、周期≈2步、振幅不衰减 | 金属/小带隙体系电子密度区域间来回跳 | ALPHA→0.05~0.1；BROYDEN_MIXING + NBUFFER 15；提高 SMEARING 温度 (300→500→1000K)；增大 ADDED_MOS |
| **F 完全不收敛** | 达到 MAX_SCF 未收敛，不符合上述任何明确模式 | 需进一步细分 | 先检查结构合理性，再按最接近的子模式处理 |

**对角化模式分类算法（优先级从高到低）：**

```
is_sloshing (周期2自相关 >0.5 且振幅不衰减)?   → 模式E
is_oscillating 且 amplitude_growing?             → 模式C
is_oscillating 且 amplitude_shrinking?           → 模式B
not oscillating 且 n>50?                         → 模式D
converged 且 n<30?                               → 模式A
else                                             → 模式F
```

**对角化特有子诊断：**

SMEARING 检测：

| 现象 | 诊断结论 | 推荐调整 |
|------|---------|---------|
| 金属体系无 SMEARING | 缺失关键设置 | 必须启用 SMEARING |
| ELECTRONIC_TEMPERATURE <100K | 费米面不够平滑 | 适当提高 |
| ELECTRONIC_TEMPERATURE 100~1000K | 正常范围 | — |
| ELECTRONIC_TEMPERATURE >1000K | 可能过高 | 降低，除非有特殊目的 |
| ELECTRONIC_TEMPERATURE >5000K | 几乎肯定不合理 | 必须降低 |

ADDED_MOS 检测：

| 现象 | 诊断结论 | 推荐调整 |
|------|---------|---------|
| <10 且金属体系 | 可能不够 | 增大 |
| >总轨道数 50% | 过多浪费资源 | 减少 |
| SCF不收敛且 ADDED_MOS 较少 | 空轨道缓冲不足 | 增大到当前值×2 |

---

### 4. SCF 迭代次数异常检测（OT/DIAG 通用）

| 现象 | 诊断结论 | 推荐调整 |
|------|---------|---------|
| 某步迭代次数 > μ+3σ | 该步原子构型导致电子结构难收敛 | 检查该步对应的原子结构 |
| GEO_OPT 前几步偏多 | 正常（初始结构离平衡远） | — |
| GEO_OPT 后期反而增多 | 优化方向可能有问题 | 检查优化器设置 |

---

### 5. OT vs 对角化方法选择建议（SCF 完全不收敛时触发）

| 当前方法 | 现象 | 建议 |
|---------|------|------|
| OT | 检测到需要部分占据（SMEARING 相关） | 改用对角化 + SMEARING + ADDED_MOS |
| OT | 密度矩阵变化完全不下降 | 若含金属成分→改对角化；若绝缘体→检查基组/赝势匹配 |
| DIAG | 宽带隙绝缘体且收敛慢 | 改用 OT + DIIS + FULL_SINGLE_INVERSE |
| DIAG | 内存不足 | 若绝缘体→改 OT（内存需求大幅降低） |

---

### 6. 体系类型与推荐SCF配置速查

| 体系类型 | 推荐方法 | 推荐配置 |
|---------|---------|---------|
| 宽带隙绝缘体 (如 LLZTO) | OT | DIIS + FULL_SINGLE_INVERSE，默认参数通常足够 |
| 小带隙半导体 | OT 或 DIAG | OT: CG + FULL_ALL + ENERGY_GAP 0.1；DIAG: BROYDEN + ALPHA 0.2 + SMEARING 300K + ADDED_MOS 20 |
| 近金属 / 金属 | DIAG | BROYDEN_MIXING + ALPHA 0.1 + SMEARING 300K + ADDED_MOS 50+ |
| Li/LLZTO 界面 | DIAG | BROYDEN_MIXING + ALPHA 0.1~0.2 + SMEARING 300K + ADDED_MOS 30~50 |

---
---

## 第二部分：GEO_OPT 诊断逻辑

### 1. 诊断信号的检测顺序

GEO_OPT 诊断建立在 SCF 诊断之上，按以下顺序执行：

```
步骤0  通用SCF诊断（完整执行第一部分所有步骤）
  │     出现 "NOT converged" → 最高优先级告警
  │     该步之后所有力、能量、应力结果均不可信
  │
  ▼
步骤1  提取每个优化步的收敛信息
  │     四指标: max_displacement, rms_displacement, max_gradient, rms_gradient
  │     各指标的 YES/NO 状态 + 数值 + 对应阈值
  │     能量: total_energy, energy_change
  │     时间: wall_time
  │
  ▼
步骤2  整体收敛判定
  │     四指标全YES → 收敛成功
  │     达到 MAX_GEO_ITERATIONS 仍有NO → 收敛失败 → 进入细分诊断
  │
  ▼
步骤3  能量单调性检测
  │     计算 ΔE[i] = E[i] - E[i-1]
  │     分类: 震荡 / 突升 / 减速 / 步数过多
  │
  ▼
步骤4  收敛速度评估
  │     对四指标做 log(指标) vs 步数 的线性拟合
  │     预估剩余步数和剩余时间
  │
  ▼
步骤5  异常归因（综合 SCF 状态 + 能量趋势 + 收敛指标）
```

---

### 2. 收敛失败的细分诊断

当 GEO_OPT 达到最大步数仍未收敛时，根据四指标的收敛状态细分：

| 未收敛指标组合 | 诊断结论 | 推荐调整 |
|--------------|---------|---------|
| 仅 max_gradient 未收敛（其余三项已收敛） | 个别原子受力大，局部结构不合理 | 检查受力最大的原子，手动微调位置后重新优化 |
| 仅 max_displacement 未收敛（力已收敛） | 优化步长设置问题 | 减小 TRUST_RADIUS 或 MAX_STEP_SIZE |
| 所有指标均未收敛 | 初始结构太差 或 优化器不适合 | 换优化器 (BFGS→LBFGS→CG)；重新准备初始结构 |

---

### 3. 能量单调性检测：所有异常模式

| 模式 | 判定条件 | 诊断结论 | 推荐调整 |
|------|---------|---------|---------|
| **正常** | `ΔE[i] < 0`（允许偶尔 <1e-6 a.u. 微小上升） | 能量正常下降 | — |
| **A 能量震荡** | `oscillation_ratio > 0.4`（ΔE 符号翻转率） | 优化步长太大，在势能面上来回跳 | 减小 MAX_STEP_SIZE / TRUST_RADIUS |
| **B 能量突然大幅上升** | `max(ΔE) > 0.01 a.u.` | 该步 SCF 未正确收敛，或步长太大跨过势垒 | ①检查该步 SCF 状态 ②减小步长 |
| **C 能量下降越来越慢** | 后 10 步 \|ΔE\| 均值 < 前 10 步的 1%，且未收敛 | 陷入浅势阱或接近鞍点 | 换优化器；或对当前结构加微小随机扰动后重新优化 |
| **D 持续下降但步数过多** | `n_steps > 100` 且未收敛 | 初始结构离平衡太远 | 先用宽松收敛标准做粗优化，再用严格标准细化 |

---

### 4. 收敛速度评估与进度预估

对四个收敛指标分别做 log(指标值) vs 步数的线性拟合：

| 拟合斜率 | 诊断结论 | 处理 |
|---------|---------|------|
| 斜率 < 0 | 正常收敛中 | 预估剩余步数 = `(log(当前值) - log(阈值)) / |斜率|`，×平均每步 walltime = 预估剩余时间 |
| 斜率 ≈ 0 | 收敛停滞 | 报告"收敛停滞，预估时间不确定" |
| 斜率 > 0 | 在发散 | 告警，建议调参 |

---

### 5. GEO_OPT 异常归因决策树

以下是综合 SCF 状态、能量趋势、收敛指标的完整归因逻辑：

```
SCF未收敛?
├── 是 → 【最高优先级】后续所有结果不可信
│        if method == OT:
│          → 根据OT收敛模式(C/D/E)给出对应建议
│          → 所有OT调整无效时: 建议改对角化
│        elif method == DIAG:
│          → 根据对角化收敛模式(C/E/F)给出对应建议
│          → 绝缘体: 建议改OT
│
└── 否 → 继续检查能量趋势
         │
         ├── 能量震荡?
         │   ├── 同时SCF迭代次数波动大 → 根因: SCF收敛质量不稳定
         │   │                           建议: 收紧 EPS_SCF
         │   └── SCF迭代次数稳定 → 根因: 优化步长太大
         │                          建议: 减小 TRUST_RADIUS / MAX_STEP_SIZE
         │
         ├── 能量突然大幅上升?
         │   ├── 该步SCF未收敛 → 根因: SCF问题
         │   └── 该步SCF收敛   → 根因: 步长太大
         │
         ├── max_gradient不收敛 但其他三项收敛?
         │   → 根因: 个别原子高受力位置
         │   → 建议: 检查并手动微调受力最大的原子
         │
         └── 步数>100仍未收敛?
             → 根因: 初始结构太差 或 收敛标准太严
             → 建议: 放宽标准先粗优化，或换更好初始结构
```

---
---

## 附录：诊断结论与推荐调整速查总表

### A. SCF 相关（28项）

| # | 诊断结论 | 触发条件 | 推荐调整 |
|---|---------|---------|---------|
| 1 | OT正常收敛 | 能量单调降，n<20 | — |
| 2 | OT慢收敛-PRECONDITIONER | n>30, 用FULL_KINETIC | 换 FULL_SINGLE_INVERSE |
| 3 | OT慢收敛-PRECONDITIONER | n>30, 用FULL_SINGLE_INVERSE | 换 FULL_ALL（小体系） |
| 4 | OT慢收敛-MINIMIZER | n>30, 用FULL_ALL | DIIS→CG |
| 5 | OT能量上升-步长 | dE>0, STEPSIZE默认 | 减小到 0.05 或 0.02 |
| 6 | OT能量上升-线搜索 | dE>0, LINESEARCH 2PNT | 换 3PNT 或 GOLD |
| 7 | OT能量上升-精度 | dE>0, 以上均正常 | 收紧 EPS_DEFAULT |
| 8 | OT密度停滞-MINIMIZER | 密度变化不降 | DIIS→CG |
| 9 | OT密度停滞-带隙 | 小带隙体系 | 加 ENERGY_GAP 0.05~0.2 |
| 10 | OT密度震荡 | DIIS子空间外推失败 | 换CG |
| 11 | OUTER_SCF频繁触发 | 触发>3次 | 增大内层 MAX_SCF |
| 12 | 内外层均不收敛 | — | 检查结构 / 增大外层MAX_SCF / 调OT参数 / 改对角化 |
| 13 | DIAG正常收敛 | n<30 | — |
| 14 | DIAG震荡收敛 | 振幅衰减 | 可选减小ALPHA |
| 15 | DIAG震荡发散-ALPHA | 振幅递增 | ALPHA 0.3→0.1→0.05 |
| 16 | DIAG震荡发散-混合 | 用LINEAR MIXING | 换 BROYDEN_MIXING |
| 17 | DIAG震荡发散-缓冲 | NBUFFER小 | 增大到 15 |
| 18 | DIAG缓慢收敛-ALPHA | n>50, ALPHA偏小 | 增大 ALPHA (0.1→0.2) |
| 19 | DIAG缓慢收敛-MOS | n>50, ADDED_MOS少 | 增大 ADDED_MOS |
| 20 | charge sloshing-ALPHA | 周期2强震荡 | ALPHA→0.05~0.1 |
| 21 | charge sloshing-SMEARING | — | 提高温度 300→500→1000K |
| 22 | charge sloshing-缓冲 | — | BROYDEN + NBUFFER 15 |
| 23 | charge sloshing-MOS | — | 增大 ADDED_MOS |
| 24 | 金属无SMEARING | 金属体系缺SMEARING | 启用 SMEARING |
| 25 | SMEARING温度不当 | <100K 或 >1000K | 调整到 100~1000K |
| 26 | ADDED_MOS不足 | <10 且金属 | 增大 |
| 27 | OT用于金属体系 | 需部分占据 | 改对角化 |
| 28 | DIAG用于宽带隙绝缘体 | 收敛慢或内存不足 | 改OT |

### B. GEO_OPT 相关（11项）

| # | 诊断结论 | 触发条件 | 推荐调整 |
|---|---------|---------|---------|
| 1 | 收敛成功 | 四指标全YES | — |
| 2 | 仅max_grad未收敛 | 其余三项已收敛 | 检查受力最大原子，手动微调 |
| 3 | 仅max_disp未收敛 | 力已收敛 | 减小 TRUST_RADIUS / MAX_STEP_SIZE |
| 4 | 全部未收敛 | — | 换优化器 (BFGS→LBFGS→CG)；重准备初始结构 |
| 5 | 能量震荡+SCF波动 | 震荡率>0.4 且 SCF迭代次数波动大 | 收紧 EPS_SCF |
| 6 | 能量震荡+SCF稳定 | 震荡率>0.4 且 SCF稳定 | 减小 TRUST_RADIUS / MAX_STEP_SIZE |
| 7 | 能量突升+SCF问题 | ΔE>0.01 且 SCF未收敛 | 优先解决SCF收敛问题 |
| 8 | 能量突升+步长问题 | ΔE>0.01 且 SCF已收敛 | 减小步长 |
| 9 | 能量下降减速 | 后期\|ΔE\|< 前期1% 且未收敛 | 换优化器；或加微小随机扰动重优化 |
| 10 | 步数过多 | n>100 未收敛 | 宽松标准粗优化→严格标准细化 |
| 11 | 收敛停滞/发散 | log拟合斜率 ≥ 0 | 调参或换优化器 |
