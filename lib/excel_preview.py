# -*- coding: utf-8 -*-
"""
高效Excel预览模块 - 快速获取Excel文件统计信息
采用直接读取方式，无需完整解析文件

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""
import pandas as pd
import openpyxl
from openpyxl.utils import get_column_letter
import time
from datetime import datetime
import numpy as np
import os
import sqlite3
import gc


class ExcelPreviewOptimizer:
    """高效Excel预览优化器"""
    
    @staticmethod
    def get_excel_metadata(excel_path):
        """
        快速获取Excel文件元数据（行数、列数）
        直接读取Excel结构，无需解析数据内容
        
        Args:
            excel_path: Excel文件路径
            
        Returns:
            tuple: (success, metadata_dict)
            metadata_dict包含: {
                'total_rows': 总行数,
                'total_columns': 总列数,
                'sheet_names': Sheet列表,
                'sheet_metadata': {sheet_name: {'rows': int, 'columns': int}}
            }
        """
        try:
            start_time = time.time()
            
            # 使用openpyxl快速读取元数据（不加载数据）
            wb = openpyxl.load_workbook(excel_path, data_only=False, read_only=True)
            
            sheet_metadata = {}
            sheet_names = wb.sheetnames
            
            for sheet_name in sheet_names:
                ws = wb[sheet_name]
                # 获取最大行数和列数
                max_row = ws.max_row
                max_col = ws.max_column
                
                sheet_metadata[sheet_name] = {
                    'rows': max_row,
                    'columns': max_col
                }
            
            wb.close()
            
            elapsed = time.time() - start_time
            
            return True, {
                'total_rows': sheet_metadata[sheet_names[0]]['rows'] if sheet_names else 0,
                'total_columns': sheet_metadata[sheet_names[0]]['columns'] if sheet_names else 0,
                'sheet_names': sheet_names,
                'sheet_metadata': sheet_metadata,
                'elapsed_time': elapsed
            }
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def preview_excel_sheet_fast(excel_path, sheet_name, rows=3):
        """
        快速预览Excel Sheet的前N行
        采用分离策略：先获取元数据,再读取样本数据
        自动规范化列名（空格替换为下划线）
        
        Args:
            excel_path: Excel文件路径
            sheet_name: Sheet名称
            rows: 预览行数（默认3行）
            
        Returns:
            tuple: (success, preview_data)
            preview_data包含: {
                'columns': 列名列表,
                'data': 前N行数据,
                'total_rows': 总行数,
                'total_columns': 总列数,
                'elapsed_time': 执行时间(秒)
            }
        """
        try:
            start_time = time.time()
            
            # 步骤1: 快速获取元数据（行数、列数）
            success, metadata = ExcelPreviewOptimizer.get_excel_metadata(excel_path)
            if not success:
                return False, metadata
            
            sheet_info = metadata['sheet_metadata'].get(sheet_name)
            if not sheet_info:
                return False, f"Sheet '{sheet_name}' not found"
            
            total_rows = sheet_info['rows']
            total_columns = sheet_info['columns']
            
            # 步骤2: 只读取前N行数据（高效）
            df_preview = pd.read_excel(
                excel_path,
                sheet_name=sheet_name,
                nrows=rows,
                dtype=str  # 读取为字符串，避免类型转换开销
            )
            
            # 规范化列名：将空格替换为下划线
            df_preview.columns = [str(col).replace(' ', '_') for col in df_preview.columns]
            
            columns = df_preview.columns.tolist()
            
            # 步骤3: 数据格式化
            data = []
            for _, row in df_preview.iterrows():
                row_data = []
                for value in row:
                    # 处理空值
                    if pd.isna(value) or value == 'nan' or value == 'None':
                        row_data.append(None)
                    else:
                        row_data.append(str(value).strip())
                data.append(row_data)
            
            elapsed = time.time() - start_time
            
            return True, {
                'columns': columns,
                'data': data,
                'total_rows': total_rows,
                'total_columns': total_columns,
                'elapsed_time': elapsed
            }
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def get_excel_sheets(excel_path):
        """
        获取Excel文件的所有Sheet名称
        
        Args:
            excel_path: Excel文件路径
            
        Returns:
            tuple: (success, sheet_names_list)
        """
        try:
            xls = pd.ExcelFile(excel_path)
            return True, xls.sheet_names
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def validate_preview_performance(excel_path, sheet_name, max_time=1.0):
        """
        验证预览性能是否满足要求（< 1秒）
        
        Args:
            excel_path: Excel文件路径
            sheet_name: Sheet名称
            max_time: 最大允许时间（秒）
            
        Returns:
            tuple: (is_fast, elapsed_time, message)
        """
        success, preview_data = ExcelPreviewOptimizer.preview_excel_sheet_fast(
            excel_path, sheet_name, rows=3
        )
        
        if not success:
            return False, 0, f"Preview failed: {preview_data}"
        
        elapsed = preview_data['elapsed_time']
        is_fast = elapsed < max_time
        
        message = f"Preview completed in {elapsed:.3f}s"
        if not is_fast:
            message += f" (exceeds {max_time}s limit)"
        
        return is_fast, elapsed, message


class ExcelCacheManager:
    """Excel缓存管理器 - 管理上传文件缓存"""
    
    @staticmethod
    def get_cache_key(filename):
        """生成缓存键"""
        return f"excel_cache_{filename}"
    
    @staticmethod
    def mark_for_reuse(cache_path, file_hash):
        """
        标记文件可复用
        
        Args:
            cache_path: 缓存文件路径
            file_hash: 文件哈希值（用于验证完整性）
            
        Returns:
            bool: 是否成功标记
        """
        try:
            # 创建元数据文件
            metadata_path = f"{cache_path}.meta"
            with open(metadata_path, 'w') as f:
                f.write(f"hash={file_hash}\n")
                f.write(f"created_at={datetime.now().isoformat()}\n")
                f.write(f"reusable=true\n")
            return True
        except Exception as e:
            print(f"Failed to mark cache for reuse: {e}")
            return False
    
    @staticmethod
    def is_cache_valid(cache_path, file_hash):
        """
        检查缓存是否有效
        
        Args:
            cache_path: 缓存文件路径
            file_hash: 文件哈希值
            
        Returns:
            bool: 缓存是否有效
        """
        try:
            metadata_path = f"{cache_path}.meta"
            if not os.path.exists(metadata_path):
                return False
            
            with open(metadata_path, 'r') as f:
                content = f.read()
                if f"hash={file_hash}" in content and "reusable=true" in content:
                    return True
            return False
        except Exception:
            return False


class ExcelImporterOptimized:
    """优化的Excel导入器 - 支持缓存复用"""
    
    BATCH_SIZE = 5000
    
    @staticmethod
    def import_excel_with_cache(db_path, excel_path, table_name, sheet_name=0):
        """
        导入Excel文件，支持缓存复用
        自动规范化列名（空格替换为下划线）
        
        Args:
            db_path: 数据库路径
            excel_path: Excel文件路径（可以是缓存文件）
            table_name: 表名
            sheet_name: Sheet名称或索引
            
        Returns:
            tuple: (success, rows_imported or error_message)
        """
        try:
            import sqlite3
            import gc
            
            # 读取Excel文件
            df = pd.read_excel(excel_path, sheet_name=sheet_name)
            
            # 规范化列名：将空格替换为下划线
            df.columns = [str(col).replace(' ', '_') for col in df.columns]
            
            total_rows = len(df)
            
            # 数据清理和规范化
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].apply(
                        lambda x: x.strftime('%Y-%m-%d %H:%M:%S') 
                        if pd.notna(x) 
                        else None
                    )
                # 替换NaN/NaT为None
                df[col] = df[col].where(pd.notna(df[col]), None)
            
            # 连接数据库
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            
            # 分块插入
            chunk_size = ExcelImporterOptimized.BATCH_SIZE
            for i in range(0, len(df), chunk_size):
                chunk = df.iloc[i:i + chunk_size]
                if_exists = 'replace' if i == 0 else 'append'
                chunk.to_sql(table_name, conn, if_exists=if_exists, index=False)
                
                if i % (chunk_size * 5) == 0:
                    gc.collect()
            
            conn.commit()
            conn.close()
            
            return True, total_rows
        except Exception as e:
            return False, str(e)
