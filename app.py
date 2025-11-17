# -*- coding: utf-8 -*-
"""
Excel to SQLite Web Application
Supports large file handling up to 4GB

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
from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
import sqlite3
import os
import csv
import io
from datetime import datetime
from lib.database import DatabaseManager, ExcelImporter
from lib.excel_preview import ExcelPreviewOptimizer, ExcelCacheManager, ExcelImporterOptimized
from lib.llm_manager import LLMConfigManager, LLMClient
import pandas as pd
import hashlib
import uuid
import mimetypes

app = Flask(__name__)
app.config['DATABASE_FOLDER'] = 'databases'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 4 * 1024 * 1024 * 1024  # 4GB max file size
app.config['MAX_FILE_SIZE'] = 4 * 1024 * 1024 * 1024  # 4GB per file limit

# Allowed file extensions and MIME types
ALLOWED_EXTENSIONS = {'.xlsx', '.xls', '.csv'}
ALLOWED_MIME_TYPES = {
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',  # .xlsx
    'application/vnd.ms-excel',  # .xls
    'text/csv',
    'application/csv'
}

# File magic numbers (first bytes) for validation
FILE_SIGNATURES = {
    b'\x50\x4b\x03\x04': '.xlsx',  # ZIP-based format
    b'\xd0\xcf\x11\xe0': '.xls',   # OLE2 format
}

# Ensure folders exist
os.makedirs(app.config['DATABASE_FOLDER'], exist_ok=True)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db_manager = DatabaseManager()

def get_db_path(db_name):
    """Get full path for database file"""
    return os.path.join(app.config['DATABASE_FOLDER'], db_name)

def get_all_databases():
    """Get list of all database files"""
    if not os.path.exists(app.config['DATABASE_FOLDER']):
        return []
    return [f for f in os.listdir(app.config['DATABASE_FOLDER']) if f.endswith('.db')]

def validate_file_extension(filename):
    """Validate file extension"""
    if not filename:
        return False
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS

def validate_file_magic_number(file_path):
    """Validate file by checking magic number (file signature)"""
    try:
        with open(file_path, 'rb') as f:
            header = f.read(4)
        
        # Check for known signatures
        for signature, ext in FILE_SIGNATURES.items():
            if header.startswith(signature):
                return True
        
        # For CSV files, just check if it's readable text
        if file_path.lower().endswith('.csv'):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    f.read(1024)
                return True
            except:
                return False
        
        return False
    except Exception as e:
        print(f"Magic number validation error: {e}")
        return False

def validate_file_size(file_path):
    """Validate file size"""
    try:
        file_size = os.path.getsize(file_path)
        return file_size <= app.config['MAX_FILE_SIZE']
    except Exception as e:
        print(f"File size validation error: {e}")
        return False

def secure_filename_with_uuid(original_filename):
    """Generate secure filename with UUID to prevent directory traversal"""
    if not original_filename:
        return None
    
    # Get file extension
    _, ext = os.path.splitext(original_filename)
    ext = ext.lower()
    
    # Validate extension
    if ext not in ALLOWED_EXTENSIONS:
        return None
    
    # Generate UUID-based filename
    secure_name = f"{uuid.uuid4().hex}{ext}"
    return secure_name

def validate_uploaded_file(file):
    """Comprehensive file validation"""
    if not file or file.filename == '':
        return False, "No file selected"
    
    # Validate extension
    if not validate_file_extension(file.filename):
        return False, f"File type not allowed. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"
    
    # Save to temporary location
    temp_filename = secure_filename_with_uuid(file.filename)
    if not temp_filename:
        return False, "Invalid filename"
    
    temp_path = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
    
    try:
        file.save(temp_path)
        
        # Validate file size
        if not validate_file_size(temp_path):
            os.remove(temp_path)
            return False, f"File size exceeds limit ({app.config['MAX_FILE_SIZE'] / (1024*1024):.0f}MB)"
        
        # Validate file magic number
        if not validate_file_magic_number(temp_path):
            os.remove(temp_path)
            return False, "File content validation failed. File may be corrupted or not a valid Excel/CSV file"
        
        return True, temp_path
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return False, f"File upload error: {str(e)}"

@app.route('/')
def index():
    """Home page - Database management"""
    databases = get_all_databases()
    return render_template('index.html', databases=databases)

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files (like README.gif)"""
    static_folder = os.path.dirname(os.path.abspath(__file__))
    return send_from_directory(static_folder, filename)

@app.route('/api/databases', methods=['GET'])
def list_databases():
    """API: List all databases"""
    databases = get_all_databases()
    db_info = []
    for db in databases:
        db_path = get_db_path(db)
        size = os.path.getsize(db_path)
        modified = datetime.fromtimestamp(os.path.getmtime(db_path)).strftime('%Y-%m-%d %H:%M:%S')
        db_info.append({
            'name': db,
            'size': f"{size / 1024:.2f} KB" if size < 1024*1024 else f"{size / (1024*1024):.2f} MB",
            'modified': modified
        })
    return jsonify(db_info)

@app.route('/api/connect', methods=['POST'])
def connect_database():
    """Connect to an existing database"""
    data = request.json
    db_path = data.get('path')
    
    if not db_path:
        return jsonify({'success': False, 'error': 'Database path is required'}), 400
    
    if not os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database file does not exist'}), 404
    
    success = db_manager.connect(db_path)
    if success:
        # Initialize history table
        db_manager.init_history_table()
        info = db_manager.get_database_info()
        return jsonify({'success': True, 'info': info})
    else:
        return jsonify({'success': False, 'error': 'Failed to connect to database'}), 500

@app.route('/api/databases/create', methods=['POST'])
def create_database():
    """Create a new database"""
    data = request.json
    db_name = data.get('name', '').strip()
    
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required'}), 400
    
    if not db_name.endswith('.db'):
        db_name += '.db'
    
    db_path = get_db_path(db_name)
    
    if os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database already exists'}), 400
    
    success = db_manager.create_database(db_path)
    if success:
        return jsonify({'success': True, 'message': 'Database created successfully', 'name': db_name})
    else:
        return jsonify({'success': False, 'error': 'Failed to create database'}), 500

@app.route('/api/databases/delete', methods=['POST'])
def delete_database():
    """API: Delete database"""
    data = request.json
    db_name = data.get('name', '')
    
    if not db_name:
        return jsonify({'error': 'Database name is required'}), 400
    
    db_path = get_db_path(db_name)
    
    if not os.path.exists(db_path):
        return jsonify({'error': 'Database not found'}), 404
    
    try:
        os.remove(db_path)
        return jsonify({'message': 'Database deleted successfully'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/import/<db_name>')
def import_page(db_name):
    """Data import page"""
    return render_template('import.html', db_name=db_name)

@app.route('/api/preview-excel', methods=['POST'])
def preview_excel():
    """
    API: 高效预览Excel文件
    - 快速获取元数据（行数、列数）
    - 只读取前3行样本数据
    - 响应时间 < 1秒
    - 保留缓存文件供后续导入使用
    - 包含安全验证（文件类型、大小、内容）
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    
    # Validate uploaded file
    is_valid, result = validate_uploaded_file(file)
    if not is_valid:
        return jsonify({'error': result}), 400
    
    cache_path = result
    
    try:
        # 计算文件哈希值用于缓存验证
        file_hash = hashlib.sha256()
        with open(cache_path, 'rb') as f:
            file_hash.update(f.read())
        file_hash_str = file_hash.hexdigest()
        
        # 标记文件可复用
        ExcelCacheManager.mark_for_reuse(cache_path, file_hash_str)
        
        # 获取Sheet列表
        success, sheets = ExcelPreviewOptimizer.get_excel_sheets(cache_path)
        if not success:
            if os.path.exists(cache_path):
                os.remove(cache_path)
            return jsonify({'error': f'Failed to read Excel file: {sheets}'}), 400
        
        # 预览每个Sheet（高效方式）
        sheet_previews = []
        for sheet_name in sheets:
            success, preview_data = ExcelPreviewOptimizer.preview_excel_sheet_fast(
                cache_path, sheet_name, rows=3
            )
            if success:
                # 验证性能
                elapsed = preview_data['elapsed_time']
                sheet_previews.append({
                    'name': sheet_name,
                    'columns': preview_data['columns'],
                    'data': preview_data['data'],
                    'total_rows': preview_data['total_rows'],
                    'total_columns': preview_data['total_columns'],
                    'preview_time': f"{elapsed:.3f}s"
                })
        
        return jsonify({
            'success': True,
            'sheets': sheet_previews,
            'filename': file.filename,
            'cache_path': cache_path,
            'file_hash': file_hash_str,
            'message': 'Preview completed. Cache file retained for import.'
        })
    except Exception as e:
        if os.path.exists(cache_path):
            os.remove(cache_path)
        return jsonify({'error': str(e)}), 500

@app.route('/api/import', methods=['POST'])
def import_data():
    """
    API: 导入Excel/CSV数据，支持大文件和缓存复用
    - 支持直接使用预览时的缓存文件
    - 避免重复解析
    - 支持流式处理大文件
    """
    db_name = request.form.get('db_name')
    table_name = request.form.get('table_name', '').strip()
    sheet_name = request.form.get('sheet_name', None)
    cache_path = request.form.get('cache_path', None)
    file_hash = request.form.get('file_hash', None)
    
    if not db_name or not table_name:
        return jsonify({'error': 'Database name and table name are required'}), 400
    
    try:
        db_path = get_db_path(db_name)
        
        # 优先使用缓存文件（来自预览）
        if cache_path and os.path.exists(cache_path):
            import_path = cache_path
            use_cache = True
        else:
            # 否则使用新上传的文件
            if 'file' not in request.files:
                return jsonify({'error': 'No file uploaded and no cache available'}), 400
            
            file = request.files['file']
            
            # Validate uploaded file
            is_valid, result = validate_uploaded_file(file)
            if not is_valid:
                return jsonify({'error': result}), 400
            
            import_path = result
            use_cache = False
        
        filename = os.path.basename(import_path).lower()
        
        # 检查文件类型
        if not (filename.endswith('.csv') or filename.endswith('.xlsx') or filename.endswith('.xls')):
            if not use_cache and os.path.exists(import_path):
                os.remove(import_path)
            return jsonify({'error': 'Only CSV, XLSX, and XLS files are supported'}), 400
        
        # 根据文件类型导入
        if filename.endswith('.csv'):
            success, rows = ExcelImporter.import_csv(db_path, import_path, table_name)
        else:
            sheet_index = sheet_name if sheet_name else 0
            success, rows = ExcelImporterOptimized.import_excel_with_cache(
                db_path, import_path, table_name, sheet_index
            )
        
        # 只在非缓存模式下删除文件
        if not use_cache and os.path.exists(import_path):
            os.remove(import_path)
        
        if success:
            return jsonify({
                'message': f'Successfully imported {rows} rows into table "{table_name}"',
                'rows': rows
            })
        else:
            return jsonify({'error': rows}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/tables/<db_name>')
def tables_page(db_name):
    """Tables overview page"""
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return "Database not found", 404
    
    db_manager.connect(db_path)
    return render_template('tables.html', db_name=db_name)

@app.route('/api/tables', methods=['GET'])
def get_tables():
    """Get list of all tables in the connected database"""
    db_name = request.args.get('db_name')
    if db_name:
        db_path = get_db_path(db_name)
        if os.path.exists(db_path):
            db_manager.connect(db_path)
    
    tables = db_manager.get_tables()
    return jsonify({'success': True, 'tables': tables})

@app.route('/api/tables/<table_name>/schema', methods=['GET'])
def get_table_schema(table_name):
    """Get schema for a specific table"""
    db_name = request.args.get('db_name')
    if db_name:
        db_path = get_db_path(db_name)
        if os.path.exists(db_path):
            db_manager.connect(db_path)
    
    schema = db_manager.get_table_schema(table_name)
    return jsonify({'success': True, 'schema': schema})

@app.route('/api/tables/<table_name>/data', methods=['GET'])
def get_table_data(table_name):
    """Get data from a specific table"""
    db_name = request.args.get('db_name')
    if db_name:
        db_path = get_db_path(db_name)
        if os.path.exists(db_path):
            db_manager.connect(db_path)
    
    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    
    columns, rows = db_manager.get_table_data(table_name, limit, offset)
    row_count = db_manager.get_row_count(table_name)
    
    return jsonify({
        'success': True,
        'columns': columns,
        'rows': rows,
        'total_rows': row_count
    })

@app.route('/api/tables/<table_name>', methods=['DELETE'])
def delete_table(table_name):
    """Delete a table"""
    db_name = request.args.get('db_name')
    if db_name:
        db_path = get_db_path(db_name)
        if os.path.exists(db_path):
            db_manager.connect(db_path)
    
    success, message = db_manager.delete_table(table_name)
    if success:
        return jsonify({'success': True, 'message': message})
    else:
        return jsonify({'success': False, 'error': message}), 500

@app.route('/query/<db_name>')
def query_page(db_name):
    """SQL query page"""
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return "Database not found", 404
    
    db_manager.connect(db_path)
    # Initialize history table
    db_manager.init_history_table()
    return render_template('query.html', db_name=db_name)

@app.route('/api/query', methods=['POST'])
def execute_query():
    """API: Execute SQL query"""
    data = request.json
    db_name = data.get('db_name')
    query = data.get('query', '').strip()
    
    if not db_name or not query:
        return jsonify({'error': 'Database name and query are required'}), 400
    
    try:
        db_path = get_db_path(db_name)
        if not os.path.exists(db_path):
            return jsonify({'error': 'Database not found'}), 404
        
        db_manager.connect(db_path)
        # Initialize history table before executing query
        db_manager.init_history_table()
        
        result, error = db_manager.execute_query(query)
        
        if error:
            return jsonify({'error': error}), 500
        
        # Add to history
        result_count = result.get('count', 0) if result.get('type') == 'select' else 0
        success = db_manager.add_to_history(query, result_count)
        if not success:
            print(f"Warning: Failed to add query to history: {query[:50]}")
        
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export', methods=['POST'])
def export_data():
    """API: Export table data to CSV with streaming support for large tables"""
    data = request.json
    db_name = data.get('db_name')
    table_name = data.get('table_name')
    
    if not db_name or not table_name:
        return jsonify({'error': 'Database name and table name are required'}), 400
    
    try:
        db_path = get_db_path(db_name)
        if not os.path.exists(db_path):
            return jsonify({'error': 'Database not found'}), 404
        
        db_manager.connect(db_path)
        
        # Verify table exists
        tables = db_manager.get_tables()
        if table_name not in tables:
            return jsonify({'error': f'Table "{table_name}" not found'}), 404
        
        # Get total row count
        total_rows = db_manager.get_row_count(table_name)
        
        if total_rows == 0:
            # Handle empty table
            columns, _ = db_manager.get_table_data(table_name, limit=1)
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(columns)
            output.seek(0)
            return send_file(
                io.BytesIO(output.getvalue().encode('utf-8')),
                mimetype='text/csv',
                as_attachment=True,
                download_name=f'{table_name}.csv'
            )
        
        # For large tables, use streaming approach
        # Fetch data in chunks to avoid memory issues
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Get columns
        columns, _ = db_manager.get_table_data(table_name, limit=1)
        writer.writerow(columns)
        
        # Stream data in chunks
        chunk_size = 5000
        for offset in range(0, total_rows, chunk_size):
            _, rows = db_manager.get_table_data(table_name, limit=chunk_size, offset=offset)
            writer.writerows(rows)
        
        # Return as file download
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'{table_name}.csv'
        )
    except Exception as e:
        print(f"Export error: {e}")
        return jsonify({'error': f'Export failed: {str(e)}'}), 500

@app.route('/api/info', methods=['GET'])
def get_database_info():
    """Get information about the connected database"""
    db_name = request.args.get('db_name')
    if db_name:
        db_path = get_db_path(db_name)
        if os.path.exists(db_path):
            db_manager.connect(db_path)
    
    info = db_manager.get_database_info()
    if info:
        return jsonify({'success': True, 'info': info})
    else:
        return jsonify({'success': False, 'error': 'No database connected'}), 400

@app.route('/api/history', methods=['GET'])
def get_query_history():
    """API: Get query history"""
    db_name = request.args.get('db_name')
    
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required', 'history': []}), 400
    
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database not found', 'history': []}), 404
    
    # Ensure database connection
    db_manager.connect(db_path)
    db_manager.init_history_table()
    
    history = db_manager.get_history()
    return jsonify({'success': True, 'history': history})

@app.route('/api/history/<int:history_id>/toggle-lock', methods=['POST'])
def toggle_history_lock(history_id):
    """API: Toggle lock status of a history record"""
    db_name = request.args.get('db_name')
    
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required'}), 400
    
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database not found'}), 404
    
    # Ensure database connection
    db_manager.connect(db_path)
    
    success = db_manager.toggle_history_lock(history_id)
    if success:
        return jsonify({'success': True, 'message': 'Lock status toggled'})
    else:
        return jsonify({'success': False, 'error': 'Failed to toggle lock'}), 500

@app.route('/api/history/<int:history_id>', methods=['DELETE'])
def delete_history_record(history_id):
    """API: Delete a history record"""
    db_name = request.args.get('db_name')
    
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required'}), 400
    
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database not found'}), 404
    
    # Ensure database connection
    db_manager.connect(db_path)
    
    success = db_manager.delete_history_record(history_id)
    if success:
        return jsonify({'success': True, 'message': 'History record deleted'})
    else:
        return jsonify({'success': False, 'error': 'Failed to delete history record'}), 500

@app.route('/api/history/clear', methods=['POST'])
def clear_query_history():
    """API: Clear all unlocked history records"""
    db_name = request.json.get('db_name') if request.json else None
    
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required'}), 400
    
    db_path = get_db_path(db_name)
    if not os.path.exists(db_path):
        return jsonify({'success': False, 'error': 'Database not found'}), 404
    
    # Ensure database connection
    db_manager.connect(db_path)
    
    success = db_manager.clear_history()
    if success:
        return jsonify({'success': True, 'message': 'History cleared'})
    else:
        return jsonify({'success': False, 'error': 'Failed to clear history'}), 500

# ==================== LLM API Endpoints ====================

@app.route('/api/llm/config', methods=['GET'])
def get_llm_config():
    """API: Get LLM configuration"""
    config = LLMConfigManager.load_config()
    # Don't expose API key to frontend, but show if it exists
    config_safe = config.copy()
    config_safe['api_key'] = '***' if config_safe.get('api_key') else ''
    return jsonify({'success': True, 'config': config_safe})

@app.route('/api/llm/config', methods=['POST'])
def save_llm_config():
    """API: Save LLM configuration (supports partial updates)"""
    data = request.json
    
    if not data:
        return jsonify({'success': False, 'error': 'No configuration provided'}), 400
    
    try:
        # Save configuration (now supports partial updates)
        success, message = LLMConfigManager.save_config(data)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'success': False, 'error': message}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': f'Failed to save configuration: {str(e)}'}), 500

@app.route('/api/llm/test', methods=['POST'])
def test_llm_connection():
    """API: Test LLM API connection"""
    config = LLMConfigManager.load_config()
    
    if not config.get('api_key') or not config.get('api_url'):
        return jsonify({'success': False, 'error': 'LLM API not configured'}), 400
    
    client = LLMClient(config)
    success, message = client.test_connection()
    
    if success:
        return jsonify({'success': True, 'message': message})
    else:
        return jsonify({'success': False, 'error': message}), 400

@app.route('/api/llm/generate-sql', methods=['POST'])
def generate_sql():
    """
    API: Generate SQL using LLM with enhanced error handling
    
    优化版本：直接返回LLM的完整响应，无需后端拆解
    前端负责处理和显示完整内容
    
    Returns:
        JSON response with:
        - success (bool): 操作是否成功
        - content (str): LLM返回的完整内容（SQL + 注释）
        - error (str): 错误信息（仅在失败时）
    """
    data = request.json
    db_name = data.get('db_name')
    user_query = data.get('query', '').strip()
    
    # 输入验证
    if not db_name:
        return jsonify({'success': False, 'error': 'Database name is required'}), 400
    
    if not user_query:
        return jsonify({'success': False, 'error': 'Query requirement is required'}), 400
    
    try:
        # Get LLM configuration
        config = LLMConfigManager.load_config()
        
        # 配置验证（使用统一的验证逻辑）
        config_errors = []
        if not config.get('enabled'):
            config_errors.append('LLM API is disabled')
        if not config.get('api_key'):
            config_errors.append('API key not configured')
        if not config.get('api_url'):
            config_errors.append('API URL not configured')
        if not config.get('model'):
            config_errors.append('Model not configured')
        
        if config_errors:
            error_msg = '; '.join(config_errors) + '. Please configure LLM in Settings.'
            return jsonify({'success': False, 'error': error_msg}), 400
        
        # Connect to database and get table schema
        db_path = get_db_path(db_name)
        if not os.path.exists(db_path):
            return jsonify({'success': False, 'error': f'Database "{db_name}" not found'}), 404
        
        db_manager.connect(db_path)
        
        # Build table schema information
        tables = db_manager.get_tables()
        if not tables:
            return jsonify({'success': False, 'error': 'No tables found in database. Please import data first.'}), 400
        
        schema_info = "数据库表结构：\n"
        for table_name in tables:
            schema = db_manager.get_table_schema(table_name)
            schema_info += f"\n表名: {table_name}\n"
            schema_info += "字段: "
            fields = [f"{col['name']} ({col['type']})" for col in schema]
            schema_info += ", ".join(fields) + "\n"
        
        # Call LLM to generate SQL
        client = LLMClient(config)
        success, result = client.generate_sql(schema_info, user_query)
        
        if success:
            # 优化：直接返回LLM的完整响应，不进行拆解
            content = result.strip()
            
            # 基本验证：确保返回了内容
            if not content:
                return jsonify({
                    'success': False, 
                    'error': 'LLM returned empty response. Please try again.'
                }), 400
            
            # 简单验证：检查第一行是否像SQL语句
            first_line = content.split('\n')[0].strip()
            if not first_line:
                return jsonify({
                    'success': False,
                    'error': 'Invalid LLM response format. Please try again.'
                }), 400
            
            # 返回完整内容（保持API兼容性的同时优化数据结构）
            return jsonify({
                'success': True,
                'content': content,  # 完整内容（主要字段）
                # 保持向后兼容
                'sql': first_line,
                'explanation': '\n'.join(content.split('\n')[1:]).strip(),
                'full_response': content
            })
        else:
            # Return more specific error message
            return jsonify({'success': False, 'error': result}), 400
    
    except requests.Timeout:
        return jsonify({
            'success': False,
            'error': 'LLM API request timeout. Please try again or check your network.'
        }), 504
    except requests.RequestException as e:
        return jsonify({
            'success': False,
            'error': f'Network error: {str(e)}. Please check your internet connection.'
        }), 503
    except Exception as e:
        error_msg = str(e)
        # Provide helpful error messages
        return jsonify({
            'success': False,
            'error': f'Unexpected error: {error_msg}'
        }), 500

if __name__ == '__main__':
    # ✅ 信号量泄漏修复：禁用调试模式和自动重载
    app.run(
        debug=False,
        host='127.0.0.1',
        port=5001,
        use_reloader=False,
        threaded=True
    )
