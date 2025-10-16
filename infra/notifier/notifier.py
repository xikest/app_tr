import requests
from tools.gcp.cloud_storage import ParquetHandler
import pandas as pd
import io
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import plotly.graph_objects as go
import plotly.io as pio
import platform
import logging

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id
        system = platform.system()
        if system == "Windows":
            font_path = r"C:/Windows/Fonts/malgun.ttf"  
        else:
            font_path = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
        font_prop = fm.FontProperties(fname=font_path)
        plt.rc('font', family=font_prop.get_name())
        
        
    def send_message(self, text: str):
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {
            'chat_id': self.chat_id,
            'text': text,
            'parse_mode': 'Markdown'
        }
        try:
            response = requests.post(url, data=payload)
            response.raise_for_status()
        except Exception as e:
            print(f"[!] 텔레그램 전송 실패: {e}")
            
    def send_image(self, image_bytes: bytes, caption: str = ""):
        url = f"https://api.telegram.org/bot{self.token}/sendPhoto"
        files = {
            'photo': ('plot.png', image_bytes)
        }
        data = {
            'chat_id': self.chat_id,
            'caption': caption,
            'parse_mode': 'Markdown'
        }

        try:
            response = requests.post(url, data=data, files=files)
            response.raise_for_status()
        except Exception as e:
            print(f"[!] 텔레그램 이미지 전송 실패: {e}")        
