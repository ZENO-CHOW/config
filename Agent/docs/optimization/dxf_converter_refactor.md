# DXF 转换器重构方案

## 1. 背景与目标

### 1.1 现状问题

当前项目中存在两套并行的数据转换模式：

| 转换器 | 输入类型 | 实现方式 | 位置 |
|--------|----------|----------|------|
| `OcrConverter` | `list[dict]` | 类（实现 `BaseConverter`） | `converters/ocr_converter.py` |
| `DxfConverter` | `ParsedResult` | 独立函数 | `convert_dxf_format.py` |

**具体问题：**

1. **接口不一致**：`DwgExtractor` 直接调用 `convert_dxf_to_drawing_instructions()` 函数，而 `PdfExtractor` 通过 `self._converter.convert()` 调用转换器
2. **代码重复**：`OcrConverter._clean_text()` 和 `convert_dxf_format.clean_text()` 实现完全相同
3. **扩展性差**：新增文档格式解析时需同时修改 extractor 和独立转换函数
4. **测试困难**：独立函数难以 mock，单元测试覆盖困难

### 1.2 重构目标

1. 建立统一的转换器接口模式
2. 消除重复代码
3. 简化 `DwgExtractor` 依赖关系
4. 便于后续扩展（如新增 `ExcelConverter`、`WordConverter`）

---

## 2. 目标架构

### 2.1 转换器类图

```
BaseConverter (ABC)
    ├── OcrConverter      # 已存在
    └── DxfConverter     # 新增
```

### 2.2 数据流对比

**重构前：**
```
DwgExtractor.extract()
    ├── DxfParser.parse() → ParsedResult
    └── convert_dxf_to_drawing_instructions(ParsedResult) → dict  # 独立函数
```

**重构后：**
```
DwgExtractor.extract()
    ├── DxfParser.parse() → ParsedResult
    └── self._converter.convert(ParsedResult) → dict  # 通过转换器
```

### 2.3 统一接口设计

```python
class BaseConverter(ABC):
    @abstractmethod
    def convert(self, parsing_res_list: list[dict]) -> dict[str, list]:
        """将解析结果转换为目标格式"""
        pass
```

**关键设计决策：**
- 统一使用 `list[dict]` 作为输入，而非 `ParsedResult` 对象
- 优点：extractor 无需感知具体的解析结果类型
- 缺点：converter 内部需自行解析 `ParsedResult.to_dict()` 的结构

---

## 3. 详细设计方案

### 3.1 新增 `DxfConverter` 类

**文件：** `src/converters/dxf_converter.py`

```python
"""DXF 转换器实现"""

from typing import Any

from .base import BaseConverter


class DxfConverter(BaseConverter):
    """DXF/DWG 解析结果转换器（无状态）"""

    def convert(self, parsing_res_list: list[dict]) -> dict[str, list]:
        """将 DXF 解析结果（dict 格式）转换为绘图指令格式

        Args:
            parsing_res_list: DXF 解析结果的 dict 列表格式，
                              每个 dict 应包含 textboxes 键

        Returns:
            目标格式字典，包含 drawing_instructions 键
        """
        drawing_instructions: list[dict[str, Any]] = []

        for idx, block in enumerate(parsing_res_list):
            textboxes: list[dict] = block.get("textboxes", [])

            for textbox in textboxes:
                text: str = textbox.get("text", "")
                text = self.clean_text(text)
                if not text:
                    continue

                outline_coords: list[list[float]] = textbox.get("outline_coords", [])
                if not outline_coords or len(outline_coords) != 4:
                    continue

                drawing_instructions.append({
                    "id": idx,
                    "text": text,
                    "coords": outline_coords,
                })

        return {"drawing_instructions": drawing_instructions}
```

### 3.2 更新 `DwgExtractor`

**修改点：**

1. **移除直接函数调用：**
   ```python
   # 旧代码
   from ..convert_dxf_format import convert_dxf_to_drawing_instructions
   drawing_data = convert_dxf_to_drawing_instructions(parsed_result)
   ```

2. **改用转换器：**
   ```python
   # 新代码
   from ..converters import DxfConverter
   # 在 __init__ 中传入 converter，或直接使用
   converter = DxfConverter()
   # 将 ParsedResult 转为 dict 格式后传入
   parsed_dict = parsed_result.to_dict()
   drawing_data = converter.convert([parsed_dict])
   ```

3. **修改后的 `DwgExtractor.__init__` 签名：**
   ```python
   def __init__(
       self,
       layer_filter: list[str] | None = None,
       converter: BaseConverter | None = None,
   ) -> None:
       super().__init__(converter or DxfConverter())
       self._layer_filter = layer_filter
       self._doc: Any = None
   ```

### 3.3 统一文本清理逻辑

将 `clean_text()` 提取为 `BaseConverter` 的静态方法，消除重复代码。

**实现位置：** `src/converters/base.py`

```python
class BaseConverter(ABC):
    @abstractmethod
    def convert(self, parsing_res_list: list[dict]) -> dict[str, list]:
        pass

    @staticmethod
    def clean_text(text: str) -> str:
        """清理文本内容"""
        import re
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"\$[^$]+\$", "", text)
        text = " ".join(text.split())
        return text.strip()
```

**设计决策：**
- 放在基类中，所有转换器可直接通过 `self.clean_text()` 调用
- 减少维护成本，逻辑变更时只需修改一处

### 3.4 更新 `__init__.py` 导出

```python
"""转换器模块"""

from .base import BaseConverter
from .ocr_converter import OcrConverter
from .dxf_converter import DxfConverter

__all__ = [
    "BaseConverter",
    "OcrConverter",
    "DxfConverter",
]
```

---

## 4. 实施步骤

### 步骤 1：在 `BaseConverter` 添加 `clean_text` 静态方法

1. 修改 `src/converters/base.py`
2. 添加 `clean_text` 静态方法实现

### 步骤 2：创建 `DxfConverter` 类

1. 新建文件 `src/converters/dxf_converter.py`
2. 实现 `BaseConverter` 接口
3. 使用 `self.clean_text()` 调用基类方法

### 步骤 3：更新 `OcrConverter`

1. 修改 `src/converters/ocr_converter.py`
2. 移除私有 `_clean_text` 方法
3. 改用 `self.clean_text()` 调用基类方法

### 步骤 4：更新 `DwgExtractor`

1. 修改 `__init__` 签名，支持注入 converter
2. 修改 `extract` 方法，通过 `self._converter.convert()` 转换数据
3. 移除对 `convert_dxf_format.py` 的直接依赖

### 步骤 5：更新 `__init__.py` 导出

添加 `DxfConverter` 到导出列表

### 步骤 6：废弃旧代码

1. 标记 `convert_dxf_format.py` 为 deprecated（添加 docstring 警告）
2. 保留其实现，确保向后兼容

---

## 5. 风险评估

| 风险 | 等级 | 缓解措施 |
|------|------|----------|
| `DwgExtractor` 行为变更 | 中 | 确保向后兼容，converter 可选注入 |
| `ParsedResult.to_dict()` 结构变更 | 低 | 已有类型注解，测试覆盖 |
| 现有功能回归 | 中 | 运行完整测试套件 |

---

## 6. 文件变更清单

| 操作 | 文件路径 |
|------|----------|
| 新增 | `src/converters/dxf_converter.py` |
| 修改 | `src/converters/base.py`（新增 `clean_text` 静态方法） |
| 修改 | `src/converters/__init__.py` |
| 修改 | `src/converters/ocr_converter.py` |
| 修改 | `src/extractors/dwg_extractor.py` |
| 修改 | `src/convert_dxf_format.py`（添加 deprecated 标记） |

---

## 7. 后续扩展

如需支持新的文档格式（如 Excel、Word），只需：

1. 在 `converters/` 下新增 `{format}_converter.py`
2. 实现 `BaseConverter` 接口
3. 在对应的 extractor 中注入即可

示例：
```
converters/
    ├── __init__.py
    ├── base.py
    ├── ocr_converter.py
    ├── dxf_converter.py
    ├── excel_converter.py   # 未来扩展
    └── word_converter.py    # 未来扩展
```
