# 文档提取器重构计划

本文档描述了将 BatchProcessor 中的 PDF 和 DWG 处理函数拆解为独立提取器的重构方案。

## 目的/大局

通过创建统一的提取器架构，使文档处理逻辑更加模块化、可扩展，便于后续添加新的文档格式支持。重构后，BatchProcessor 将成为调度器，具体的文档解析逻辑由对应的提取器负责。

## 上下文和方向

### 当前架构

`BatchProcessor` 类（位于 `src/batch_processor.py`）目前承担了以下职责：
- 扫描目录、检测格式
- 分发处理请求
- 执行 PDF OCR 处理
- 执行 DWG 文件处理（暂未实现）
- 构建 FileResult 结果

核心问题：PDF 和 DWG 处理逻辑与 BatchProcessor 紧耦合，难以独立测试和扩展。

### 关键文件

- `src/batch_processor.py` - 批量处理器主类
- `src/models/results.py` - 结果数据模型
- `src/convert_ocr_format.py` - OCR 结果转换工具

## 进度

- [ ] 创建 extractors 目录结构
- [ ] 定义 ExtractionResult 数据类
- [ ] 实现 BaseExtractor 抽象基类
- [ ] 实现 PdfExtractor 提取器
- [ ] 实现 DwgExtractor 提取器
- [ ] 修改 BatchProcessor 使用提取器
- [ ] 更新 src/__init__.py 导出
- [ ] 验证重构后功能正常

## 提取器架构设计

### 目录结构

```
src/extractors/
├── __init__.py
├── base.py          # 基类定义
├── pdf_extractor.py # PDF 提取器
└── dwg_extractor.py # DWG 提取器
```

### 数据类定义

在 `src/extractors/base.py` 中定义 `ExtractionResult`：

```python
from dataclasses import dataclass
from typing import Any


@dataclass
class ExtractionResult:
    """提取结果数据类"""
    page_count: int
    drawing_instructions_count: int
    processing_time: float | None = None
    raw_data: dict[str, Any] | None = None
    converted_data: dict[str, Any] | None = None
```

### 基类定义

在 `src/extractors/base.py` 中定义 `BaseExtractor`：

```python
from abc import ABC, abstractmethod
from typing import Any


class BaseExtractor(ABC):
    """文档提取器基类"""

    def __init__(
        self,
        save_raw: bool = False,
        merge_tables: bool = False,
        relevel_titles: bool = False,
        concatenate_pages: bool = False,
    ):
        self.save_raw = save_raw
        self.merge_tables = merge_tables
        self.relevel_titles = relevel_titles
        self.concatenate_pages = concatenate_pages

    @abstractmethod
    def extract(self, file_path: str, output_dir: str) -> ExtractionResult:
        """
        提取文档内容

        Args:
            file_path: 文档文件路径
            output_dir: 输出目录

        Returns:
            ExtractionResult: 提取结果
        """
        pass

    @property
    @abstractmethod
    def supported_format(self) -> str:
        """支持的文档格式"""
        pass
```

### PdfExtractor 实现

在 `src/extractors/pdf_extractor.py` 中实现 PDF 提取器：

```python
import json
import os
import time
from pathlib import Path
from typing import Any

from paddleocr import PaddleOCRVL

from .base import BaseExtractor, ExtractionResult
from src.logger import get_logger

logger = get_logger(__name__)


class PdfExtractor(BaseExtractor):
    """PDF 文档提取器"""

    def __init__(
        self,
        save_raw: bool = False,
        merge_tables: bool = False,
        relevel_titles: bool = False,
        concatenate_pages: bool = False,
    ):
        super().__init__(save_raw, merge_tables, relevel_titles, concatenate_pages)
        self._pipeline: PaddleOCRVL | None = None

    @property
    def pipeline(self) -> PaddleOCRVL:
        """获取或创建 OCR 管道"""
        if self._pipeline is None:
            self._pipeline = PaddleOCRVL()
        return self._pipeline

    @property
    def supported_format(self) -> str:
        return "pdf"

    def extract(self, file_path: str, output_dir: str) -> ExtractionResult:
        start_time = time.time()
        
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        try:
            from src.convert_ocr_format import convert_parsing_result

            output: list[Any] = self.pipeline.predict(input=file_path)
            pages_res = list(output)

            restructured = self.pipeline.restructure_pages(
                pages_res,
                merge_tables=self.merge_tables,
                relevel_titles=self.relevel_titles,
                concatenate_pages=self.concatenate_pages,
            )

            page_count = 0
            total_drawing_instructions = 0

            for res in restructured:
                try:
                    input_path_val = res.get("input_path", "")
                    stem = Path(input_path_val).stem
                    page_idx = res.get("page_index", -1)

                    if self.save_raw:
                        res.save_to_json(save_path=output_dir)
                        res.save_to_markdown(save_path=output_dir)

                    result_json: dict[str, dict[list]] = res.json
                    parsing_res_list = result_json.get("res", {}).get(
                        "parsing_res_list", []
                    )

                    if not parsing_res_list:
                        logger.warning("页面无识别结果: %s (page %d)", stem, page_idx)
                        continue

                    converted_data = convert_parsing_result(parsing_res_list)

                    converted_path = (
                        Path(output_dir) / f"{stem}_page{page_idx}_converted.json"
                    )
                    with open(converted_path, "w", encoding="utf-8") as f:
                        json.dump(converted_data, f, ensure_ascii=False, indent=4)

                    count = len(converted_data.get("drawing_instructions", {}))
                    total_drawing_instructions += count
                    page_count += 1
                    logger.info("已转换: %s (共 %d 条记录)", converted_path, count)

                except Exception:
                    logger.exception(
                        "处理页面失败: %s (page %d)",
                        locals().get("stem", "unknown"),
                        locals().get("page_idx", -1),
                    )

            processing_time = time.time() - start_time

            return ExtractionResult(
                page_count=page_count,
                drawing_instructions_count=total_drawing_instructions,
                processing_time=processing_time,
            )

        except Exception:
            processing_time = time.time() - start_time
            if os.environ.get("MODE") == "develop":
                raise
            logger.exception("处理 PDF 文件失败: %s", file_path)
            raise
```

### DwgExtractor 实现

在 `src/extractors/dwg_extractor.py` 中实现 DWG 提取器：

```python
from .base import BaseExtractor, ExtractionResult


class DwgExtractor(BaseExtractor):
    """DWG 文档提取器"""

    def __init__(
        self,
        save_raw: bool = False,
        merge_tables: bool = False,
        relevel_titles: bool = False,
        concatenate_pages: bool = False,
    ):
        super().__init__(save_raw, merge_tables, relevel_titles, concatenate_pages)

    @property
    def supported_format(self) -> str:
        return "dwg"

    def extract(self, file_path: str, output_dir: str) -> ExtractionResult:
        # DWG 处理功能尚未实现
        return ExtractionResult(
            page_count=0,
            drawing_instructions_count=0,
        )
```

### 提取器模块导出

在 `src/extractors/__init__.py` 中导出所有提取器：

```python
from .base import BaseExtractor, ExtractionResult
from .pdf_extractor import PdfExtractor
from .dwg_extractor import DwgExtractor

__all__ = [
    "BaseExtractor",
    "ExtractionResult",
    "PdfExtractor",
    "DwgExtractor",
]
```

## BatchProcessor 重构

### 修改后的 BatchProcessor

修改 `src/batch_processor.py`，移除 `process_pdf_file` 和 `process_dwg_file` 方法：

```python
class BatchProcessor:
    def __init__(
        self,
        output_root: str = "./output",
        save_raw: bool = False,
        merge_tables: bool = False,
        relevel_titles: bool = False,
        concatenate_pages: bool = False,
    ):
        self.output_root = output_root
        self.save_raw = save_raw
        self.merge_tables = merge_tables
        self.relevel_titles = relevel_titles
        self.concatenate_pages = concatenate_pages

        self.file_scanner = FileScanner()
        self.format_detector = FormatDetector()
        
        # 初始化提取器
        self.pdf_extractor = PdfExtractor(
            save_raw=save_raw,
            merge_tables=merge_tables,
            relevel_titles=relevel_titles,
            concatenate_pages=concatenate_pages,
        )
        self.dwg_extractor = DwgExtractor(
            save_raw=save_raw,
            merge_tables=merge_tables,
            relevel_titles=relevel_titles,
            concatenate_pages=concatenate_pages,
        )

    def process_single_directory(
        self, directory_path: str, project_name: str | None = None
    ) -> DirectoryResult:
        # ... 现有代码 ...

        for file_path in files:
            try:
                if format_str == "pdf":
                    extraction_result = self.pdf_extractor.extract(
                        file_path, project_dir
                    )
                    file_result = FileResult(
                        input_path=file_path,
                        output_path=project_dir,
                        format=format_str,
                        page_count=extraction_result.page_count,
                        drawing_instructions_count=extraction_result.drawing_instructions_count,
                        status=ProcessingStatus.SUCCESS,
                        processing_time=extraction_result.processing_time,
                    )
                elif format_str == "dwg":
                    extraction_result = self.dwg_extractor.extract(
                        file_path, project_dir
                    )
                    file_result = FileResult(
                        input_path=file_path,
                        output_path=project_dir,
                        format=format_str,
                        page_count=extraction_result.page_count,
                        drawing_instructions_count=extraction_result.drawing_instructions_count,
                        status=ProcessingStatus.SKIPPED,
                        error_message="DWG 文件处理功能尚未实现",
                    )
                else:
                    file_result = FileResult(
                        input_path=file_path,
                        output_path="",
                        format=format_str,
                        page_count=0,
                        drawing_instructions_count=0,
                        status=ProcessingStatus.SKIPPED,
                        error_message="不支持的文件格式",
                    )

                # ... 现有代码 ...
```

### 更新 src/__init__.py

在 `src/__init__.py` 中添加提取器导出：

```python
from .extractors import PdfExtractor, DwgExtractor, BaseExtractor, ExtractionResult
```

## 具体步骤

### 步骤 1: 创建 extractors 目录

```bash
mkdir -p src/extractors
```

### 步骤 2: 创建 src/extractors/__init__.py

```python
from .base import BaseExtractor, ExtractionResult
from .pdf_extractor import PdfExtractor
from .dwg_extractor import DwgExtractor

__all__ = [
    "BaseExtractor",
    "ExtractionResult",
    "PdfExtractor",
    "DwgExtractor",
]
```

### 步骤 3: 创建 src/extractors/base.py

定义 ExtractionResult 数据类和 BaseExtractor 抽象基类。

### 步骤 4: 创建 src/extractors/pdf_extractor.py

实现 PdfExtractor 类，迁移 process_pdf_file 的核心逻辑。

### 步骤 5: 创建 src/extractors/dwg_extractor.py

实现 DwgExtractor 类，迁移 process_dwg_file 的核心逻辑。

### 步骤 6: 修改 src/batch_processor.py

- 移除 process_pdf_file 方法
- 移除 process_dwg_file 方法
- 在 __init__ 中实例化提取器
- 修改 process_single_directory 方法中的分发逻辑

### 步骤 7: 更新 src/__init__.py

添加提取器导出语句。

### 步骤 8: 运行测试验证

运行现有测试或手动测试，确保功能正常。

## 验证和验收

1. 运行现有功能测试，确保 PDF 处理结果与重构前一致
2. 导入测试：确保 `from src.extractors import PdfExtractor, DwgExtractor` 正常工作
3. 检查日志输出，确保提取器正常工作

## 决策日志

- Decision: 提取器返回 ExtractionResult 而不是直接返回 FileResult
  Rationale: 遵循单一职责原则，提取器负责数据提取，BatchProcessor 负责结果组装
  Date/Author: 2025-03-25

- Decision: 使用 extractors/ 目录存放提取器
  Rationale: 模块化组织，便于后续扩展新格式支持
  Date/Author: 2025-03-25