# DWG文档提取功能实现方案

## 一、功能概述

从DWG/DXF文件中提取文本内容，按照指定JSON格式输出绘图指令。

**输入**: DXF文件（DWG需先转换为DXF）
**输出**: JSON文件，包含`drawing_instructions`数组

**目标格式示例**:
```json
{
    "drawing_instructions": [
        {
            "id": 0,
            "text": "1 工程概况",
            "coords": [
                [320.0, 220.0],
                [393.0, 220.0],
                [393.0, 244.0],
                [320.0, 244.0]
            ]
        }
    ]
}
```

## 二、现有架构分析

### 2.1 核心模块现状

| 模块 | 状态 | 说明 |
|------|------|------|
| `dxf_parser/` | ✅ 已完成 | 可解析DXF文件，提取Textbox等实体 |
| `batch_processor.py` | ⚠️ 部分实现 | `process_dwg_file`为占位符，返回SKIPPED |
| `convert_ocr_format.py` | ✅ 已完成 | PDF OCR结果转换（可参考） |
| `dwg.py` | ✅ 已有 | 文本排序算法（依赖四边形坐标） |

### 2.2 Textbox模型分析

**位置**: `src/dxf_parser/models.py:127-162`

**关键字段**:
- `coords: List[List[float]]` - 定位点坐标（锚点，单点），保持向后兼容
- `height: float` - 文本高度
- `width: float` - 文本宽度因子
- `angle_rad: float` - 旋转角度（弧度）
- `halign: int` - 水平对齐方式
- `valign: int` - 垂直对齐方式
- `scale_x: float` - X方向缩放比例
- `outline_coords: List[List[float]]` - **新增字段**，四边形外轮廓顶点（4个点）

### 2.3 关键问题识别

**问题1: Textbox.coords格式不匹配** - **已通过新增字段解决**
- **现状**: `coords = [[svg_x, svg_y]]`（单点，锚点）
- **需求**: `[[x1,y1], [x2,y2], [x3,y3], [x4,y4]]`（四边形顶点）
- **解决方案**: 新增`outline_coords`字段存储四边形顶点，**保持coords不变**实现向后兼容
- **优势**: 不影响`dwg.py`之外的现有代码，仅输出模块使用outline_coords

**问题2: 文本宽度未计算**
- DXF TEXT实体缺少实际宽度信息
- 需要根据字体高度、字符数和宽度因子估算

**问题3: 对齐方式未处理**
- DXF支持9种对齐组合（halign × valign）
- 锚点位置取决于对齐方式

## 三、技术方案设计

### 3.1 方案选择

**核心策略**: 新增`outline_coords`字段存储四边形顶点，保留`coords`作为定位点

**理由**:
1. **向后兼容** - 不破坏现有代码（renderer.py、dwg.py等）
2. **风险隔离** - 仅影响新增的convert_dxf_format.py
3. **调试便利** - 保留锚点信息，便于问题排查
4. **数据完整** - 同时拥有锚点和外轮廓，满足不同场景需求

**设计决策**:
- `coords`: 锚点坐标（单点），保持原有语义，用于定位和调试
- `outline_coords`: 四边形外轮廓顶点（4个点，逆时针），用于输出和边界计算

### 3.2 四边形顶点计算算法

#### 步骤1: 计算文本宽度

```python
def calculate_text_width(height: float, width_factor: float, text: str) -> float:
    """
    计算文本实际宽度

    Args:
        height: 字体高度
        width_factor: DXF宽度因子（通常为1.0）
        text: 文本内容

    Returns:
        文本宽度
    """
    if not text:
        return 0.0

    # SHX字体平均字符宽度系数（约0.6倍高度）
    AVG_CHAR_WIDTH_RATIO = 0.6

    # 考虑缩放比例
    effective_width = height * width_factor * AVG_CHAR_WIDTH_RATIO
    return effective_width * len(text)
```

**说明**:
- 使用0.6系数适用于SHX矢量字体（工程图纸常用）
- 若使用TTF字体，系数可能不同（约0.5-0.7）
- 这是估算值，精确计算需要字体度量信息

#### 步骤2: 确定锚点偏移

根据DXF对齐方式调整矩形基准点位置：

**水平对齐 (halign)**:
| 值 | 含义 | 锚点相对位置 |
|----|------|------------|
| 0 | LEFT | 锚点在左侧 |
| 1 | CENTER | 锚点在水平中心 |
| 2 | RIGHT | 锚点在右侧 |
| 3 | ALIGN | 对齐点（特殊） |
| 4 | MIDDLE | 水平居中（同1） |
| 5 | FIT | 拉伸适应（同0） |

**垂直对齐 (valign)**:
| 值 | 含义 | 锚点相对位置 |
|----|------|------------|
| 0 | BASELINE | 锚点在基线（底部） |
| 1 | BOTTOM | 锚点在底部 |
| 2 | MIDDLE | 锚点在垂直中心 |
| 3 | TOP | 锚点在顶部 |

**简化处理**:
- 默认假设锚点为**左下角**（halign=0, valign=0或1）
- 根据halign/valign调整矩形位置：
  - `halign==1`（居中）: x偏移 `-text_width/2`
  - `halign==2`（右对齐）: x偏移 `-text_width`
  - `valign==2`（中间）: y偏移 `-height/2`
  - `valign==3`（顶部）: y偏移 `-height`

**注意**: `align_point`在halign=3时使用，此处简化处理为左下角。

#### 步骤3: 计算未旋转的矩形顶点

```python
def calculate_rectangle_corners(
    anchor_x: float,
    anchor_y: float,
    width: float,
    height: float,
    halign: int = 0,
    valign: int = 0
) -> List[List[float]]:
    """
    计算矩形四个顶点（逆时针顺序）

    顶点顺序: 左下 → 右下 → 右上 → 左上
    """
    # 根据对齐方式调整锚点偏移
    dx = 0.0
    dy = 0.0

    # 水平对齐调整
    if halign == 1:  # CENTER
        dx = -width / 2
    elif halign == 2:  # RIGHT
        dx = -width
    # halign == 0 (LEFT) 或其他: dx = 0

    # 垂直对齐调整
    if valign == 2:  # MIDDLE
        dy = -height / 2
    elif valign == 3:  # TOP
        dy = -height
    # valign == 0 (BASELINE) 或 1 (BOTTOM): dy = 0

    # 调整后的左下角
    x0 = anchor_x + dx
    y0 = anchor_y + dy

    # 四个顶点（逆时针）
    return [
        [x0, y0],                      # 左下
        [x0 + width, y0],              # 右下
        [x0 + width, y0 + height],     # 右上
        [x0, y0 + height]              # 左上
    ]
```

#### 步骤4: 应用旋转变换

```python
import math

def rotate_points(
    points: List[List[float]],
    center_x: float,
    center_y: float,
    angle_rad: float
) -> List[List[float]]:
    """
    绕指定中心点旋转多边形顶点

    Args:
        points: 顶点列表
        center_x: 旋转中心X坐标
        center_y: 旋转中心Y坐标
        angle_rad: 旋转角度（弧度，逆时针为正）

    Returns:
        旋转后的顶点列表
    """
    if abs(angle_rad) < 1e-10:
        return points

    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)

    rotated = []
    for x, y in points:
        dx = x - center_x
        dy = y - center_y
        rotated_x = center_x + dx * cos_a - dy * sin_a
        rotated_y = center_y + dx * sin_a + dy * cos_a
        rotated.append([rotated_x, rotated_y])

    return rotated
```

**旋转中心**: 对齐点 `(svg_x, svg_y)`（即调整前的锚点）

#### 步骤5: 完整算法流程

```python
def compute_textbox_quadrilateral(
    anchor_x: float,
    anchor_y: float,
    height: float,
    width_factor: float,
    text: str,
    angle_rad: float = 0.0,
    halign: int = 0,
    valign: int = 0
) -> List[List[float]]:
    """
    计算Textbox的四边形顶点

    Args:
        anchor_x: 锚点X坐标（对齐点）
        anchor_y: 锚点Y坐标（对齐点）
        height: 字体高度
        width_factor: 宽度因子
        text: 文本内容
        angle_rad: 旋转角度（弧度）
        halign: 水平对齐方式
        valign: 垂直对齐方式

    Returns:
        四边形顶点列表（逆时针顺序）
    """
    # 1. 计算文本宽度
    text_width = calculate_text_width(height, width_factor, text)

    # 2. 计算未旋转的矩形顶点（根据对齐方式调整）
    corners = calculate_rectangle_corners(
        anchor_x, anchor_y, text_width, height, halign, valign
    )

    # 3. 应用旋转（围绕原始锚点）
    if abs(angle_rad) > 1e-10:
        corners = rotate_points(corners, anchor_x, anchor_y, angle_rad)

    return corners
```

### 3.3 修改add_text_textbox函数

**文件**: `src/dxf_parser/parsers.py:335-407`

**修改要点**:

1. 在函数末尾设置`coords`前调用`compute_textbox_quadrilateral`
2. 传递必要参数：`svg_x`, `svg_y`, `height`, `width`, `content`, `angle_rad`, `halign`, `valign`
3. 将计算结果赋值给`_textbox.outline_coords`
4. 保留`coords`为定位点：`_textbox.coords = [[svg_x, svg_y]]`
5. 保留原有的Y轴翻转逻辑（`svg_y = -align_pt.y`）

**伪代码**:
```python
def add_text_textbox(...) -> Optional[Textbox]:
    _textbox = Textbox()
    # ... 现有代码获取参数 ...

    # 保持coords为定位点（锚点）
    _textbox.coords = [[svg_x, svg_y]]

    # 新增：计算四边形外轮廓
    _textbox.outline_coords = compute_textbox_quadrilateral(
        anchor_x=svg_x,
        anchor_y=svg_y,
        height=height,
        width_factor=scaleX,  # 或entity.dxf.width
        text=content,
        angle_rad=rotation,
        halign=halign,
        valign=valign
    )

    # ... 其余赋值 ...
    return _textbox
```

### 3.4 转换模块设计

**新文件**: `src/convert_dxf_format.py`

**功能**: 将`ParsedResult`转换为目标JSON格式

**核心函数**:
```python
def convert_dxf_to_drawing_instructions(
    parsed_result: "ParsedResult",
    include_filter: Callable[[str], bool] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """
    转换DXF解析结果为绘图指令格式

    Args:
        parsed_result: DXF解析结果
        include_filter: 可选的过滤函数，决定是否包含某条文本

    Returns:
        符合目标格式的字典
    """
    drawing_instructions = []

    for idx, textbox in enumerate(parsed_result.textboxes):
        # 清理文本
        text = clean_text(textbox.text)
        if not text:
            continue

        # 可选过滤
        if include_filter and not include_filter(text):
            continue

        # 验证outline_coords
        if not textbox.outline_coords or len(textbox.outline_coords) != 4:
            continue

        drawing_instructions.append({
            "id": idx,
            "text": text,
            "coords": textbox.outline_coords  # 使用外轮廓坐标
        })

    return {"drawing_instructions": drawing_instructions}
```

**辅助函数**: `clean_text`（从`convert_ocr_format.py`复制或参考）

**注意事项**:
- 使用`textbox.outline_coords`而非`textbox.coords`
- 验证outline_coords存在且包含4个点
- `include_filter`示例：过滤空文本、特定图层、文本高度等

### 3.5 集成到BatchProcessor

**修改文件**: `src/batch_processor.py`

**实现`process_dwg_file`方法**:

```python
def process_dwg_file(self, file_path: str, output_dir: str) -> FileResult:
    """处理单个 DXF/DWG 文件"""
    start_time = time.time()
    file_dir = output_dir
    Path(file_dir).mkdir(parents=True, exist_ok=True)

    try:
        from .dxf_parser import parse_dxf
        from .convert_dxf_format import convert_dxf_to_drawing_instructions

        # 1. 解析DXF文件
        parsed_result = parse_dxf(file_path)

        # 2. 转换为目标格式
        drawing_data = convert_dxf_to_drawing_instructions(parsed_result)

        # 3. 保存JSON文件
        stem = Path(file_path).stem
        output_path = Path(file_dir) / f"{stem}_converted.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(drawing_data, f, ensure_ascii=False, indent=4)

        count = len(drawing_data.get("drawing_instructions", []))
        logger.info("已转换: %s (共 %d 条记录)", output_path, count)

        processing_time = time.time() - start_time
        return FileResult(
            input_path=file_path,
            output_path=file_dir,
            format="dwg",
            page_count=1,  # DXF/DWG视为单文件
            drawing_instructions_count=count,
            status=ProcessingStatus.SUCCESS,
            processing_time=processing_time,
        )

    except Exception as e:
        processing_time = time.time() - start_time
        if os.environ.get("MODE") == "develop":
            raise
        logger.exception("处理 DWG 文件失败: %s", file_path)
        return FileResult(
            input_path=file_path,
            output_path=output_dir,
            format="dwg",
            page_count=0,
            drawing_instructions_count=0,
            status=ProcessingStatus.FAILED,
            error_message=str(e),
            processing_time=processing_time,
        )
```

**关键差异**:
- PDF处理有多页（`page_count`为页数），DWG/DXF为单文件（`page_count=1`）
- 输出文件名不含`_pageN`后缀
- 不使用`save_raw`选项（DXF解析结果不保存中间格式）

## 四、实施步骤

### 步骤1: 修改models.py

**目标**: 新增`outline_coords`字段

**修改位置**: `src/dxf_parser/models.py:139-162`

**修改内容**:
1. **Line 140后新增字段**（在`tier`之前或之后）:
```python
outline_coords: List[List[float]] = field(default_factory=list)
```
2. **修改to_dict()方法**：在返回字典中添加`"outline_coords": self.outline_coords`

**验证方法**:
```python
from src.dxf_parser.models import Textbox
tb = Textbox()
assert hasattr(tb, 'outline_coords')
assert tb.outline_coords == []
```

### 步骤2: 在geometry.py添加计算函数

**位置**: `src/dxf_parser/geometry.py`（文件末尾）

**内容**: 添加4个几何计算函数
- `calculate_text_width(height, width_factor, text)`
- `calculate_rectangle_corners(anchor_x, anchor_y, width, height, halign, valign)`
- `rotate_points(points, center_x, center_y, angle_rad)`
- `compute_textbox_quadrilateral(...)` - 组合函数

**依赖**:
- 仅使用标准库`math`
- 注意文件已导入`math`，可直接使用

**注意**:
- 确保四边形顶点顺序：逆时针（左下→右下→右上→左上）

### 步骤3: 修改parsers.py计算outline_coords

**位置**: `src/dxf_parser/parsers.py:335-407`

**修改内容**:
1. **文件顶部导入**（Line 15-19后）:
```python
from .geometry import compute_textbox_quadrilateral
```
2. **在add_text_textbox函数内**（Line 393前）:
```python
# 计算四边形外轮廓
_textbox.outline_coords = compute_textbox_quadrilateral(
    anchor_x=svg_x,
    anchor_y=svg_y,
    height=height,
    width_factor=scaleX,
    text=content,
    angle_rad=rotation,
    halign=halign,
    valign=valign
)

# 保持coords为定位点（锚点）
_textbox.coords = [[svg_x, svg_y]]  # Line 393
```

**验证方法**:
```python
textbox = add_text_textbox(...)
assert len(textbox.coords) == 1  # 定位点
assert len(textbox.outline_coords) == 4  # 四边形
```

### 步骤4: 创建convert_dxf_format.py

**位置**: `src/convert_dxf_format.py`

**内容**:
- `clean_text(text)` 函数
- `convert_dxf_to_drawing_instructions(parsed_result, include_filter=None)` 函数

**依赖**:
- 无外部依赖（仅标准库re、typing）
- 注意：函数参数使用`ParsedResult`类型，使用字符串字面量避免循环导入

**关键逻辑**:
```python
for idx, textbox in enumerate(parsed_result.textboxes):
    text = clean_text(textbox.text)
    if not text:
        continue
    if include_filter and not include_filter(text):
        continue
    if not textbox.outline_coords or len(textbox.outline_coords) != 4:
        continue
    drawing_instructions.append({
        "id": idx,
        "text": text,
        "coords": textbox.outline_coords
    })
```

### 步骤5: 实现process_dwg_file

**位置**: `src/batch_processor.py:293-312`

**修改**: 替换占位符返回为完整实现

**依赖添加**:
```python
# 文件开头确保已导入
import json
from pathlib import Path
import logging
```

**方法内导入**:
```python
from .dxf_parser import parse_dxf
from .convert_dxf_format import convert_dxf_to_drawing_instructions
```

**完整实现**: 参考3.5节（保持不变）

## 五、坐标系统与约定

### 5.1 坐标系

- **DXF坐标系**: Y轴向上为正（标准笛卡尔坐标系）
- **SVG/输出坐标系**: Y轴向下为正（屏幕坐标系）
- **转换**: `svg_y = -dxf_y`（已在`parsers.py`中处理）

### 5.2 坐标顺序

**四边形顶点顺序**: 逆时针
1. 左下 `[x0, y0]`
2. 右下 `[x1, y1]`
3. 右上 `[x2, y2]`
4. 左上 `[x3, y3]`

**理由**: 符合常见图形API的逆时针约定，便于后续填充判断。

### 5.3 单位

- DXF单位通常为毫米（mm）
- 输出保持原始单位，不进行缩放

## 六、风险评估与应对

### 6.1 技术风险

| 风险 | 可能性 | 影响 | 应对措施 |
|------|--------|------|----------|
| 文本宽度估算偏差大 | 中 | 中 | 1. 使用可配置的系数<br>2. 支持后续校准<br>3. 可考虑从DXF提取实际宽度（如有） |
| 对齐方式处理不完整 | 中 | 低 | 1. 先实现常用组合（0,0）、(1,2)等<br>2. 记录未处理情况<br>3. 根据实际测试逐步完善 |
| MTEXT实体未处理 | 高 | 中 | 1. `parse_dxf`已使用MTextExplode展开MTEXT<br>2. 验证展开后的TEXT实体是否正确解析 |
| 字体差异导致宽度偏差 | 中 | 低 | 1. SHX字体用0.6系数<br>2. TTF字体可调整系数<br>3. 提供配置选项 |
| 旋转角度处理错误 | 低 | 中 | 1. 单元测试覆盖0°, 45°, 90°<br>2. 验证旋转中心正确性 |
| 坐标超出边界（负值） | 低 | 低 | 1. 输出不做限制<br>2. structuralreview系统应能处理任意坐标 |

### 6.2 兼容性风险

| 风险 | 可能性 | 影响 | 应对措施 |
|------|--------|------|----------|
| 现有代码依赖coords为四边形 | 低 | 中 | 1. 分析影响范围（dwg.py使用coords作为锚点，语义匹配）<br>2. 不修改现有coords语义<br>3. 回归测试验证dwg.py正常工作 |
| outline_coords计算错误 | 中 | 低 | 1. 单元测试覆盖<br>2. 集成测试验证<br>3. 可视化检查输出结果 |

## 七、性能考虑

- **内存**: DXF文件通常较小，`parse_dxf`一次性加载到内存，新增`outline_coords`字段增加约4倍坐标存储，可接受
- **计算**: 四边形顶点计算为O(1)操作，性能影响可忽略（约增加10-20条指令/文本框）
- **I/O**: 每个DXF文件输出一个JSON文件，与PDF每页一个文件类似，JSON体积约增加3倍（coords→outline_coords），可接受

## 八、向后兼容性保证

**核心设计原则**: 不破坏任何现有代码

### 8.1 影响隔离

```
现有模块（renderer.py, dwg.py等）
       ↓ 只读coords（定位点）
       ✅ 完全兼容，无需修改

新增模块（convert_dxf_format.py）
       ↓ 使用outline_coords（四边形）
       ✅ 风险隔离，不影响现有模块
```

### 8.2 验证清单

- [ ] `dwg.py`的`organize_text_boxes`继续正常工作
- [ ] 所有单元测试通过
- [ ] 集成测试验证输出格式
- [ ] 不修改任何使用`coords`的现有代码

## 八、扩展性

### 8.1 配置化几何计算

未来可添加配置类，支持参数调整：

```python
class DxfGeometryConfig:
    char_width_ratio: float = 0.6  # 字符宽度系数（可针对不同字体调整）
    default_font_width_ratio: float = 0.6  # 默认字体
    shx_font_width_ratio: float = 0.6  # SHX字体
    ttf_font_width_ratio: float = 0.5  # TTF字体（中文字体可能不同）
    precision: int = 6  # 坐标精度（小数位数）
```

### 8.2 未来可添加的配置选项

```python
class DxfConfig:
    geometry: DxfGeometryConfig = DxfGeometryConfig()
    include_layers: List[str] = None  # 图层过滤
    min_text_height: float = 0.0  # 最小文本高度过滤
    max_text_height: float = float('inf')  # 最大文本高度过滤
```

### 8.3 支持的实体扩展

当前仅提取TEXT实体，未来可支持：
- MTEXT（多行文本） - 需拆分或保持原样
- ATTRIB/ATTDEF（属性） - 块属性文本
- 表格（TABLE） - 结构化文本

### 8.4 输出格式扩展

可抽象转换器接口，支持多种输出格式：
```python
class OutputFormatter(ABC):
    @abstractmethod
    def format(self, parsed_result: ParsedResult) -> Any:
        pass

class DrawingInstructionsFormatter(OutputFormatter):
    # 当前实现，使用outline_coords

class JsonLinesFormatter(OutputFormatter):
    # 每行一个文本记录

class CsvFormatter(OutputFormatter):
    # CSV格式，适合表格处理
```

## 九、测试计划

### 9.1 单元测试

**测试文件**: `tests/test_dxf_quad_calc.py`

**测试用例**:
1. `test_calculate_text_width()` - 验证宽度计算
2. `test_calculate_rectangle_corners_halign()` - 测试水平对齐（左、中、右）
3. `test_calculate_rectangle_corners_valign()` - 测试垂直对齐（基线、居中、顶部）
4. `test_rotate_points_90deg()` - 测试90°旋转
5. `test_compute_textbox_quadrilateral_integration()` - 集成测试（无旋转）
6. `test_compute_textbox_quadrilateral_with_rotation()` - 集成测试（有旋转）
7. `test_outline_coords_vs_coords()` - 验证outline_coords和coords的关系

**关键断言**:
```python
textbox = add_text_textbox(...)
assert len(textbox.coords) == 1  # 定位点
assert len(textbox.outline_coords) == 4  # 四边形
```

### 9.2 集成测试

**测试文件**: `tests/test_dwg_integration.py`

**测试用例**:
1. `test_process_dxf_file()` - 处理简单DXF文件
2. `test_output_json_format()` - 验证输出JSON格式
3. `test_outline_coords_are_quadrilateral()` - 验证outline_coords为四边形
4. `test_coords_remain_anchor()` - 验证coords仍为单点定位
5. `test_text_content_extracted()` - 验证文本提取正确性
6. `test_convert_uses_outline_coords()` - 验证转换模块使用outline_coords

### 9.3 回归测试

- ✅ `dwg.py`的`organize_text_boxes`使用`coords`（定位点），**无需修改**
- ✅ PDF处理流程不受影响
- ✅ 其他使用`coords`的模块（如有）保持兼容

### 9.4 兼容性验证

```python
# 验证Textbox.to_dict()包含新字段
tb_dict = textbox.to_dict()
assert "coords" in tb_dict
assert "outline_coords" in tb_dict
assert len(tb_dict["coords"]) == 1
assert len(tb_dict["outline_coords"]) == 4
```

## 十、依赖与约束

### 10.1 依赖库

| 库 | 版本 | 用途 |
|----|------|------|
| ezdxf | >=1.0 | DXF文件解析 |
| pydantic | 2.12.5 | 配置验证（可选） |
| Python | 3.10+ | 运行环境 |

### 10.2 系统约束

- DXF文件编码应为UTF-8或支持中文编码
- 文本实体应为TEXT类型（MTEXT已展开）
- 坐标系统为世界坐标系（WCS）

### 10.3 已知限制

1. **文本宽度估算**: 使用平均系数，不精确
2. **字体支持**: SHX字体效果较好，TTF字体可能需要调整系数
3. **复杂对齐**: halign=3（ALIGN）可能处理不完整
4. **嵌套块**: 块（BLOCK）中的TEXT实体已展开，但属性可能丢失
5. **向后兼容性**: 虽然coords语义保持，但如有代码期望coords为多点，需要适配（但这是现有代码，应该不存在）

## 十一、验收标准

- [ ] `models.py`新增`outline_coords`字段并在`to_dict()`中序列化
- [ ] `parsers.py`的`add_text_textbox`计算`outline_coords`
- [ ] `coords`保持为定位点（单点坐标）`[[x, y]]`
- [ ] `outline_coords`为四边形顶点（4个坐标点，逆时针）
- [ ] `geometry.py`实现4个计算函数
- [ ] `convert_dxf_format.py`使用`outline_coords`输出
- [ ] `batch_processor.py`完整实现`process_dwg_file`
- [ ] `dwg.py`的`organize_text_boxes`继续正常工作（使用coords）
- [ ] 单元测试通过率100%
- [ ] 集成测试验证DXF→JSON流程
- [ ] 文档更新完成（包含向后兼容性说明）

## 十二、时间估算

| 任务 | 预计时间 | 备注 |
|------|----------|------|
| 步骤1: models.py新增字段 | 0.5小时 | 简单修改 |
| 步骤2: geometry.py计算函数 | 2小时 | 包含对齐、旋转逻辑 |
| 步骤3: parsers.py计算outline_coords | 0.5小时 | 简单调用 |
| 步骤4: 创建convert_dxf_format.py | 1小时 | 相对简单 |
| 步骤5: 实现process_dwg_file | 1小时 | 复用PDF处理模式 |
| 步骤6: 测试验证 | 2-3小时 | 准备测试文件、调试 |
| 步骤7: 文档更新 | 0.5小时 | 更新README、architecture |
| **总计** | **7-8小时** | 约1个工作日 |

## 十三、参考文献

- `src/dxf_parser/parsers.py` - 实体解析器
- `src/dxf_parser/models.py` - 数据模型
- `src/dxf_parser/renderer.py` - DXF渲染器
- `src/dxf_parser/geometry.py` - 几何计算（待扩展）
- `src/convert_ocr_format.py` - PDF转换逻辑（参考）
- `src/batch_processor.py` - 批处理协调器
- `data/结构设计说明.json` - 目标格式示例
- `docs/architecture.md` - 系统架构文档
- DXF格式规范（AutoCAD）

## 十四、修订记录

| 版本 | 日期 | 修改内容 | 作者 |
|------|------|----------|------|
| v1.0 | 2026-03-25 | 初始版本，修改coords为四边形 | opencode |
| v1.1 | 2026-03-25 | **设计变更**：新增outline_coords字段，保留coords语义实现向后兼容 | opencode |

---

**文档版本**: v1.1
**更新日期**: 2026-03-25
**作者**: opencode
**状态**: 待实施
