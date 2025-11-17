# -*- coding: utf-8 -*-
"""
Timezone Manager
时区管理模块 - 自动使用系统时区

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import time
from datetime import datetime, timezone, timedelta


class TimezoneManager:
    """时区管理器 - 自动使用系统时区"""
    
    @classmethod
    def get_system_timezone_offset(cls):
        """
        获取系统时区的UTC偏移量（小时）
        
        Returns:
            int: UTC偏移小时数
        """
        # 获取系统时区偏移（秒）
        if time.daylight:
            offset_seconds = -time.altzone
        else:
            offset_seconds = -time.timezone
        
        # 转换为小时
        offset_hours = offset_seconds // 3600
        return offset_hours
    
    @classmethod
    def get_system_timezone_name(cls):
        """
        获取系统时区名称
        
        Returns:
            str: 时区名称，格式如 'UTC+8'
        """
        offset = cls.get_system_timezone_offset()
        if offset >= 0:
            return f'UTC+{offset}'
        else:
            return f'UTC{offset}'
    
    @classmethod
    def get_current_timezone_info(cls):
        """
        获取当前系统时区信息
        
        Returns:
            dict: 时区信息字典
        """
        offset = cls.get_system_timezone_offset()
        name = cls.get_system_timezone_name()
        
        return {
            'name': name,
            'offset': offset,
            'display': f'系统时区 ({name})',
            'auto_detected': True
        }
    
    @classmethod
    def create_timezone_object(cls):
        """
        创建系统时区的Python timezone对象
        
        Returns:
            timezone: Python timezone对象
        """
        offset_hours = cls.get_system_timezone_offset()
        return timezone(timedelta(hours=offset_hours))
    
    @classmethod
    def format_datetime(cls, dt):
        """
        格式化日期时间为字符串
        
        Args:
            dt: datetime对象
            
        Returns:
            str: 格式化的日期时间字符串
        """
        return dt.strftime('%Y-%m-%d %H:%M:%S')
