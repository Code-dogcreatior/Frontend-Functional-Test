#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
OCR 服务器 - 使用 PaddleOCR 提供图片文字识别服务
"""

import os
import uuid
import shutil
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename
from service.PPOCR_api import GetOcrApi

# 初始化 Flask 应用
app = Flask(__name__)
CORS(app)  # 允许跨域请求

# 配置
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}
MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10MB

# 使用绝对路径配置上传目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
UPLOAD_FOLDER = os.path.normpath(UPLOAD_FOLDER)  # 规范化路径

# 确保上传目录存在
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 初始化 OCR API
# 使用绝对路径确保能找到可执行文件
ocr_exe_path = os.path.join(BASE_DIR, 'PaddleOCR', 'PaddleOCR-json.exe')
ocr_exe_path = os.path.normpath(ocr_exe_path)  # 规范化路径
print(f"尝试加载 OCR 可执行文件: {ocr_exe_path}")

if not os.path.exists(ocr_exe_path):
    raise FileNotFoundError(f"OCR 可执行文件不存在: {ocr_exe_path}")

ocr_api = GetOcrApi(ocr_exe_path)

def allowed_file(filename):
    """检查文件扩展名是否允许"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def is_safe_path(file_path, base_dir):
    """
    检查文件路径是否安全，防止路径遍历攻击
    确保文件路径在指定的基础目录内
    """
    try:
        # 获取绝对路径
        file_path = os.path.abspath(file_path)
        base_dir = os.path.abspath(base_dir)
        # 检查文件路径是否以基础目录开头
        return os.path.commonpath([file_path, base_dir]) == base_dir
    except (ValueError, OSError):
        # 如果路径无效或在不同驱动器上（Windows），返回 False
        return False

def check_disk_space(file_size, required_space_mb=50):
    """
    检查磁盘可用空间是否足够
    file_size: 文件大小（字节）
    required_space_mb: 需要的最小可用空间（MB）
    返回: (是否足够, 可用空间MB)
    """
    try:
        stat = shutil.disk_usage(UPLOAD_FOLDER)
        free_space_mb = stat.free / (1024 * 1024)
        required_mb = (file_size / (1024 * 1024)) + required_space_mb
        return free_space_mb >= required_mb, free_space_mb
    except OSError:
        # 如果无法获取磁盘信息，假设空间足够（避免阻塞）
        return True, 0

@app.route('/api/ocr', methods=['POST'])
def ocr():
    """
    OCR 图片识别接口
    接受 POST 请求，包含图片文件
    返回识别结果
    """
    if 'image' not in request.files:
        return jsonify({
            'success': False,
            'error': '没有找到图片文件'
        }), 400

    file = request.files['image']

    if file.filename == '':
        return jsonify({
            'success': False,
            'error': '没有选择文件'
        }), 400

    if not allowed_file(file.filename):
        return jsonify({
            'success': False,
            'error': '不支持的文件类型'
        }), 400

    # 检查文件大小
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)  # 重置文件指针
    
    if file_size > MAX_CONTENT_LENGTH:
        return jsonify({
            'success': False,
            'error': f'文件大小超过限制（最大 {MAX_CONTENT_LENGTH / (1024 * 1024):.1f}MB）'
        }), 400
    
    # 检查磁盘空间
    has_space, free_space = check_disk_space(file_size)
    if not has_space:
        return jsonify({
            'success': False,
            'error': f'磁盘空间不足（可用空间：{free_space:.1f}MB）'
        }), 507  # 507 Insufficient Storage
    
    # 生成唯一文件名，避免冲突
    original_filename = secure_filename(file.filename)
    file_ext = os.path.splitext(original_filename)[1] if '.' in original_filename else ''
    unique_filename = f"{uuid.uuid4().hex}{file_ext}"
    temp_path = os.path.join(UPLOAD_FOLDER, unique_filename)
    temp_path = os.path.normpath(temp_path)  # 规范化路径
    
    # 路径安全检查
    if not is_safe_path(temp_path, UPLOAD_FOLDER):
        return jsonify({
            'success': False,
            'error': '文件路径不安全'
        }), 400
    
    temp_path_abs = os.path.abspath(temp_path)
    
    try:
        # 保存临时文件
        file.save(temp_path_abs)
        
        print(f"开始处理文件: {temp_path_abs}")
        print(f"文件是否存在: {os.path.exists(temp_path_abs)}")
        print(f"文件大小: {file_size} 字节")

        # 调用 OCR API 进行识别
        result = ocr_api.run(temp_path_abs)
        print(f"OCR 结果: {result}")

        # 检查 OCR 结果
        print(f"结果代码: {result.get('code', '未知')}")
        print(f"结果数据类型: {type(result.get('data', []))}")

        # 处理识别结果
        data = result.get('data', [])
        text = extract_text(data)

        return jsonify({
            'success': True,
            'text': text,
            'rawResult': data
        })

    except Exception as e:
        import traceback
        print(f"处理文件时出错: {str(e)}")
        print(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': f'处理文件时出错：{str(e)}'
        }), 500
    finally:
        # 确保临时文件被删除
        if os.path.exists(temp_path_abs):
            try:
                os.remove(temp_path_abs)
                print(f"已删除临时文件: {temp_path_abs}")
            except OSError as e:
                print(f"删除临时文件失败: {temp_path_abs}, 错误: {str(e)}")

def extract_text(ocr_data):
    """
    从 OCR 结果中提取纯文本
    """
    if not ocr_data:
        return ''

    if isinstance(ocr_data, list):
        # 如果是数组，遍历每个识别结果
        return '\n'.join(item.get('text', '') for item in ocr_data if item.get('text'))
    elif isinstance(ocr_data, dict):
        # 如果是对象，尝试提取文本字段
        return ocr_data.get('text', '')
    else:
        # 直接是文本
        return str(ocr_data)

@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查接口"""
    return jsonify({
        'status': 'ok',
        'message': 'OCR 服务运行正常'
    })

if __name__ == '__main__':
    print('OCR 服务器启动中...')
    print('监听地址：http://0.0.0.0:5000')
    app.run(host='0.0.0.0', port=5000, debug=True)
