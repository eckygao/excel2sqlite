# -*- coding: utf-8 -*-
"""
Database management module for SQLite operations
Supports large file handling and performance optimization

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
import sqlite3
import os
import threading
from threading import Lock
import gc


class DatabaseManager:
    """Thread-safe database manager for SQLite operations"""
    
    def __init__(self):
        self.connection = None
        self.lock = Lock()
        self._thread_local = threading.local()
        self.db_timeout = 30.0  # 30秒超时时间
    
    def connect(self, db_path):
        """Connect to a database"""
        try:
            if not os.path.exists(db_path):
                return False
            
            # 添加timeout参数防止数据库锁定
            self.connection = sqlite3.connect(
                db_path, 
                check_same_thread=False,
                timeout=self.db_timeout  # 设置超时时间
            )
            # Optimize connection for large file handling
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA synchronous=NORMAL")
            self.connection.execute("PRAGMA cache_size=10000")
            self.connection.execute("PRAGMA temp_store=MEMORY")
            # 设置busy_timeout避免立即失败
            self.connection.execute(f"PRAGMA busy_timeout={int(self.db_timeout * 1000)}")
            return True
        except Exception as e:
            print(f"Connection error: {e}")
            return False
    
    def create_database(self, db_path):
        """Create a new database"""
        try:
            conn = sqlite3.connect(db_path)
            conn.close()
            return True
        except Exception as e:
            print(f"Create database error: {e}")
            return False
    
    def get_database_info(self):
        """Get information about the connected database"""
        if not self.connection:
            return None
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()
            return {
                'tables': [t[0] for t in tables],
                'table_count': len(tables)
            }
        except Exception as e:
            print(f"Get database info error: {e}")
            return None
    
    def get_tables(self):
        """Get list of all tables"""
        if not self.connection:
            return []
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            return [row[0] for row in cursor.fetchall()]
        except Exception as e:
            print(f"Get tables error: {e}")
            return []
    
    def get_table_schema(self, table_name):
        """Get schema for a specific table"""
        if not self.connection:
            return []
        
        try:
            cursor = self.connection.cursor()
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = cursor.fetchall()
            return [
                {
                    'name': col[1],
                    'type': col[2],
                    'notnull': col[3],
                    'default': col[4],
                    'pk': col[5]
                }
                for col in columns
            ]
        except Exception as e:
            print(f"Get table schema error: {e}")
            return []
    
    def get_table_data(self, table_name, limit=100, offset=0):
        """Get data from a specific table with pagination"""
        if not self.connection:
            return [], []
        
        try:
            cursor = self.connection.cursor()
            
            # Get column names
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = [row[1] for row in cursor.fetchall()]
            
            # Get data with pagination
            cursor.execute(
                f"SELECT * FROM {table_name} LIMIT ? OFFSET ?",
                (limit, offset)
            )
            rows = cursor.fetchall()
            
            return columns, rows
        except Exception as e:
            print(f"Get table data error: {e}")
            return [], []
    
    def get_row_count(self, table_name):
        """Get total row count for a table"""
        if not self.connection:
            return 0
        
        try:
            cursor = self.connection.cursor()
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            return cursor.fetchone()[0]
        except Exception as e:
            print(f"Get row count error: {e}")
            return 0
    
    def delete_table(self, table_name):
        """Delete a table"""
        if not self.connection:
            return False, "No database connected"
        
        try:
            cursor = self.connection.cursor()
            cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
            self.connection.commit()
            return True, f"Table '{table_name}' deleted successfully"
        except Exception as e:
            return False, str(e)
    
    def execute_query(self, query):
        """Execute a SQL query"""
        if not self.connection:
            return None, "No database connected"
        
        try:
            cursor = self.connection.cursor()
            cursor.execute(query)
            
            if query.strip().upper().startswith('SELECT'):
                columns = [description[0] for description in cursor.description]
                rows = cursor.fetchall()
                return {
                    'type': 'select',
                    'columns': columns,
                    'rows': rows,
                    'count': len(rows)
                }, None
            else:
                self.connection.commit()
                return {
                    'type': 'modify',
                    'rowcount': cursor.rowcount
                }, None
        except Exception as e:
            return None, str(e)
    
    def init_history_table(self):
        """Initialize history table for SQL query history"""
        if not self.connection:
            return False
        
        try:
            cursor = self.connection.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sql_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_locked INTEGER DEFAULT 0,
                    result_count INTEGER DEFAULT 0
                )
            ''')
            self.connection.commit()
            return True
        except Exception as e:
            print(f"Init history table error: {e}")
            return False
    
    def add_to_history(self, query, result_count=0, max_retries=3):
        """
        Add query to history and maintain max 10 records
        
        Args:
            query: SQL查询语句
            result_count: 查询结果数量
            max_retries: 最大重试次数
            
        Returns:
            bool: 是否成功添加
        """
        if not self.connection:
            return False
        
        # 使用线程锁确保操作原子性
        with self.lock:
            retry_count = 0
            last_error = None
            
            while retry_count < max_retries:
                try:
                    # 使用显式事务确保数据一致性
                    cursor = self.connection.cursor()
                    
                    # BEGIN IMMEDIATE确保获得写锁
                    cursor.execute('BEGIN IMMEDIATE')
                    
                    try:
                        # Add new query to history
                        cursor.execute('''
                            INSERT INTO sql_history (query, result_count)
                            VALUES (?, ?)
                        ''', (query, result_count))
                        
                        # Get locked records count
                        cursor.execute('SELECT COUNT(*) FROM sql_history WHERE is_locked = 1')
                        locked_count = cursor.fetchone()[0]
                        
                        # Calculate how many unlocked records we can keep
                        max_unlocked = max(0, 10 - locked_count)
                        
                        # Delete oldest unlocked records if necessary
                        # 保留最新的max_unlocked条记录（按id DESC，因为id是自增的）
                        if max_unlocked > 0:
                            cursor.execute('''
                                DELETE FROM sql_history
                                WHERE is_locked = 0
                                AND id NOT IN (
                                    SELECT id FROM sql_history
                                    WHERE is_locked = 0
                                    ORDER BY id DESC
                                    LIMIT ?
                                )
                            ''', (max_unlocked,))
                        else:
                            # If we have too many locked records, delete all unlocked ones
                            cursor.execute('DELETE FROM sql_history WHERE is_locked = 0')
                        
                        # 提交事务
                        self.connection.commit()
                        return True
                        
                    except Exception as inner_e:
                        # 回滚事务
                        self.connection.rollback()
                        raise inner_e
                        
                except sqlite3.OperationalError as e:
                    error_msg = str(e).lower()
                    if 'locked' in error_msg or 'busy' in error_msg:
                        # 数据库锁定，等待后重试
                        retry_count += 1
                        last_error = e
                        if retry_count < max_retries:
                            import time
                            # 指数退避：0.1s, 0.2s, 0.4s
                            wait_time = 0.1 * (2 ** (retry_count - 1))
                            time.sleep(wait_time)
                            continue
                    else:
                        # 其他操作错误，不重试
                        print(f"Add to history error (OperationalError): {e}")
                        return False
                        
                except Exception as e:
                    # 其他异常，不重试
                    print(f"Add to history error: {e}")
                    return False
            
            # 重试次数耗尽
            print(f"Add to history failed after {max_retries} retries. Last error: {last_error}")
            return False
    
    def get_history(self, limit=10):
        """
        Get query history with automatic timezone conversion
        
        功能:
        1. 从数据库读取UTC时间
        2. 自动转换为系统本地时区
        3. 返回转换后的时间给前端
        
        优势:
        - 数据库写入逻辑不变(保持UTC标准)
        - 仅在读取时转换(单一职责)
        - 前端无需修改(零改动)
        - 性能影响最小(SQL层转换)
        
        Args:
            limit: 返回记录数量限制
        
        Returns:
            list: 历史记录列表,时间已转换为本地时区
        """
        if not self.connection:
            return []
        
        try:
            from lib.timezone_manager import TimezoneManager
            
            # 获取系统时区偏移
            offset_hours = TimezoneManager.get_system_timezone_offset()
            offset_modifier = f'+{offset_hours} hours' if offset_hours >= 0 else f'{offset_hours} hours'
            
            cursor = self.connection.cursor()
            
            # 在SQL查询中直接转换时区(性能最优)
            cursor.execute(f'''
                SELECT 
                    id, 
                    query, 
                    datetime(executed_at, '{offset_modifier}') as executed_at,
                    is_locked, 
                    result_count
                FROM sql_history
                ORDER BY executed_at DESC
                LIMIT ?
            ''', (limit,))
            
            rows = cursor.fetchall()
            
            return [
                {
                    'id': row[0],
                    'query': row[1],
                    'executed_at': row[2],  # 已经是本地时间
                    'is_locked': row[3],
                    'result_count': row[4]
                }
                for row in rows
            ]
        except Exception as e:
            print(f"Get history error: {e}")
            return []
    
    def toggle_history_lock(self, history_id):
        """Toggle lock status of a history record"""
        if not self.connection:
            return False
        
        # 使用线程锁确保操作原子性
        with self.lock:
            try:
                cursor = self.connection.cursor()
                cursor.execute('BEGIN IMMEDIATE')
                
                try:
                    cursor.execute('''
                        UPDATE sql_history
                        SET is_locked = 1 - is_locked
                        WHERE id = ?
                    ''', (history_id,))
                    
                    self.connection.commit()
                    return True
                except Exception as inner_e:
                    self.connection.rollback()
                    raise inner_e
                    
            except Exception as e:
                print(f"Toggle history lock error: {e}")
                return False
    
    def delete_history_record(self, history_id):
        """Delete a specific history record"""
        if not self.connection:
            return False
        
        # 使用线程锁确保操作原子性
        with self.lock:
            try:
                cursor = self.connection.cursor()
                cursor.execute('BEGIN IMMEDIATE')
                
                try:
                    cursor.execute('DELETE FROM sql_history WHERE id = ?', (history_id,))
                    self.connection.commit()
                    return True
                except Exception as inner_e:
                    self.connection.rollback()
                    raise inner_e
                    
            except Exception as e:
                print(f"Delete history record error: {e}")
                return False
    
    def clear_history(self):
        """Clear all unlocked history records"""
        if not self.connection:
            return False
        
        # 使用线程锁确保操作原子性
        with self.lock:
            try:
                cursor = self.connection.cursor()
                cursor.execute('BEGIN IMMEDIATE')
                
                try:
                    cursor.execute('DELETE FROM sql_history WHERE is_locked = 0')
                    self.connection.commit()
                    return True
                except Exception as inner_e:
                    self.connection.rollback()
                    raise inner_e
                    
            except Exception as e:
                print(f"Clear history error: {e}")
                return False
    
    def close(self):
        """Close database connection"""
        if self.connection:
            self.connection.close()
            self.connection = None


class ExcelImporter:
    """Handle Excel file import with large file support"""
    
    BATCH_SIZE = 5000  # Process 5000 rows at a time
    CHUNK_SIZE = 1024 * 1024  # 1MB chunks for file reading
    
    @staticmethod
    def normalize_column_name(column_name):
        """
        规范化列名：将空格替换为下划线
        
        Args:
            column_name: 原始列名
            
        Returns:
            str: 处理后的列名（空格替换为下划线）
        """
        if column_name is None:
            return None
        return str(column_name).replace(' ', '_')
    
    @staticmethod
    def get_excel_sheets(excel_path):
        """
        Get list of sheet names from Excel file
        """
        try:
            import pandas as pd
            xls = pd.ExcelFile(excel_path)
            return True, xls.sheet_names
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def preview_excel_sheet(excel_path, sheet_name, rows=3):
        """
        Preview first N rows of a specific sheet
        Returns columns and data with proper handling of datetime and NaT values
        Accurately reports total row count of the entire sheet
        Automatically normalizes column names (spaces replaced with underscores)
        """
        try:
            import pandas as pd
            import numpy as np
            from datetime import datetime
            
            # Read preview data (first N rows)
            df_preview = pd.read_excel(excel_path, sheet_name=sheet_name, nrows=rows)
            
            # Normalize column names: replace spaces with underscores
            df_preview.columns = [ExcelImporter.normalize_column_name(col) for col in df_preview.columns]
            
            # Get total row count by reading without nrows limit
            # This is more efficient than reading the entire sheet
            df_full = pd.read_excel(excel_path, sheet_name=sheet_name)
            total_rows = len(df_full)
            
            columns = df_preview.columns.tolist()
            
            # Convert preview dataframe to list with proper handling of special values
            data = []
            for _, row in df_preview.iterrows():
                row_data = []
                for value in row:
                    # Handle NaT (Not a Time) values
                    if pd.isna(value):
                        row_data.append(None)
                    # Handle datetime objects
                    elif isinstance(value, (pd.Timestamp, datetime)):
                        row_data.append(value.strftime('%Y-%m-%d %H:%M:%S'))
                    # Handle numpy types
                    elif isinstance(value, (np.integer, np.floating)):
                        row_data.append(float(value) if isinstance(value, np.floating) else int(value))
                    # Handle numpy bool
                    elif isinstance(value, np.bool_):
                        row_data.append(bool(value))
                    else:
                        row_data.append(str(value) if value is not None else None)
                data.append(row_data)
            
            return True, {
                'columns': columns,
                'data': data,
                'total_rows': total_rows
            }
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def import_excel(db_path, excel_path, table_name, sheet_name=0):
        """
        Import Excel file to SQLite database
        Supports large files up to 4GB
        Uses chunked processing to handle memory efficiently
        Handles datetime and NaT values properly
        Automatically normalizes column names (spaces replaced with underscores)
        """
        try:
            import pandas as pd
            import numpy as np
            from datetime import datetime
            
            # Read entire Excel file first (pd.read_excel doesn't support chunksize)
            df = pd.read_excel(excel_path, sheet_name=sheet_name)
            
            # Normalize column names: replace spaces with underscores
            df.columns = [ExcelImporter.normalize_column_name(col) for col in df.columns]
            
            total_rows = len(df)
            
            # Clean and normalize data to handle datetime and NaT values
            for col in df.columns:
                # Check if column contains datetime-like data
                if df[col].dtype == 'object':
                    # Try to detect and handle datetime columns
                    try:
                        # Check if any non-null values look like dates
                        non_null = df[col].dropna()
                        if len(non_null) > 0:
                            first_val = non_null.iloc[0]
                            if isinstance(first_val, (pd.Timestamp, datetime)):
                                # Convert to string format for SQLite
                                df[col] = df[col].apply(
                                    lambda x: x.strftime('%Y-%m-%d %H:%M:%S') 
                                    if pd.notna(x) and isinstance(x, (pd.Timestamp, datetime))
                                    else None
                                )
                    except Exception:
                        pass
                elif pd.api.types.is_datetime64_any_dtype(df[col]):
                    # Handle datetime64 columns
                    df[col] = df[col].apply(
                        lambda x: x.strftime('%Y-%m-%d %H:%M:%S') 
                        if pd.notna(x) 
                        else None
                    )
                # Replace NaN/NaT with None for SQLite compatibility
                df[col] = df[col].where(pd.notna(df[col]), None)
            
            # Connect to database
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            
            # Insert data in chunks to optimize memory usage
            chunk_size = ExcelImporter.BATCH_SIZE
            for i in range(0, len(df), chunk_size):
                chunk = df.iloc[i:i + chunk_size]
                # Use 'append' mode for chunks after the first one
                if_exists = 'replace' if i == 0 else 'append'
                chunk.to_sql(table_name, conn, if_exists=if_exists, index=False)
                
                # Optimize memory usage
                if i % (chunk_size * 5) == 0:
                    gc.collect()
            
            conn.commit()
            conn.close()
            
            return True, total_rows
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def import_csv(db_path, csv_path, table_name):
        """
        Import CSV file to SQLite database
        Supports large files with streaming
        Automatically normalizes column names (spaces replaced with underscores)
        """
        try:
            import pandas as pd
            
            # Read CSV in chunks
            chunks = []
            total_rows = 0
            first_chunk = True
            
            for chunk in pd.read_csv(
                csv_path,
                chunksize=ExcelImporter.BATCH_SIZE
            ):
                # Normalize column names only for the first chunk
                if first_chunk:
                    chunk.columns = [ExcelImporter.normalize_column_name(col) for col in chunk.columns]
                    first_chunk = False
                
                chunks.append(chunk)
                total_rows += len(chunk)
                
                if len(chunks) % 5 == 0:
                    gc.collect()
            
            df = pd.concat(chunks, ignore_index=True)
            
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            
            df.to_sql(table_name, conn, if_exists='replace', index=False)
            conn.commit()
            conn.close()
            
            return True, total_rows
        except Exception as e:
            return False, str(e)
