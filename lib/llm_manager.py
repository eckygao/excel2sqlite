# -*- coding: utf-8 -*-
"""
LLM API Manager for SQL generation
Supports OpenAI-compatible APIs (OpenAI, Hunyuan, etc.)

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
import json
import os
import requests
from typing import Dict, Tuple, Optional


class LLMConfigManager:
    """Manage LLM API configuration"""
    
    CONFIG_FILE = 'databases/ai.conf'
    
    DEFAULT_CONFIG = {
        'enabled': False,
        'api_url': 'https://api.hunyuan.cloud.tencent.com/v1/chat/completions',
        'api_key': '',
        'model': 'hunyuan-turbos-latest',
        'temperature': 0.3,
        'max_tokens': 1000,
        'system_prompt': """你是一位SQL专家，可以基于用户提供的库表信息及要求，帮助用户生成SQL查询命令。
返回用户的信息可直接用于执行查询，包含两部分：SQL命令；SQL命令解释。
注意：sql命令解释必须使用SQL的注释符号进行处理。
返回格式：
第一行：完整的SQL语句，不换行，无注释符号
第二行及以后：SQL注释形式的解释"""
    }
    
    @classmethod
    def ensure_config_dir(cls):
        """Ensure config directory exists"""
        config_dir = os.path.dirname(cls.CONFIG_FILE)
        if config_dir and not os.path.exists(config_dir):
            os.makedirs(config_dir, exist_ok=True)
    
    @classmethod
    def load_config(cls) -> Dict:
        """Load LLM configuration from file"""
        cls.ensure_config_dir()
        
        if not os.path.exists(cls.CONFIG_FILE):
            return cls.DEFAULT_CONFIG.copy()
        
        try:
            with open(cls.CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                # Merge with defaults to ensure all keys exist
                merged = cls.DEFAULT_CONFIG.copy()
                merged.update(config)
                return merged
        except Exception as e:
            print(f"Error loading LLM config: {e}")
            return cls.DEFAULT_CONFIG.copy()
    
    @classmethod
    def save_config(cls, config: Dict) -> Tuple[bool, str]:
        """Save LLM configuration to file (supports partial updates)"""
        cls.ensure_config_dir()
        
        try:
            # Load existing config
            existing_config = cls.load_config()
            
            # Update only provided fields
            updated_config = existing_config.copy()
            for key, value in config.items():
                # Skip empty API key if it's placeholder
                if key == 'api_key' and value in ('', '***'):
                    continue
                updated_config[key] = value
            
            # Validate required fields
            required_fields = ['api_url', 'model']
            for field in required_fields:
                if not updated_config.get(field):
                    return False, f"Missing required field: {field}"
            
            # Validate API key exists (not just placeholder)
            if not updated_config.get('api_key'):
                return False, "API key is required"
            
            with open(cls.CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(updated_config, f, indent=2, ensure_ascii=False)
            
            return True, "Configuration saved successfully"
        except Exception as e:
            return False, f"Error saving config: {str(e)}"
    
    @classmethod
    def validate_config(cls, config: Dict) -> Tuple[bool, str]:
        """Validate LLM configuration"""
        if not config.get('api_url'):
            return False, "API URL is required"
        
        if not config.get('api_key'):
            return False, "API key is required"
        
        if not config.get('model'):
            return False, "Model name is required"
        
        return True, "Configuration is valid"


class LLMClient:
    """Client for calling LLM APIs"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.api_url = config.get('api_url', '')
        self.api_key = config.get('api_key', '')
        self.model = config.get('model', '')
        self.temperature = config.get('temperature', 0.3)
        self.max_tokens = config.get('max_tokens', 1000)
        self.system_prompt = config.get('system_prompt', LLMConfigManager.DEFAULT_CONFIG['system_prompt'])
    
    def generate_sql(self, table_schema: str, user_query: str) -> Tuple[bool, str]:
        """
        Generate SQL query using LLM
        
        Args:
            table_schema: Database table structure information
            user_query: User's query requirement
        
        Returns:
            (success, result) - success flag and SQL/error message
        """
        if not self.api_key or not self.api_url:
            return False, "LLM API not configured"
        
        try:
            # Use configured system prompt
            system_prompt = self.system_prompt
            
            # Build user prompt
            user_prompt = f"""数据库表结构信息：
{table_schema}

用户查询需求：
{user_query}

请生成对应的SQL语句和解释。"""
            
            # Prepare request
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
                    },
                    {
                        "role": "user",
                        "content": user_prompt
                    }
                ],
                "temperature": self.temperature,
                "max_tokens": self.max_tokens
            }
            print(payload)
            # Call API
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=300
            )
            
            if response.status_code != 200:
                error_msg = response.text
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', error_msg)
                except:
                    pass
                return False, f"API error: {error_msg}"
            
            # Parse response
            result = response.json()
            content = result.get('choices', [{}])[0].get('message', {}).get('content', '')
            
            if not content:
                return False, "Empty response from API"
            print(content)
            return True, content
        
        except requests.Timeout:
            return False, "API request timeout"
        except requests.RequestException as e:
            return False, f"Request error: {str(e)}"
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def test_connection(self) -> Tuple[bool, str]:
        """Test LLM API connection"""
        if not self.api_key or not self.api_url:
            return False, "API configuration incomplete"
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": "Hello"
                    }
                ],
                "max_tokens": 10
            }
            
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code == 200:
                return True, "Connection successful"
            else:
                error_msg = response.text
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', error_msg)
                except:
                    pass
                return False, f"API error: {error_msg}"
        
        except requests.Timeout:
            return False, "Connection timeout"
        except requests.RequestException as e:
            return False, f"Connection error: {str(e)}"
        except Exception as e:
            return False, f"Error: {str(e)}"
