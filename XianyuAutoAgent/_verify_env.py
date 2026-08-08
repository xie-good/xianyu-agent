"""环境自检脚本：验证依赖、配置、项目模块、提示词文件是否就绪"""
import sys
import os

print("=" * 50)
print("XianyuAutoAgent 环境自检")
print("=" * 50)

# 1. 依赖检查
print("\n[1/5] Python 依赖")
print(f"  Python: {sys.version.split()[0]}")
try:
    import openai, websockets, loguru, dotenv, requests, msgpack
    print(f"  openai {openai.__version__}  websockets {websockets.__version__}  loguru {loguru.__version__}")
    print(f"  msgpack {msgpack.version}")
    print("  依赖检查: OK")
except ImportError as e:
    print(f"  依赖缺失: {e}")
    sys.exit(1)

# 2. 配置加载
print("\n[2/5] .env 配置")
from dotenv import load_dotenv
load_dotenv()
api_key = os.getenv("API_KEY", "")
cookies = os.getenv("COOKIES_STR", "")
model_name = os.getenv("MODEL_NAME", "")
api_ok = bool(api_key) and not api_key.startswith("请填写")
cookie_ok = bool(cookies) and not cookies.startswith("请填写")
print(f"  MODEL_NAME: {model_name}")
print(f"  MODEL_BASE_URL: {os.getenv('MODEL_BASE_URL','')}")
print(f"  API_KEY 已填写: {api_ok}")
print(f"  COOKIES_STR 已填写: {cookie_ok}")
if not api_ok:
    print("  !! 请在 .env 填写 API_KEY (百炼平台申请)")
if not cookie_ok:
    print("  !! 请在 .env 填写 COOKIES_STR (闲鱼网页端 cookie)")

# 3. 项目模块
print("\n[3/5] 项目模块导入")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from utils.xianyu_utils import trans_cookies, generate_mid, generate_device_id, decrypt
    from context_manager import ChatContextManager
    from XianyuApis import XianyuApis
    from XianyuAgent import XianyuReplyBot, IntentRouter, BaseAgent
    print("  utils.xianyu_utils: OK")
    print("  context_manager: OK")
    print("  XianyuApis: OK")
    print("  XianyuAgent: OK")
except Exception as e:
    print(f"  导入失败: {e}")
    sys.exit(1)

# 4. 提示词文件
print("\n[4/5] 提示词文件")
base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")
all_ok = True
for name in ["classify_prompt", "price_prompt", "tech_prompt", "default_prompt"]:
    path = os.path.join(base, f"{name}.txt")
    ok = os.path.exists(path)
    size = os.path.getsize(path) if ok else 0
    print(f"  {name}.txt: {'OK' if ok else '缺失'} ({size} 字符)")
    if not ok:
        all_ok = False

# 5. 数据库初始化
print("\n[5/5] 上下文数据库")
try:
    cm = ChatContextManager()
    print(f"  数据库: {cm.db_path}")
    print("  初始化: OK")
except Exception as e:
    print(f"  初始化失败: {e}")

# 汇总
print("\n" + "=" * 50)
ready = api_ok and cookie_ok and all_ok
if ready:
    print("全部就绪！运行: python main.py")
else:
    print("环境已就绪，但还需:")
    if not api_ok:
        print("  - 填写 .env 中的 API_KEY")
    if not cookie_ok:
        print("  - 填写 .env 中的 COOKIES_STR")
    print("填完即可: python main.py")
print("=" * 50)
