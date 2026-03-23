# 原子间距异常检测：自适应阈值方案

## 设计目标

对任意元素组合自动生成合理的最短距离告警阈值，不需要用户手动输入。兼顾通用性（共价半径物理下限）和适应性（从轨迹统计学习）。

---

## 三层阈值体系

```
层级1: 用户手动指定（最高优先级，直接覆盖）
层级2: 轨迹统计自适应阈值（正常情况下使用）
层级3: 共价半径物理下限（兜底保护）

最终阈值 = 用户值 if 用户指定
         else max(统计阈值, 共价半径下限)
```

---

## 层级3：共价半径下限（内置，零成本）

### 数据源

内置一张共价半径查找表，覆盖前86号元素。数据来自 Pyykko & Atsumi 2009，单位 Å。如果环境中有 ASE，也可以从 `ase.data.covalent_radii` 读取。

```python
# 精简版，只列出固态电解质常见元素，完整表应覆盖1-86号
COVALENT_RADII = {
    'H':  0.31, 'He': 0.28,
    'Li': 1.28, 'Be': 0.96, 'B':  0.84, 'C':  0.76, 'N':  0.71, 'O':  0.66, 'F':  0.57,
    'Na': 1.66, 'Mg': 1.41, 'Al': 1.21, 'Si': 1.11, 'P':  1.07, 'S':  1.05, 'Cl': 1.02,
    'K':  2.03, 'Ca': 1.76, 'Ti': 1.60, 'V':  1.53, 'Cr': 1.39, 'Mn': 1.39, 'Fe': 1.32,
    'Co': 1.26, 'Ni': 1.24, 'Cu': 1.32, 'Zn': 1.22, 'Ga': 1.22, 'Ge': 1.20,
    'Zr': 1.75, 'Nb': 1.64, 'Mo': 1.54,
    'La': 2.07, 'Ce': 2.04, 'Nd': 2.01,
    'Ta': 1.70, 'W':  1.62,
}
```

### 下限计算

```python
def get_hard_floor(elem_a: str, elem_b: str, factor: float = 0.5) -> float:
    """
    共价半径加和 × factor 作为物理下限。
    factor=0.5 意味着两原子距离小于正常键长一半时才触发，
    这已经是极端非物理的情况。
    """
    r_a = COVALENT_RADII[elem_a]
    r_b = COVALENT_RADII[elem_b]
    return (r_a + r_b) * factor
```

示例值：

| 元素对 | 共价半径和(Å) | 下限(×0.5) |
|--------|-------------|-----------|
| Li-O   | 1.94        | 0.97      |
| Li-Li  | 2.56        | 1.28      |
| La-O   | 2.73        | 1.37      |
| Zr-O   | 2.41        | 1.21      |
| Ta-O   | 2.36        | 1.18      |
| O-O    | 1.32        | 0.66      |
| Li-F   | 1.85        | 0.93      |
| Al-F   | 1.78        | 0.89      |

---

## 层级2：轨迹统计自适应阈值

### 前提条件

- 轨迹帧数 ≥ 50（少于50帧数据不够，回退到层级3）
- 假设前 N_calib 帧（默认100帧或总帧数的10%，取较小值）是正常的

### 计算流程

```
输入: 轨迹前 N_calib 帧
输出: 每种元素对 (A, B) 的告警阈值 threshold[(A,B)]

1. 对每一帧，用 neighbor list 找出截断距离 r_cut 内的所有原子对
   r_cut = max(所有元素对的共价半径和) × 1.5
   （只关心近距离的对，远的不需要统计）

2. 对每种元素对 (A, B)，收集所有帧中该元素对的最短距离
   min_dists[(A,B)] = [每帧中A-B最短距离]
   长度 = N_calib

3. 计算统计量
   mu = mean(min_dists[(A,B)])
   sigma = std(min_dists[(A,B)])

4. 设定阈值
   stat_threshold = mu - 5 * sigma

5. 与物理下限取max
   threshold[(A,B)] = max(stat_threshold, hard_floor[(A,B)])
```

### 为什么用 μ - 5σ

- 正态分布下 μ-5σ 对应 3×10⁻⁷ 的概率，几乎不可能在正常运行中触发
- 比 μ-3σ（0.1%概率）更宽松，避免正常波动导致误报
- 比固定阈值更贴合实际体系：不同元素对的距离分布宽度差异很大

### 边界情况处理

```python
def compute_adaptive_thresholds(
    frames: list,          # 校准帧列表
    elements: list[str],   # 元素符号列表，与原子顺序对应
    cell: np.ndarray,      # 晶格矩阵 3×3（NVT/NVE固定，NPT取第一帧）
    n_sigma: float = 5.0,
    min_samples: int = 50,
) -> dict[tuple[str,str], float]:
    """
    返回每种元素对的告警阈值。
    
    边界情况:
    - 帧数 < min_samples: 返回空dict，调用方应回退到共价半径下限
    - 某元素对在截断距离内无数据: 说明该对距离很远，跳过（不需要监控）
    - sigma ≈ 0（某元素对距离几乎不变，如框架氧）: 用 mu × 0.8 作为阈值
    """
    
    if len(frames) < min_samples:
        return {}
    
    # 获取所有出现的元素对
    unique_elements = sorted(set(elements))
    pair_min_dists = {}  # {('Li','O'): [d1, d2, ...]}
    
    # 计算截断距离
    max_cov_sum = 0
    for i, e1 in enumerate(unique_elements):
        for e2 in unique_elements[i:]:
            cov_sum = COVALENT_RADII[e1] + COVALENT_RADII[e2]
            max_cov_sum = max(max_cov_sum, cov_sum)
    r_cut = max_cov_sum * 1.5
    
    for frame in frames:
        # 用 neighbor list 找 r_cut 内的原子对
        # 返回: i索引, j索引, 距离
        pairs = find_neighbors(frame, cell, r_cut)  # 需实现
        
        # 按元素对分组，记录每帧最短距离
        frame_min = {}  # {('Li','O'): min_dist_this_frame}
        for idx_i, idx_j, dist in pairs:
            e_i = elements[idx_i]
            e_j = elements[idx_j]
            pair = tuple(sorted([e_i, e_j]))
            if pair not in frame_min or dist < frame_min[pair]:
                frame_min[pair] = dist
        
        for pair, dist in frame_min.items():
            pair_min_dists.setdefault(pair, []).append(dist)
    
    # 计算阈值
    thresholds = {}
    for pair, dists in pair_min_dists.items():
        dists = np.array(dists)
        mu = np.mean(dists)
        sigma = np.std(dists)
        
        if sigma < 1e-6:
            # 距离几乎不变（如框架原子对）
            stat_thresh = mu * 0.8
        else:
            stat_thresh = mu - n_sigma * sigma
        
        # 与物理下限取max
        floor = get_hard_floor(pair[0], pair[1])
        thresholds[pair] = max(stat_thresh, floor)
    
    return thresholds
```

---

## 层级1：用户手动指定

```python
# 命令行参数形式
--dist-threshold Li-O:1.5 La-O:2.0 default:0.8

# 解析后覆盖对应元素对的阈值
# "default" 覆盖所有未指定的元素对
```

---

## 完整判断流程

```python
def get_thresholds(
    frames: list,
    elements: list[str],
    cell: np.ndarray,
    user_overrides: dict = None,  # 用户手动指定 {('Li','O'): 1.5}
) -> dict[tuple[str,str], float]:
    """
    三层阈值合并，返回最终阈值表。
    """
    
    # 层级3: 共价半径下限（所有元素对都有）
    unique_elems = sorted(set(elements))
    thresholds = {}
    for i, e1 in enumerate(unique_elems):
        for e2 in unique_elems[i:]:
            pair = (e1, e2)
            thresholds[pair] = get_hard_floor(e1, e2)
    
    # 层级2: 统计自适应（覆盖层级3）
    adaptive = compute_adaptive_thresholds(frames, elements, cell)
    for pair, thresh in adaptive.items():
        thresholds[pair] = thresh  # 已经内含max(统计值, 下限)
    
    # 层级1: 用户覆盖（最高优先级）
    if user_overrides:
        for pair, thresh in user_overrides.items():
            thresholds[pair] = thresh
    
    return thresholds


def check_frame(
    frame: np.ndarray,       # N×3 坐标
    elements: list[str],
    cell: np.ndarray,
    thresholds: dict,
) -> list[dict]:
    """
    检查单帧中是否有原子对距离低于阈值。
    
    返回异常列表:
    [
        {
            'atom_i': 12, 'atom_j': 45,
            'elem_i': 'Li', 'elem_j': 'O',
            'distance': 0.85,
            'threshold': 0.97,
        },
        ...
    ]
    """
    
    # 用最大阈值作为neighbor list截断
    max_thresh = max(thresholds.values()) * 1.2  # 留点余量
    
    # 找近邻
    pairs = find_neighbors(frame, cell, max_thresh)
    
    anomalies = []
    for idx_i, idx_j, dist in pairs:
        pair = tuple(sorted([elements[idx_i], elements[idx_j]]))
        if pair in thresholds and dist < thresholds[pair]:
            anomalies.append({
                'atom_i': idx_i,
                'atom_j': idx_j,
                'elem_i': elements[idx_i],
                'elem_j': elements[idx_j],
                'distance': dist,
                'threshold': thresholds[pair],
            })
    
    return anomalies
```

---

## 距离计算的性能优化

### neighbor list 实现选择

优先级：

```
1. ASE (如果可用):
   from ase.neighborlist import neighbor_list
   i, j, d = neighbor_list('ijd', atoms, cutoff=r_cut)
   # O(N) 复杂度，内部用 cell list

2. scipy (几乎总是可用):
   from scipy.spatial import cKDTree
   # 需要手动处理周期性：复制镜像原子
   # O(N log N) 复杂度

3. 纯numpy暴力计算 (兜底):
   # O(N²)，小体系(<300原子)也够快
```

### 抽帧策略

不需要逐帧检查，按阶段调整频率：

```python
def get_check_interval(total_frames: int) -> int:
    """
    根据总帧数决定检查间隔。
    前期密集（捕捉初期异常），后期稀疏（节省时间）。
    """
    if total_frames < 200:
        return 1          # 全查
    elif total_frames < 2000:
        return 5          # 每5帧
    elif total_frames < 20000:
        return 20         # 每20帧
    else:
        return 50         # 每50帧


def check_trajectory(
    frames: list,
    elements: list[str],
    cells: list,           # NPT下每帧不同，NVT/NVE固定
    thresholds: dict,
    interval: int = None,
) -> list[dict]:
    """
    遍历轨迹检查异常。
    
    返回: [{frame_idx, anomalies}, ...]
    """
    
    if interval is None:
        interval = get_check_interval(len(frames))
    
    results = []
    for i in range(0, len(frames), interval):
        cell = cells[i] if isinstance(cells, list) else cells
        anomalies = check_frame(frames[i], elements, cell, thresholds)
        if anomalies:
            results.append({
                'frame_idx': i,
                'anomalies': anomalies,
            })
    
    # 如果在抽查帧中发现异常，对异常帧前后加密检查
    if results:
        for r in results[:]:  # 遍历副本
            start = max(0, r['frame_idx'] - interval)
            end = min(len(frames), r['frame_idx'] + interval)
            for j in range(start, end):
                if j % interval == 0:
                    continue  # 已经查过
                cell = cells[j] if isinstance(cells, list) else cells
                anomalies = check_frame(frames[j], elements, cell, thresholds)
                if anomalies:
                    results.append({
                        'frame_idx': j,
                        'anomalies': anomalies,
                    })
    
    results.sort(key=lambda x: x['frame_idx'])
    return results
```

---

## 计算量估算

以200原子LLZTO超胞、50000帧轨迹为例：

| 方案 | 距离计算次数 | 估算耗时 |
|------|------------|---------|
| 暴力O(N²)逐帧 | 50000 × 19900 = 10亿 | ~数分钟 |
| 暴力O(N²)抽帧(每20帧) | 2500 × 19900 = 5000万 | ~几秒 |
| neighbor list逐帧 | 50000 × ~2000(近邻) = 1亿 | ~十几秒 |
| neighbor list抽帧(每20帧) | 2500 × ~2000 = 500万 | ~1秒内 |

**结论：neighbor list + 抽帧，200原子体系5万帧在1秒内完成。**

校准阶段（前100帧全查）的开销：neighbor list × 100帧 ≈ 0.02秒，可以忽略。
